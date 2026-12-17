import unittest
from datetime import datetime

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.transactions import (
    create_transaction_import,
    get_transaction_financial_summary,
    predict_transaction_types,
)
from app.database.connection import Base
from app.database.migrations import (
    backfill_transaction_classifications,
    migrate_transaction_classification,
)
from app.database.models import Account, Transaction, TransactionReview, User
from app.schemas.transaction import (
    TransactionImportCreate,
    TransactionTypePredictionBatchRequest,
)
from app.services.transaction_classification import classify_transaction


class TransactionClassificationTests(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        user = User(name="Classification User", email="classification-test@example.com")
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        account = Account(
            user_id=self.user_id,
            account_name="Classification account",
            account_type="bank",
        )
        self.db.add(account)
        self.db.commit()
        self.account_id = account.id

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_text_rules_classify_transaction_types(self):
        cases = [
            (
                {"direction": "income", "description": "Monthly salary credit"},
                "SALARY",
            ),
            (
                {"direction": "income", "description": "Refund for UPI payment"},
                "REFUND",
            ),
            (
                {
                    "direction": "expense",
                    "description": "Transfer from own A/c XX1234 to A/c YY9876",
                },
                "INTERNAL_TRANSFER",
            ),
            (
                {"direction": "expense", "description": "ATM cash withdrawal"},
                "CASH_WITHDRAWAL",
            ),
            (
                {"direction": "expense", "description": "Home loan EMI"},
                "LOAN_REPAYMENT",
            ),
            (
                {"direction": "expense", "description": "Netflix subscription"},
                "RECURRING_SUBSCRIPTION",
            ),
            (
                {"direction": "income", "description": "Interest credited"},
                "INCOME",
            ),
            (
                {"direction": "expense", "description": "Cafe payment"},
                "REGULAR_EXPENSE",
            ),
        ]

        for transaction, expected_type in cases:
            with self.subTest(expected_type=expected_type):
                result = classify_transaction(transaction)
                self.assertEqual(result["transaction_type"], expected_type)
                self.assertGreaterEqual(result["confidence"], 0.68)
                self.assertTrue(result["reason"])

    def test_regular_monthly_history_identifies_recurring_subscription(self):
        history = [
            {
                "amount_paise": 49900,
                "direction": "EXPENSE",
                "merchant": "Video Service",
                "transaction_date": datetime(2026, 10, 1),
            },
            {
                "amount_paise": 49900,
                "direction": "EXPENSE",
                "merchant": "Video Service",
                "transaction_date": datetime(2026, 11, 1),
            },
        ]

        result = classify_transaction({
            "amount_paise": 49900,
            "direction": "expense",
            "merchant": "Video Service",
            "description": "Monthly payment",
            "transaction_date": datetime(2026, 12, 1),
        }, history)

        self.assertEqual(result["transaction_type"], "RECURRING_SUBSCRIPTION")
        self.assertIn("regular schedule", result["reason"])

    def test_batch_prediction_preserves_row_numbers_and_rules_reason(self):
        result = predict_transaction_types(
            TransactionTypePredictionBatchRequest.model_validate({
                "records": [
                    {
                        "row_number": 7,
                        "transaction": {
                            "direction": "expense",
                            "description": "ATM cash withdrawal",
                        },
                    },
                ],
            }),
            self.db,
        )

        self.assertEqual(result["results"][0]["row_number"], 7)
        self.assertEqual(result["results"][0]["transaction_type"], "CASH_WITHDRAWAL")
        self.assertIn("withdrawal", result["results"][0]["reason"])

    def test_import_persists_rule_classification_and_user_override(self):
        create_transaction_import(
            TransactionImportCreate.model_validate({
                "source": "message",
                "records": [
                    {
                        "row_number": 1,
                        "transaction": {
                            "amount_paise": 250000,
                            "direction": "income",
                            "description": "Monthly salary credit",
                            "transaction_date": "2026-12-01T10:00:00",
                        },
                        "classification_source": "rules",
                    },
                    {
                        "row_number": 2,
                        "transaction": {
                            "amount_paise": 150000,
                            "direction": "expense",
                            "description": "Transfer from own A/c XX1234 to A/c YY9876",
                            "transaction_date": "2026-12-02T10:00:00",
                            "transaction_type": "INTERNAL_TRANSFER",
                        },
                        "classification_source": "user",
                    },
                ],
            }),
            self.db,
        )

        transactions = self.db.query(Transaction).order_by(Transaction.id).all()
        self.assertEqual(transactions[0].transaction_type, "SALARY")
        self.assertEqual(transactions[0].classification_source, "rules")
        self.assertAlmostEqual(transactions[0].classification_confidence, 0.96)
        self.assertEqual(transactions[1].transaction_type, "INTERNAL_TRANSFER")
        self.assertEqual(transactions[1].classification_source, "user")
        self.assertEqual(transactions[1].classification_confidence, 1.0)

    def test_summary_excludes_transfers_and_applies_refunds(self):
        rows = [
            (200000, "INCOME", "SALARY", "approved"),
            (50000, "EXPENSE", "REGULAR_EXPENSE", "approved"),
            (10000, "INCOME", "REFUND", "approved"),
            (80000, "EXPENSE", "INTERNAL_TRANSFER", "approved"),
            (70000, "EXPENSE", "REGULAR_EXPENSE", "pending"),
        ]
        for amount, direction, transaction_type, review_status in rows:
            transaction = Transaction(
                user_id=self.user_id,
                account_id=self.account_id,
                amount_paise=amount,
                direction=direction,
                description=f"{transaction_type} transaction",
                transaction_date=datetime(2026, 12, 1),
                transaction_type=transaction_type,
            )
            self.db.add(transaction)
            self.db.flush()
            self.db.add(TransactionReview(
                transaction_id=transaction.id,
                source_type="csv",
                status=review_status,
            ))
        self.db.commit()

        summary = get_transaction_financial_summary(self.db)

        self.assertEqual(summary["income_paise"], 200000)
        self.assertEqual(summary["gross_expense_paise"], 50000)
        self.assertEqual(summary["refunds_paise"], 10000)
        self.assertEqual(summary["net_spending_paise"], 40000)
        self.assertEqual(summary["internal_transfer_paise"], 80000)
        self.assertEqual(summary["internal_transfer_count"], 1)
        self.assertEqual(summary["transaction_count"], 4)

    def test_existing_database_migration_backfills_direction_and_is_idempotent(self):
        legacy_engine = create_engine("sqlite://")
        with legacy_engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE transactions "
                "(id INTEGER PRIMARY KEY, direction VARCHAR(10) NOT NULL)"
            ))
            connection.execute(text(
                "INSERT INTO transactions (id, direction) "
                "VALUES (1, 'INCOME'), (2, 'EXPENSE')"
            ))

        migrate_transaction_classification(legacy_engine)
        migrate_transaction_classification(legacy_engine)

        with legacy_engine.connect() as connection:
            rows = connection.execute(text(
                "SELECT id, transaction_type FROM transactions ORDER BY id"
            )).all()
        legacy_engine.dispose()
        self.assertEqual(
            rows,
            [(1, "INCOME"), (2, "REGULAR_EXPENSE")],
        )

    def test_legacy_backfill_classifies_existing_records_once(self):
        transaction = Transaction(
            user_id=self.user_id,
            account_id=self.account_id,
            amount_paise=100000,
            direction="EXPENSE",
            description="ATM cash withdrawal",
            transaction_date=datetime(2026, 12, 1),
        )
        self.db.add(transaction)
        self.db.commit()

        backfill_transaction_classifications(sessionmaker(bind=self.engine))
        backfill_transaction_classifications(sessionmaker(bind=self.engine))
        self.db.refresh(transaction)

        self.assertEqual(transaction.transaction_type, "CASH_WITHDRAWAL")
        self.assertEqual(transaction.classification_source, "rules")
        self.assertAlmostEqual(transaction.classification_confidence, 0.94)
        self.assertTrue(transaction.is_recurring is False)


if __name__ == "__main__":
    unittest.main()
