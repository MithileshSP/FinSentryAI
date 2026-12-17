from calendar import monthrange
from datetime import date, datetime, timedelta
import re
from typing import Any, Iterable


RECURRENCE_INTERVALS = {
    "weekly": (6, 8),
    "monthly": (25, 38),
    "annual": (330, 400),
}


def _value(transaction: Any, field: str) -> Any:
    if isinstance(transaction, dict):
        return transaction.get(field)
    return getattr(transaction, field, None)


def _date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _is_expense(transaction: Any) -> bool:
    transaction_type = str(
        _value(transaction, "transaction_type") or ""
    ).upper()
    return (
        str(_value(transaction, "direction") or "").upper() == "EXPENSE"
        and transaction_type not in {"REFUND", "INTERNAL_TRANSFER"}
        and not bool(_value(transaction, "is_duplicate"))
    )


def _merchant_key(transaction: Any) -> tuple[str, str]:
    label = str(
        _value(transaction, "merchant")
        or _value(transaction, "description")
        or ""
    ).strip()
    normalized = " ".join(
        re.findall(r"[^\W_]+", label.casefold(), flags=re.UNICODE)
    )
    return normalized, label


def _cadence(intervals: list[int]) -> tuple[str | None, int]:
    if not intervals:
        return None, 0
    recent = intervals[-3:]
    matches = {
        cadence: sum(lower <= interval <= upper for interval in recent)
        for cadence, (lower, upper) in RECURRENCE_INTERVALS.items()
    }
    cadence, count = max(
        matches.items(),
        key=lambda item: (item[1], item[0] == "monthly"),
    )
    required = 1 if len(recent) == 1 else 2
    if count < required:
        return None, count
    return cadence, count


def _next_due(last_paid: date, cadence: str) -> date:
    if cadence == "weekly":
        return last_paid + timedelta(days=7)
    if cadence == "annual":
        year = last_paid.year + 1
        return date(year, last_paid.month, min(
            last_paid.day,
            monthrange(year, last_paid.month)[1],
        ))
    year = last_paid.year + (last_paid.month == 12)
    month = 1 if last_paid.month == 12 else last_paid.month + 1
    return date(year, month, min(last_paid.day, monthrange(year, month)[1]))


def analyze_recurring_payments(
    transactions: Iterable[Any],
    *,
    as_of: date,
) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    earliest_date = as_of - timedelta(days=400)
    for transaction in transactions:
        paid_on = _date(_value(transaction, "transaction_date"))
        if (
            paid_on is None
            or paid_on > as_of
            or paid_on < earliest_date
            or not _is_expense(transaction)
        ):
            continue
        key, label = _merchant_key(transaction)
        if not key:
            continue
        group = grouped.setdefault(
            key,
            {"merchant": label, "transactions": []},
        )
        group["transactions"].append(transaction)

    payments = []
    for group in grouped.values():
        records_by_day: dict[date, Any] = {}
        for transaction in group["transactions"]:
            paid_on = _date(_value(transaction, "transaction_date"))
            if paid_on is not None:
                previous = records_by_day.get(paid_on)
                if previous is None or (
                    int(_value(transaction, "id") or 0)
                    > int(_value(previous, "id") or 0)
                ):
                    records_by_day[paid_on] = transaction
        records = [
            (paid_on, transaction)
            for paid_on, transaction in sorted(records_by_day.items())
        ]
        if not records:
            continue

        dates = [record[0] for record in records]
        intervals = [
            (current - previous).days
            for previous, current in zip(dates, dates[1:])
        ]
        cadence, matching_intervals = _cadence(intervals)
        classified = any(
            bool(_value(transaction, "is_recurring"))
            or str(_value(transaction, "transaction_type") or "").upper()
            == "RECURRING_SUBSCRIPTION"
            for _, transaction in records
        )
        is_subscription = any(
            str(_value(transaction, "transaction_type") or "").upper()
            == "RECURRING_SUBSCRIPTION"
            for _, transaction in records
        )
        if cadence is None and classified:
            cadence = "monthly"
        if cadence is None:
            continue

        last_paid, latest_transaction = records[-1]
        previous_transaction = records[-2][1] if len(records) > 1 else None
        latest_amount = int(_value(latest_transaction, "amount_paise") or 0)
        previous_amount = (
            int(_value(previous_transaction, "amount_paise") or 0)
            if previous_transaction is not None
            else None
        )
        amount_change = (
            latest_amount - previous_amount
            if previous_amount is not None
            else None
        )
        amount_change_percent = (
            round(amount_change / previous_amount * 100, 1)
            if previous_amount and amount_change is not None
            else None
        )
        next_payment_date = _next_due(last_paid, cadence)
        grace_days = {"weekly": 10, "monthly": 15, "annual": 30}[cadence]
        possibly_forgotten = next_payment_date < as_of - timedelta(days=grace_days)
        confidence = (
            0.93 if matching_intervals >= 2
            else 0.76 if matching_intervals == 1
            else 0.58
        )
        if classified:
            confidence = max(confidence, 0.62)
        if len(records) >= 3 and matching_intervals >= 2:
            confidence = 0.9 if classified else 0.86

        payments.append({
            "merchant": group["merchant"],
            "category": _value(latest_transaction, "category"),
            "recurrence": cadence,
            "is_subscription": is_subscription,
            "transaction_count": len(records),
            "confidence": confidence,
            "last_paid_on": last_paid,
            "next_payment_date": next_payment_date,
            "latest_amount_paise": latest_amount,
            "previous_amount_paise": previous_amount,
            "amount_change_paise": amount_change,
            "amount_change_percent": amount_change_percent,
            "amount_increased": amount_change is not None and amount_change > 0,
            "amount_changed": amount_change is not None and amount_change != 0,
            "possibly_forgotten": possibly_forgotten,
            "detection_basis": (
                "classified_and_repeated"
                if classified and matching_intervals
                else "classified"
                if classified
                else "repeated_history"
            ),
        })

    return sorted(
        payments,
        key=lambda payment: (
            not payment["possibly_forgotten"],
            not payment["amount_increased"],
            payment["next_payment_date"],
            payment["merchant"].casefold(),
        ),
    )
