from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import mean
from typing import Any, Iterable

from app.services.transaction_recurring import analyze_recurring_payments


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


def _transaction_type(transaction: Any) -> str:
    return str(_value(transaction, "transaction_type") or "").upper()


def _is_income(transaction: Any) -> bool:
    return (
        str(_value(transaction, "direction") or "").upper() == "INCOME"
        and _transaction_type(transaction) not in {"REFUND", "INTERNAL_TRANSFER"}
    )


def _is_expense(transaction: Any) -> bool:
    return (
        str(_value(transaction, "direction") or "").upper() == "EXPENSE"
        and _transaction_type(transaction) not in {"REFUND", "INTERNAL_TRANSFER"}
    )


def _is_refund(transaction: Any) -> bool:
    return _transaction_type(transaction) == "REFUND"


def _upcoming_commitments(
    transactions: Iterable[Any],
    today: date,
) -> list[dict[str, Any]]:
    month_end = date(today.year, today.month, monthrange(today.year, today.month)[1])
    payments = analyze_recurring_payments(transactions, as_of=today)
    return [
        {
            "merchant": payment["merchant"],
            "amount_paise": payment["latest_amount_paise"],
            "due_date": payment["next_payment_date"],
            "recurrence": payment["recurrence"],
            "basis": (
                "classified_recurring"
                if payment["detection_basis"] != "repeated_history"
                else "repeated_history"
            ),
        }
        for payment in payments
        if today <= payment["next_payment_date"] <= month_end
        and not payment["possibly_forgotten"]
    ]


def _historical_income(
    transactions: Iterable[Any],
    today: date,
) -> tuple[int | None, int]:
    month_totals: dict[tuple[int, int], int] = defaultdict(int)
    month_start = date(today.year, today.month, 1)
    cursor = month_start - timedelta(days=1)
    for _ in range(3):
        key = (cursor.year, cursor.month)
        month_totals[key] = 0
        cursor = date(cursor.year, cursor.month, 1) - timedelta(days=1)

    for transaction in transactions:
        transaction_date = _date(_value(transaction, "transaction_date"))
        if (
            transaction_date is None
            or (transaction_date.year, transaction_date.month) not in month_totals
            or not _is_income(transaction)
        ):
            continue
        month_totals[(transaction_date.year, transaction_date.month)] += int(
            _value(transaction, "amount_paise") or 0
        )

    recorded_months = [amount for amount in month_totals.values() if amount > 0]
    if not recorded_months:
        return None, 0
    return round(mean(recorded_months)), len(recorded_months)


def build_transaction_spending_plan(
    transactions: Iterable[Any],
    *,
    today: date,
    configured_monthly_income_paise: int | None,
    planned_savings_paise: int,
) -> dict[str, Any]:
    transactions = list(transactions)
    historical_income, income_months_used = _historical_income(transactions, today)
    if configured_monthly_income_paise is not None:
        monthly_income = configured_monthly_income_paise
        income_source = "configured"
    elif historical_income is not None:
        monthly_income = historical_income
        income_source = "historical_average"
    else:
        monthly_income = None
        income_source = "not_configured"

    month_start = date(today.year, today.month, 1)
    current_expenses = sum(
        int(_value(transaction, "amount_paise") or 0)
        for transaction in transactions
        if month_start <= (_date(_value(transaction, "transaction_date")) or date.min) <= today
        and _is_expense(transaction)
    )
    current_refunds = sum(
        int(_value(transaction, "amount_paise") or 0)
        for transaction in transactions
        if month_start <= (_date(_value(transaction, "transaction_date")) or date.min) <= today
        and _is_refund(transaction)
    )
    recorded_expenses = max(0, current_expenses - current_refunds)

    commitments = _upcoming_commitments(transactions, today)
    upcoming_commitments_paise = sum(
        item["amount_paise"] for item in commitments
    )
    remaining_days = monthrange(today.year, today.month)[1] - today.day + 1
    discretionary_budget = (
        monthly_income - upcoming_commitments_paise - planned_savings_paise
        if monthly_income is not None
        else None
    )
    safe_to_spend = (
        discretionary_budget - recorded_expenses
        if discretionary_budget is not None
        else None
    )
    daily_allowance = (
        max(0, safe_to_spend) // remaining_days
        if safe_to_spend is not None
        else None
    )
    budget_consumption = (
        round(recorded_expenses / discretionary_budget * 100, 1)
        if discretionary_budget is not None and discretionary_budget > 0
        else None
    )
    days_in_month = monthrange(today.year, today.month)[1]
    projected_spending = round(recorded_expenses / today.day * days_in_month)
    unsustainable_pace = (
        projected_spending > discretionary_budget
        if discretionary_budget is not None
        else None
    )

    warning = None
    if monthly_income is None:
        warning = "Set monthly available income to calculate your spending estimate."
    elif discretionary_budget < 0:
        warning = (
            "Upcoming commitments and planned savings exceed your monthly income "
            "before current spending."
        )
    elif safe_to_spend < 0:
        warning = (
            "Recorded spending is already above the amount left after commitments "
            "and planned savings."
        )
    elif unsustainable_pace:
        warning = (
            "At your current spending pace, you may exceed the amount available "
            "after commitments and planned savings."
        )

    return {
        "month_label": today.strftime("%B %Y"),
        "remaining_days_in_month": remaining_days,
        "monthly_available_income_paise": monthly_income,
        "configured_monthly_income_paise": configured_monthly_income_paise,
        "historical_monthly_income_paise": historical_income,
        "income_source": income_source,
        "income_months_used": income_months_used,
        "recorded_expenses_paise": recorded_expenses,
        "upcoming_commitments_paise": upcoming_commitments_paise,
        "upcoming_commitments": commitments,
        "planned_savings_paise": planned_savings_paise,
        "discretionary_budget_paise": discretionary_budget,
        "safe_to_spend_paise": safe_to_spend,
        "remaining_daily_allowance_paise": daily_allowance,
        "budget_consumption_percent": budget_consumption,
        "projected_month_end_spending_paise": projected_spending,
        "unsustainable_pace": unsustainable_pace,
        "warning": warning,
    }
