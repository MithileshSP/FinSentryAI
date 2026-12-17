import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.connection import Base
from app.api.routes.transactions import (
    create_transaction_import,
    predict_transaction_category,
)
from app.database.models import Account, User
from app.schemas.category import CategoryPredictionRequest
from app.schemas.transaction import TransactionImportCreate
from app.services.category_service import (
    list_categories,
    predict_category,
    save_category_rule,
)


class CategoryServiceTests(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        user = User(name="Test User", email="category-test@example.com")
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        self.db.add(Account(
            user_id=self.user_id,
            account_name="Test account",
            account_type="bank",
        ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_known_merchant_prediction_has_merchant_confidence(self):
        prediction = predict_category(
            self.db,
            user_id=self.user_id,
            merchant="Swiggy",
            description="UPI payment",
        )

        self.assertEqual(prediction.category, "Food")
        self.assertEqual(prediction.source, "merchant")
        self.assertEqual(prediction.confidence, 0.9)

    def test_saved_merchant_correction_wins_and_adds_custom_category(self):
        save_category_rule(
            self.db,
            user_id=self.user_id,
            rule_type="merchant",
            match_value="Swiggy",
            category="Office Meals",
        )
        self.db.commit()

        prediction = predict_category(
            self.db,
            user_id=self.user_id,
            merchant=" SWIGGY ",
            description="UPI payment",
        )

        self.assertEqual(prediction.category, "Office Meals")
        self.assertEqual(prediction.source, "user_rule")
        self.assertEqual(prediction.confidence, 0.99)
        self.assertIn("Office Meals", list_categories(self.db, self.user_id))

    def test_keyword_rule_matches_description(self):
        save_category_rule(
            self.db,
            user_id=self.user_id,
            rule_type="keyword",
            match_value="monthly rent",
            category="Rent",
        )
        self.db.commit()

        prediction = predict_category(
            self.db,
            user_id=self.user_id,
            merchant=None,
            description="Monthly rent payment",
        )

        self.assertEqual(prediction.category, "Rent")
        self.assertEqual(prediction.source, "user_rule")

    def test_unmatched_transaction_returns_low_confidence_other(self):
        prediction = predict_category(
            self.db,
            user_id=self.user_id,
            merchant=None,
            description="Unrecognized payment",
        )

        self.assertEqual(prediction.category, "Other")
        self.assertEqual(prediction.source, "fallback")
        self.assertLess(prediction.confidence, 0.5)

    def test_imported_category_correction_is_remembered_for_merchant(self):
        result = create_transaction_import(
            TransactionImportCreate.model_validate({
                "source": "message",
                "records": [{
                    "row_number": 1,
                    "transaction": {
                        "amount_paise": 45000,
                        "direction": "expense",
                        "description": "Swiggy order",
                        "merchant": "Swiggy",
                        "category": "Work Meals",
                        "transaction_date": "2026-12-16T12:00:00",
                    },
                    "remember_category": True,
                }],
            }),
            self.db,
        )

        prediction = predict_transaction_category(
            CategoryPredictionRequest(
                merchant="SWIGGY",
                description="UPI payment",
            ),
            self.db,
        )

        self.assertEqual(result.successful_count, 1)
        self.assertEqual(prediction.category, "Work Meals")
        self.assertEqual(prediction.source, "user_rule")


if __name__ == "__main__":
    unittest.main()
