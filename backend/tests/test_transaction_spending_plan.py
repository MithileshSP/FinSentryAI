import unittest
from datetime import date, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes.transactions import (
    get_transaction_spending_plan,
    update_transaction_spending_plan,
)
from app.database.connection import Base
from app.database.models import Account, Transaction, User
from app.schemas.transaction_spending_plan import (
    SpendingPlanUpdate,
    TransactionSpendingPlanResponse,
)
from app.services.transaction_spending_plan import (
    build_transaction_spending_plan,
)


class TransactionSpendingPlanTests(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        user = User(name="Plan User", email="spending-plan-test@example.com")
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        account = Account(
            user_id=self.user_id,
            account_name="Plan account",
            account_type="bank",
        )
        self.db.add(account)
        self.db.commit()
        self.account_id = account.id

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def transaction(
        transaction_id,
        *,
        amount,
        direction,
        transaction_type,
        day,
        merchant="Example",
        is_recurring=False,
    ):
        return {
            "id": transaction_id,
            "amount_paise": amount,
            "direction": direction,
            "transaction_type": transaction_type,
            "transaction_date": datetime.fromisoformat(day),
            "merchant": merchant,
            "description": merchant,
            "is_recurring": is_recurring,
        }

    def test_plan_calculates_safe_spend_and_flags_unsustainable_pace(self):
        transactions = [
            self.transaction(
                1,
                amount=1200000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                day="2026-12-10T12:00:00",
                merchant="Shopping",
            ),
            self.transaction(
                2,
                amount=500000,
                direction="EXPENSE",
                transaction_type="RECURRING_SUBSCRIPTION",
                day="2026-11-20T12:00:00",
                merchant="Internet",
                is_recurring=True,
            ),
        ]

        result = build_transaction_spending_plan(
            transactions,
            today=date(2026, 12, 17),
            configured_monthly_income_paise=3000000,
            planned_savings_paise=450000,
        )
        response = TransactionSpendingPlanResponse.model_validate(result)

        self.assertEqual(response.recorded_expenses_paise, 1200000)
        self.assertEqual(response.upcoming_commitments_paise, 500000)
        self.assertEqual(response.upcoming_commitments[0].due_date, date(2026, 12, 20))
        self.assertEqual(response.discretionary_budget_paise, 2050000)
        self.assertEqual(response.safe_to_spend_paise, 850000)
        self.assertEqual(response.remaining_daily_allowance_paise, 56666)
        self.assertAlmostEqual(response.budget_consumption_percent, 58.5)
        self.assertTrue(response.unsustainable_pace)
        self.assertIn("current spending pace", response.warning)

    def test_historical_income_is_used_when_no_manual_income_is_set(self):
        transactions = [
            self.transaction(
                index,
                amount=3000000,
                direction="INCOME",
                transaction_type="SALARY",
                day=day,
                merchant="Employer",
            )
            for index, day in enumerate(
                (
                    "2026-09-01T09:00:00",
                    "2026-10-01T09:00:00",
                    "2026-11-01T09:00:00",
                ),
                start=1,
            )
        ]

        result = build_transaction_spending_plan(
            transactions,
            today=date(2026, 12, 17),
            configured_monthly_income_paise=None,
            planned_savings_paise=0,
        )

        self.assertEqual(result["income_source"], "historical_average")
        self.assertEqual(result["income_months_used"], 3)
        self.assertEqual(result["monthly_available_income_paise"], 3000000)
        self.assertEqual(result["safe_to_spend_paise"], 3000000)

    def test_repeated_monthly_history_forecasts_a_commitment(self):
        transactions = [
            self.transaction(
                index,
                amount=250000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                day=day,
                merchant="Internet",
            )
            for index, day in enumerate(
                (
                    "2026-09-20T12:00:00",
                    "2026-10-20T12:00:00",
                    "2026-11-20T12:00:00",
                ),
                start=1,
            )
        ]

        result = build_transaction_spending_plan(
            transactions,
            today=date(2026, 12, 17),
            configured_monthly_income_paise=3000000,
            planned_savings_paise=0,
        )

        self.assertEqual(result["upcoming_commitments_paise"], 250000)
        self.assertEqual(result["upcoming_commitments"][0]["due_date"], date(2026, 12, 20))
        self.assertEqual(result["upcoming_commitments"][0]["basis"], "repeated_history")

    def test_missing_income_does_not_present_a_false_safe_to_spend_amount(self):
        result = build_transaction_spending_plan(
            [],
            today=date(2026, 12, 17),
            configured_monthly_income_paise=None,
            planned_savings_paise=0,
        )

        self.assertIsNone(result["safe_to_spend_paise"])
        self.assertIsNone(result["remaining_daily_allowance_paise"])
        self.assertEqual(result["income_source"], "not_configured")
        self.assertIn("Set monthly available income", result["warning"])

    def test_savings_plan_is_saved_and_returned_by_api_handlers(self):
        initial = get_transaction_spending_plan(self.db)
        self.assertIsNone(initial["configured_monthly_income_paise"])
        self.assertEqual(initial["planned_savings_paise"], 0)

        updated = update_transaction_spending_plan(
            SpendingPlanUpdate(
                monthly_available_income_paise=3000000,
                planned_savings_paise=450000,
            ),
            self.db,
        )
        response = TransactionSpendingPlanResponse.model_validate(updated)
        self.assertEqual(response.configured_monthly_income_paise, 3000000)
        self.assertEqual(response.planned_savings_paise, 450000)

        persisted = get_transaction_spending_plan(self.db)
        self.assertEqual(persisted["monthly_available_income_paise"], 3000000)
        self.assertEqual(persisted["planned_savings_paise"], 450000)


if __name__ == "__main__":
    unittest.main()
