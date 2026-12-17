import unittest
from datetime import date, datetime
from types import SimpleNamespace

from app.schemas.transaction_dashboard import TransactionDashboardResponse
from app.services.transaction_dashboard import build_transaction_dashboard


class TransactionDashboardTests(unittest.TestCase):

    @staticmethod
    def transaction(
        transaction_id,
        *,
        amount,
        direction,
        transaction_type,
        category,
        merchant,
        day,
        is_duplicate=False,
    ):
        return SimpleNamespace(
            id=transaction_id,
            amount_paise=amount,
            direction=direction,
            transaction_type=transaction_type,
            category=category,
            merchant=merchant,
            description=f"{merchant} transaction",
            transaction_date=datetime.fromisoformat(day),
            is_duplicate=is_duplicate,
        )

    def test_dashboard_aggregates_expenses_comparison_and_insights(self):
        transactions = [
            self.transaction(
                1,
                amount=100000,
                direction="INCOME",
                transaction_type="SALARY",
                category="Salary",
                merchant="Employer",
                day="2026-12-10T09:00:00",
            ),
            self.transaction(
                2,
                amount=12000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Food",
                merchant="Grocer",
                day="2026-12-02T09:00:00",
            ),
            self.transaction(
                3,
                amount=10000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Food",
                merchant="Grocer",
                day="2026-11-02T09:00:00",
            ),
            self.transaction(
                4,
                amount=9000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Transportation",
                merchant="CabCo",
                day="2026-12-04T09:00:00",
            ),
            self.transaction(
                5,
                amount=5000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Transportation",
                merchant="CabCo",
                day="2026-11-04T09:00:00",
            ),
            self.transaction(
                6,
                amount=5000,
                direction="INCOME",
                transaction_type="REFUND",
                category="Food",
                merchant="Grocer",
                day="2026-12-05T09:00:00",
            ),
            self.transaction(
                7,
                amount=200000,
                direction="EXPENSE",
                transaction_type="INTERNAL_TRANSFER",
                category="Transfers",
                merchant="Own account",
                day="2026-12-06T09:00:00",
            ),
        ]

        result = build_transaction_dashboard(
            transactions,
            date(2026, 12, 17),
        )
        response = TransactionDashboardResponse.model_validate(result)

        self.assertEqual(response.total_income_paise, 100000)
        self.assertEqual(response.total_expenses_paise, 36000)
        self.assertEqual(response.net_savings_paise, 69000)
        self.assertEqual(response.current_month_spending_paise, 16000)
        self.assertEqual(response.previous_month_spending_paise, 15000)
        self.assertAlmostEqual(response.spending_change_percent, 6.7)
        self.assertEqual(len(response.daily_spending), 17)
        self.assertEqual(sum(day.spending_paise for day in response.daily_spending), 21000)
        self.assertEqual(response.category_spending[0].category, "Food")
        self.assertAlmostEqual(response.category_spending[0].share_percent, 57.1)
        self.assertEqual(response.top_merchants[0].merchant, "Grocer")
        self.assertTrue(any(
            "Transportation spending increased by 80%" in insight.message
            for insight in response.insights
        ))
        self.assertTrue(any(
            "Food accounts for 57%" in insight.message
            for insight in response.insights
        ))
        self.assertEqual(response.recent_transactions[0].id, 1)
        self.assertEqual(response.unusual_spending_insights, [])

    def test_dashboard_handles_month_without_previous_spending(self):
        result = build_transaction_dashboard(
            [self.transaction(
                1,
                amount=7000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Food",
                merchant="Cafe",
                day="2026-12-12T10:00:00",
            )],
            date(2026, 12, 17),
        )

        self.assertIsNone(result["spending_change_percent"])
        self.assertEqual(result["previous_month_spending_paise"], 0)
        self.assertTrue(result["insights"])

    def test_category_spending_pace_uses_three_month_personal_baseline(self):
        transactions = [
            self.transaction(
                index,
                amount=10000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Entertainment",
                merchant="Streaming",
                day=day,
            )
            for index, day in enumerate(
                (
                    "2026-09-10T12:00:00",
                    "2026-10-10T12:00:00",
                    "2026-11-10T12:00:00",
                ),
                start=1,
            )
        ]
        transactions.append(self.transaction(
            4,
            amount=13000,
            direction="EXPENSE",
            transaction_type="REGULAR_EXPENSE",
            category="Entertainment",
            merchant="Streaming",
            day="2026-12-10T12:00:00",
        ))

        result = build_transaction_dashboard(transactions, date(2026, 12, 17))
        response = TransactionDashboardResponse.model_validate(result)
        insight = next(
            item for item in response.unusual_spending_insights
            if item.kind == "category_pace"
        )

        self.assertEqual(insight.category, "Entertainment")
        self.assertAlmostEqual(insight.ratio, 2.3, places=1)
        self.assertIn("2.3× your usual pace", insight.message)

    def test_flags_new_category_after_personal_history_and_ignores_transfers(self):
        transactions = [
            self.transaction(
                index,
                amount=10000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Food",
                merchant="Cafe",
                day=day,
            )
            for index, day in enumerate(
                ("2026-10-05T12:00:00", "2026-11-05T12:00:00"),
                start=1,
            )
        ]
        transactions.extend([
            self.transaction(
                3,
                amount=30000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Travel",
                merchant="Airline",
                day="2026-12-12T12:00:00",
            ),
            self.transaction(
                4,
                amount=90000,
                direction="EXPENSE",
                transaction_type="INTERNAL_TRANSFER",
                category="Investments",
                merchant="Own account",
                day="2026-12-13T12:00:00",
            ),
            self.transaction(
                5,
                amount=80000,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Shopping",
                merchant="Duplicate purchase",
                day="2026-12-14T12:00:00",
                is_duplicate=True,
            ),
        ])

        result = build_transaction_dashboard(transactions, date(2026, 12, 17))
        unusual = result["unusual_spending_insights"]

        self.assertTrue(any(
            item["kind"] == "new_category" and item["category"] == "Travel"
            for item in unusual
        ))
        self.assertFalse(any(
            item["category"] in {"Investments", "Shopping"}
            for item in unusual
        ))

    def test_identifies_unusual_purchase_and_transaction_frequency(self):
        historical = [
            self.transaction(
                index,
                amount=amount,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Food",
                merchant="Restaurant",
                day=day,
            )
            for index, (amount, day) in enumerate(
                (
                    (5000, "2026-09-02T12:00:00"),
                    (4000, "2026-09-06T12:00:00"),
                    (5000, "2026-10-02T12:00:00"),
                    (4000, "2026-10-06T12:00:00"),
                    (5000, "2026-11-02T12:00:00"),
                    (4000, "2026-11-06T12:00:00"),
                ),
                start=1,
            )
        ]
        current = [
            self.transaction(
                index,
                amount=amount,
                direction="EXPENSE",
                transaction_type="REGULAR_EXPENSE",
                category="Food",
                merchant=merchant,
                day=day,
            )
            for index, (amount, merchant, day) in enumerate(
                (
                    (25000, "Restaurant", "2026-12-05T12:00:00"),
                    (1000, "Cafe", "2026-12-07T12:00:00"),
                    (1000, "Cafe", "2026-12-10T12:00:00"),
                    (1000, "Cafe", "2026-12-15T12:00:00"),
                ),
                start=7,
            )
        ]

        result = build_transaction_dashboard(
            historical + current,
            date(2026, 12, 17),
        )
        kinds = {
            insight["kind"]
            for insight in result["unusual_spending_insights"]
        }

        self.assertIn("unusual_purchase", kinds)
        self.assertIn("transaction_frequency", kinds)

    def test_no_unusual_pattern_without_sufficient_personal_history(self):
        transactions = [self.transaction(
            1,
            amount=50000,
            direction="EXPENSE",
            transaction_type="REGULAR_EXPENSE",
            category="Food",
            merchant="Cafe",
            day="2026-12-10T12:00:00",
        )]

        result = build_transaction_dashboard(transactions, date(2026, 12, 17))

        self.assertEqual(result["unusual_spending_insights"], [])


if __name__ == "__main__":
    unittest.main()
