import unittest
from datetime import date, datetime
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes.transactions import get_recurring_payments
from app.database.connection import Base
from app.database.models import Account, Transaction, TransactionReview, User
from app.schemas.transaction_recurring import RecurringPaymentSummary
from app.services.transaction_recurring import analyze_recurring_payments


class TransactionRecurringTests(unittest.TestCase):

    @staticmethod
    def transaction(
        transaction_id,
        *,
        amount,
        day,
        merchant="Internet",
        transaction_type="REGULAR_EXPENSE",
        direction="EXPENSE",
        is_recurring=False,
        is_duplicate=False,
    ):
        return SimpleNamespace(
            id=transaction_id,
            amount_paise=amount,
            direction=direction,
            transaction_type=transaction_type,
            category="Utilities",
            merchant=merchant,
            description=merchant,
            transaction_date=datetime.fromisoformat(day),
            is_recurring=is_recurring,
            is_duplicate=is_duplicate,
        )

    def test_detects_monthly_repeat_and_price_increase(self):
        transactions = [
            self.transaction(1, amount=500000, day="2026-10-20T12:00:00"),
            self.transaction(2, amount=550000, day="2026-11-20T12:00:00"),
        ]

        result = analyze_recurring_payments(
            transactions,
            as_of=date(2026, 12, 17),
        )
        response = RecurringPaymentSummary.model_validate({
            "recurring_payments": result,
            "recurring_count": len(result),
            "amount_increase_count": sum(item["amount_increased"] for item in result),
            "possibly_forgotten_count": sum(item["possibly_forgotten"] for item in result),
        })

        self.assertEqual(response.recurring_count, 1)
        payment = response.recurring_payments[0]
        self.assertEqual(payment.recurrence, "monthly")
        self.assertEqual(payment.next_payment_date, date(2026, 12, 20))
        self.assertEqual(payment.previous_amount_paise, 500000)
        self.assertEqual(payment.amount_change_paise, 50000)
        self.assertEqual(payment.amount_change_percent, 10)
        self.assertTrue(payment.amount_increased)
        self.assertFalse(payment.possibly_forgotten)

    def test_flags_a_potentially_forgotten_monthly_payment(self):
        transactions = [
            self.transaction(
                1,
                amount=250000,
                day="2026-09-20T12:00:00",
                transaction_type="RECURRING_SUBSCRIPTION",
            ),
            self.transaction(
                2,
                amount=250000,
                day="2026-10-20T12:00:00",
                transaction_type="RECURRING_SUBSCRIPTION",
            ),
            self.transaction(
                3,
                amount=250000,
                day="2026-11-20T12:00:00",
                transaction_type="RECURRING_SUBSCRIPTION",
            ),
        ]

        result = analyze_recurring_payments(
            transactions,
            as_of=date(2027, 1, 5),
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["next_payment_date"], date(2026, 12, 20))
        self.assertTrue(result[0]["possibly_forgotten"])
        self.assertTrue(result[0]["is_subscription"])

    def test_detects_weekly_patterns_but_ignores_duplicates_and_transfers(self):
        transactions = [
            self.transaction(1, amount=10000, day="2026-12-01T10:00:00"),
            self.transaction(2, amount=10000, day="2026-12-08T10:00:00"),
            self.transaction(3, amount=10000, day="2026-12-15T10:00:00"),
            self.transaction(
                4,
                amount=10000,
                day="2026-12-15T11:00:00",
                is_duplicate=True,
            ),
            self.transaction(
                5,
                amount=10000,
                day="2026-12-15T12:00:00",
                transaction_type="INTERNAL_TRANSFER",
            ),
        ]

        result = analyze_recurring_payments(
            transactions,
            as_of=date(2026, 12, 17),
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["recurrence"], "weekly")
        self.assertEqual(result[0]["transaction_count"], 3)
        self.assertEqual(result[0]["next_payment_date"], date(2026, 12, 22))

    def test_classified_subscription_is_reported_with_lower_confidence(self):
        transactions = [
            self.transaction(
                1,
                amount=19900,
                day="2026-12-01T10:00:00",
                merchant="Netflix",
                transaction_type="RECURRING_SUBSCRIPTION",
                is_recurring=True,
            )
        ]

        result = analyze_recurring_payments(
            transactions,
            as_of=date(2026, 12, 17),
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["recurrence"], "monthly")
        self.assertEqual(result[0]["confidence"], 0.62)
        self.assertTrue(result[0]["is_subscription"])
        self.assertEqual(result[0]["detection_basis"], "classified")

    def test_detects_annual_payment_patterns(self):
        transactions = [
            self.transaction(1, amount=1200000, day="2025-12-01T10:00:00"),
            self.transaction(2, amount=1320000, day="2026-12-01T10:00:00"),
        ]

        result = analyze_recurring_payments(
            transactions,
            as_of=date(2026, 12, 17),
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["recurrence"], "annual")
        self.assertEqual(result[0]["next_payment_date"], date(2027, 12, 1))
        self.assertTrue(result[0]["amount_increased"])

    def test_endpoint_uses_approved_records_and_ignores_other_users(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        db = Session(engine)
        try:
            user = User(name="Recurring User", email="recurring@example.com")
            other_user = User(name="Other User", email="other-recurring@example.com")
            db.add_all([user, other_user])
            db.commit()
            account = Account(
                user_id=user.id,
                account_name="Main",
                account_type="bank",
            )
            db.add(account)
            db.commit()

            def add_transaction(account_id, user_id, amount, day):
                transaction = Transaction(
                    account_id=account_id,
                    user_id=user_id,
                    amount_paise=amount,
                    direction="EXPENSE",
                    description="Gym membership",
                    merchant="Gym",
                    category="Health",
                    transaction_date=datetime.fromisoformat(day),
                    transaction_type="REGULAR_EXPENSE",
                    source="MANUAL",
                )
                db.add(transaction)
                db.flush()
                return transaction

            first = add_transaction(
                account.id, user.id, 500000, "2026-10-20T12:00:00"
            )
            second = add_transaction(
                account.id, user.id, 550000, "2026-11-20T12:00:00"
            )
            add_transaction(
                account.id,
                other_user.id,
                100000,
                "2026-10-20T12:00:00",
            )
            pending = add_transaction(
                account.id, user.id, 600000, "2026-12-01T12:00:00"
            )
            db.add(TransactionReview(
                transaction_id=pending.id,
                status="pending",
                source_type="csv",
            ))
            db.commit()

            summary = get_recurring_payments(db)

            self.assertEqual(summary["recurring_count"], 1)
            self.assertEqual(summary["amount_increase_count"], 1)
            self.assertEqual(
                summary["recurring_payments"][0]["latest_amount_paise"],
                second.amount_paise,
            )
            self.assertEqual(summary["recurring_payments"][0]["transaction_count"], 2)
        finally:
            db.close()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
