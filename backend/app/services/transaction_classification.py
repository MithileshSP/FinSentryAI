from datetime import datetime, timezone
import re
from typing import Any, Iterable


INTERNAL_TRANSFER_PATTERN = re.compile(
    r"\b(?:self[- ]?transfer|internal transfer|own (?:bank )?(?:account|a/?c)|"
    r"(?:transfer|fund transfer) (?:to|from) (?:my|own) (?:account|a/?c)|"
    r"between (?:my|own) accounts?|to self)\b",
    re.IGNORECASE,
)
ACCOUNT_TO_ACCOUNT_PATTERN = re.compile(
    r"\b(?:a/c|account)\s*[x*0-9]{3,}\s*(?:to|->)\s*"
    r"(?:a/c|account)\s*[x*0-9]{3,}\b",
    re.IGNORECASE,
)
REFUND_PATTERN = re.compile(
    r"\b(?:refund(?:ed)?|reversal|reversed|chargeback|returned payment)\b",
    re.IGNORECASE,
)
SALARY_PATTERN = re.compile(r"\b(?:salary|payroll|wages)\b", re.IGNORECASE)
LOAN_PATTERN = re.compile(
    r"\b(?:emi|loan repayment|loan installment|loan instalment|mortgage|"
    r"home loan|car loan|education loan)\b",
    re.IGNORECASE,
)
CASH_WITHDRAWAL_PATTERN = re.compile(
    r"\b(?:atm|cash withdrawal|cash wdl|atm wdl|withdrawal at)\b",
    re.IGNORECASE,
)
SUBSCRIPTION_PATTERN = re.compile(
    r"\b(?:subscription|auto[- ]?renew(?:al)?|renewal|membership fee|"
    r"netflix|spotify|youtube premium|hotstar|prime video|apple music|"
    r"google one|microsoft 365|adobe creative|dropbox|icloud)\b",
    re.IGNORECASE,
)


def _value(transaction: Any, field: str) -> Any:
    if isinstance(transaction, dict):
        return transaction.get(field)
    return getattr(transaction, field, None)


def _transaction_text(transaction: Any) -> str:
    return " ".join(
        str(value)
        for value in (
            _value(transaction, "merchant"),
            _value(transaction, "description"),
            _value(transaction, "payment_method"),
        )
        if value
    )


def _normalized_merchant(transaction: Any) -> str:
    return " ".join(
        re.findall(
            r"[^\W_]+",
            str(_value(transaction, "merchant") or "").casefold(),
            flags=re.UNICODE,
        )
    )


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _has_recurring_history(
    transaction: Any,
    history: Iterable[Any],
) -> bool:
    merchant = _normalized_merchant(transaction)
    transaction_date = _as_datetime(_value(transaction, "transaction_date"))
    amount = _value(transaction, "amount_paise")
    if (
        not merchant
        or transaction_date is None
        or amount is None
        or str(_value(transaction, "direction") or "").casefold() != "expense"
    ):
        return False

    matching_dates = []
    for candidate in history:
        candidate_type = str(
            _value(candidate, "transaction_type") or ""
        ).upper()
        if candidate_type == "INTERNAL_TRANSFER":
            continue
        if (
            _value(candidate, "amount_paise") == amount
            and str(_value(candidate, "direction") or "").casefold() == "expense"
            and _normalized_merchant(candidate) == merchant
        ):
            candidate_date = _as_datetime(_value(candidate, "transaction_date"))
            if candidate_date and candidate_date < transaction_date:
                matching_dates.append(candidate_date)

    dates = sorted([*matching_dates, transaction_date])
    recurring_intervals = 0
    for previous, current in zip(dates, dates[1:]):
        days = (current - previous).days
        if 6 <= days <= 8 or 26 <= days <= 35:
            recurring_intervals += 1
        else:
            recurring_intervals = 0
        if recurring_intervals >= 2:
            return True
    return False


def classify_transaction(
    transaction: Any,
    history: Iterable[Any] = (),
) -> dict[str, Any]:
    text = _transaction_text(transaction)
    direction = str(_value(transaction, "direction") or "").casefold()

    if (
        INTERNAL_TRANSFER_PATTERN.search(text)
        or ACCOUNT_TO_ACCOUNT_PATTERN.search(text)
    ):
        transaction_type = "INTERNAL_TRANSFER"
        confidence = 0.96
        reason = "The description identifies a transfer between your own accounts."
    elif REFUND_PATTERN.search(text):
        transaction_type = "REFUND"
        confidence = 0.94
        reason = "The description contains a refund or reversal indicator."
    elif direction == "income" and SALARY_PATTERN.search(text):
        transaction_type = "SALARY"
        confidence = 0.96
        reason = "The income description identifies salary or payroll."
    elif direction == "expense" and LOAN_PATTERN.search(text):
        transaction_type = "LOAN_REPAYMENT"
        confidence = 0.93
        reason = "The description identifies a loan or EMI repayment."
    elif direction == "expense" and CASH_WITHDRAWAL_PATTERN.search(text):
        transaction_type = "CASH_WITHDRAWAL"
        confidence = 0.94
        reason = "The description identifies an ATM or cash withdrawal."
    elif direction == "expense" and SUBSCRIPTION_PATTERN.search(text):
        transaction_type = "RECURRING_SUBSCRIPTION"
        confidence = 0.93
        reason = "The merchant or description identifies a subscription or renewal."
    elif direction == "expense" and _has_recurring_history(transaction, history):
        transaction_type = "RECURRING_SUBSCRIPTION"
        confidence = 0.86
        reason = "The same merchant and amount recur on a regular schedule."
    elif direction == "income":
        transaction_type = "INCOME"
        confidence = 0.72
        reason = "The transaction is an inflow without a more specific income signal."
    else:
        transaction_type = "REGULAR_EXPENSE"
        confidence = 0.68
        reason = "No specific transaction type was identified."

    return {
        "transaction_type": transaction_type,
        "confidence": confidence,
        "reason": reason,
        "source": "rules",
    }
