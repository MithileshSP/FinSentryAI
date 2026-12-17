export const TRANSACTION_TYPES = [
  { value: "REGULAR_EXPENSE", label: "Regular expense" },
  { value: "INCOME", label: "Income" },
  { value: "SALARY", label: "Salary" },
  { value: "REFUND", label: "Refund" },
  { value: "INTERNAL_TRANSFER", label: "Internal transfer" },
  { value: "RECURRING_SUBSCRIPTION", label: "Recurring subscription" },
  { value: "CASH_WITHDRAWAL", label: "Cash withdrawal" },
  { value: "LOAN_REPAYMENT", label: "Loan repayment" },
];

export function transactionTypeLabel(value) {
  return TRANSACTION_TYPES.find((type) => type.value === value)?.label || value;
}
