import unittest
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes.transactions import (
    bulk_approve_transaction_reviews,
    create_transaction_import,
    get_transaction_review_summary,
    get_transaction_reviews,
    get_transactions,
    update_transaction_review,
)
from app.database.connection import Base
from app.database.models import Account, TransactionReview, User
from app.schemas.transaction import TransactionImportCreate
from app.schemas.transaction_review import (
    BulkReviewApproveRequest,
    TransactionReviewResponse,
    TransactionReviewUpdate,
)
from app.services.category_service import predict_category


class TransactionReviewTests(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        user = User(name="Review User", email="review-test@example.com")
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        self.db.add(Account(
            user_id=self.user_id,
            account_name="Review account",
            account_type="bank",
        ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def create_pending_review(self, *, confidence=0.55, amount_paise=45000):
        create_transaction_import(
            TransactionImportCreate.model_validate({
                "source": "csv",
                "filename": "statement.csv",
                "records": [{
                    "row_number": 2,
                    "transaction": {
                        "amount_paise": amount_paise,
                        "direction": "expense",
                        "description": "Swiggy order",
                        "merchant": "Swiggy",
                        "category": "Food",
                        "transaction_date": "2026-12-16T12:00:00",
                    },
                    "original_source": "{\"Narration\":\"Swiggy order\"}",
                    "confidence": confidence,
                }],
            }),
            self.db,
        )
        return self.db.query(TransactionReview).order_by(
            TransactionReview.id.desc()
        ).first()

    def test_imported_transactions_are_hidden_from_reports_until_approved(self):
        review = self.create_pending_review()

        self.assertEqual(review.status, "pending")
        self.assertEqual(review.original_source, "{\"Narration\":\"Swiggy order\"}")
        self.assertEqual(get_transactions(self.db), [])
        inbox = get_transaction_reviews("pending", False, 200, self.db)
        self.assertEqual(len(inbox), 1)
        self.assertEqual(inbox[0]["transaction"].merchant, "Swiggy")
        response = TransactionReviewResponse.model_validate(inbox[0])
        self.assertEqual(response.source_type, "csv")

    def test_approval_edits_transaction_and_makes_it_reportable(self):
        review = self.create_pending_review()

        result = update_transaction_review(
            review.id,
            TransactionReviewUpdate(
                status="approved",
                merchant="Local Cafe",
                amount_paise=52000,
                category="Food",
                transaction_date=datetime(2026, 12, 15, 12),
            ),
            self.db,
        )

        self.assertEqual(result["status"], "approved")
        self.assertTrue(result["corrected"])
        report_transactions = get_transactions(self.db)
        self.assertEqual(len(report_transactions), 1)
        self.assertEqual(report_transactions[0].merchant, "Local Cafe")
        self.assertEqual(report_transactions[0].amount_paise, 52000)
        response = TransactionReviewResponse.model_validate(result)
        self.assertEqual(response.transaction.category, "Food")
        prediction = predict_category(
            self.db,
            user_id=self.user_id,
            merchant="Local Cafe",
            description="card purchase",
        )
        self.assertEqual(prediction.category, "Food")
        self.assertEqual(prediction.source, "user_rule")

    def test_rejection_keeps_transaction_out_of_reports(self):
        review = self.create_pending_review()
        update_transaction_review(
            review.id,
            TransactionReviewUpdate(status="rejected"),
            self.db,
        )

        self.assertEqual(get_transactions(self.db), [])
        summary = get_transaction_review_summary(self.db)
        self.assertEqual(summary["rejected_count"], 1)

    def test_manual_entries_are_approved_on_creation(self):
        create_transaction_import(
            TransactionImportCreate.model_validate({
                "source": "manual",
                "records": [{
                    "row_number": 1,
                    "transaction": {
                        "amount_paise": 25000,
                        "direction": "expense",
                        "description": "Manual groceries",
                        "category": "Food",
                        "transaction_date": "2026-12-16T12:00:00",
                    },
                }],
            }),
            self.db,
        )

        review = self.db.query(TransactionReview).first()
        self.assertEqual(review.status, "approved")
        self.assertEqual(len(get_transactions(self.db)), 1)

    def test_low_confidence_filter_and_bulk_approval(self):
        low_confidence_review = self.create_pending_review(confidence=0.4)
        regular_review = self.create_pending_review(
            confidence=0.95,
            amount_paise=46000,
        )
        low_confidence = get_transaction_reviews("pending", True, 200, self.db)

        self.assertEqual([item["id"] for item in low_confidence], [low_confidence_review.id])
        result = bulk_approve_transaction_reviews(
            BulkReviewApproveRequest(
                review_ids=[low_confidence_review.id, regular_review.id],
            ),
            self.db,
        )

        self.assertEqual(result["approved_count"], 2)
        self.assertEqual(len(get_transactions(self.db)), 2)
        self.assertEqual(get_transaction_review_summary(self.db)["pending_count"], 0)


if __name__ == "__main__":
    unittest.main()
