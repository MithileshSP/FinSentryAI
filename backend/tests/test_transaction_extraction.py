import unittest
from datetime import datetime

from app.services.transaction_extraction import extract_transaction_message


class TransactionExtractionTests(unittest.TestCase):

    def test_extracts_upi_expense_fields(self):
        result = extract_transaction_message(
            "Rs. 450 debited from A/c XX1234 to Swiggy via UPI. "
            "UPI Ref No: 601234567890 on 16/12/2026."
        )

        self.assertEqual(result.transaction.amount_paise, 45000)
        self.assertEqual(result.transaction.direction, "expense")
        self.assertEqual(result.transaction.merchant, "Swiggy")
        self.assertEqual(result.transaction.category, "Food")
        self.assertEqual(result.transaction.payment_method, "UPI")
        self.assertEqual(result.transaction.external_ref, "601234567890")
        self.assertEqual(result.transaction.transaction_date, datetime(2026, 12, 16))
        self.assertGreater(result.overall_confidence, 0.9)

    def test_extracts_credit_and_reference_from_another_format(self):
        result = extract_transaction_message(
            "A/c XX1234 credited by INR 2,500.00 from Acme Payroll "
            "on Dec 15, 2026. Transaction ID: SAL2026121501"
        )

        self.assertEqual(result.transaction.amount_paise, 250000)
        self.assertEqual(result.transaction.direction, "income")
        self.assertEqual(result.transaction.merchant, "Acme Payroll")
        self.assertEqual(result.transaction.external_ref, "SAL2026121501")
        self.assertEqual(result.transaction.transaction_date, datetime(2026, 12, 15))

    def test_selects_transaction_amount_not_later_balance(self):
        result = extract_transaction_message(
            "INR 450.00 debited to Zomato via UPI. Available balance Rs 15,000.00"
        )

        self.assertEqual(result.transaction.amount_paise, 45000)
        self.assertEqual(result.transaction.merchant, "Zomato")

    def test_unrecognized_fields_are_missing_and_low_confidence(self):
        result = extract_transaction_message("Your bank account was updated.")

        self.assertIsNone(result.transaction.amount_paise)
        self.assertIsNone(result.transaction.direction)
        self.assertIsNone(result.transaction.transaction_date)
        self.assertEqual(result.field_confidence["amount_paise"], 0)
        self.assertEqual(result.field_confidence["direction"], 0)
        self.assertEqual(result.overall_confidence, 0)


if __name__ == "__main__":
    unittest.main()
