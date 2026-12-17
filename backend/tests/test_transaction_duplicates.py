import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes.transactions import (
    check_transaction_duplicates,
    create_transaction_import,
)
from app.database.connection import Base
from app.database.models import Account, Transaction, User
from app.schemas.transaction import (
    TransactionDuplicateCheckCreate,
    TransactionDuplicateCheckResponse,
    TransactionImportCreate,
)


class TransactionDuplicateTests(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        user = User(name="Duplicate User", email="duplicate-test@example.com")
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        account = Account(
            user_id=self.user_id,
            account_name="Duplicate account",
            account_type="bank",
        )
        self.db.add(account)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def record(*, row_number=1, **overrides):
        transaction = {
            "amount_paise": 45000,
            "direction": "expense",
            "description": "Swiggy order",
            "merchant": "Swiggy",
            "category": "Food",
            "transaction_date": "2026-12-16T12:00:00",
        }
        transaction.update(overrides.pop("transaction", {}))
        return {"row_number": row_number, "transaction": transaction, **overrides}

    def import_records(self, source, *records):
        return create_transaction_import(
            TransactionImportCreate.model_validate({
                "source": source,
                "records": list(records),
            }),
            self.db,
        )

    def check(self, source, *records):
        return check_transaction_duplicates(
            TransactionDuplicateCheckCreate.model_validate({
                "source": source,
                "records": list(records),
            }),
            self.db,
        )

    def test_preview_finds_cross_source_match_with_explanation(self):
        self.import_records("csv", self.record())

        result = self.check(
            "message",
            self.record(
                transaction={
                    "description": "Paid Swiggy",
                    "transaction_date": "2026-12-16T13:00:00",
                },
            ),
        )

        response = TransactionDuplicateCheckResponse.model_validate(result)
        matches = response.results[0].matches
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].source, "CSV")
        self.assertIn("Same amount", matches[0].reasons)
        self.assertIn("Transaction date/time within 24 hours", matches[0].reasons)
        self.assertGreaterEqual(
            matches[0].match_score,
            0.65,
        )

    def test_reference_match_is_detected_even_when_other_fields_differ(self):
        self.import_records(
            "manual",
            self.record(
                transaction={
                    "external_ref": "UPI-ABC-123",
                },
            ),
        )
        result = self.check(
            "csv",
            self.record(
                transaction={
                    "amount_paise": 125000,
                    "description": "Different payee",
                    "merchant": "Different payee",
                    "external_ref": "upi-abc-123",
                    "transaction_date": "2026-12-20T12:00:00",
                },
            ),
        )

        match = result["results"][0]["matches"][0]
        self.assertIn("Same external reference", match["reasons"])
        self.assertEqual(match["match_score"], 1.0)

    def test_different_merchant_or_date_is_not_a_fuzzy_match(self):
        self.import_records("csv", self.record())

        different_merchant = self.check(
            "manual",
            self.record(transaction={"merchant": "Book Shop", "description": "Book Shop"}),
        )
        distant_date = self.check(
            "manual",
            self.record(transaction={"transaction_date": "2026-12-19T12:00:00"}),
        )

        self.assertEqual(different_merchant["results"][0]["matches"], [])
        self.assertEqual(distant_date["results"][0]["matches"], [])

    def test_preview_matches_prior_rows_in_same_batch(self):
        result = self.check("csv", self.record(row_number=2), self.record(row_number=3))

        self.assertEqual(result["results"][0]["matches"], [])
        match = result["results"][1]["matches"][0]
        self.assertEqual(match["row_number"], 2)
        self.assertEqual(match["source"], "CSV")

    def test_import_requires_resolution_and_kept_duplicate_is_marked(self):
        self.import_records("csv", self.record())

        with self.assertRaises(HTTPException) as raised:
            self.import_records("message", self.record())
        self.assertEqual(raised.exception.status_code, 409)

        self.import_records(
            "message",
            self.record(duplicate_resolution="keep"),
        )
        saved = self.db.query(Transaction).order_by(Transaction.id.desc()).first()
        self.assertTrue(saved.is_duplicate)

    def test_skipped_duplicate_is_not_saved_or_counted_as_rejected(self):
        self.import_records("csv", self.record())

        result = self.import_records(
            "message",
            self.record(duplicate_resolution="skip"),
        )

        self.assertEqual(result.total_count, 0)
        self.assertEqual(result.successful_count, 0)
        self.assertEqual(result.rejected_count, 0)
        self.assertEqual(self.db.query(Transaction).count(), 1)


if __name__ == "__main__":
    unittest.main()
