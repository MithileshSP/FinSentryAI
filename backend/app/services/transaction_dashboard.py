from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import mean, median
from typing import Any, Iterable


def _value(transaction: Any, field: str) -> Any:
    if isinstance(transaction, dict):
        return transaction.get(field)
    return getattr(transaction, field, None)


def _transaction_date(transaction: Any) -> date | None:
    value = _value(transaction, "transaction_date")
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


def _month_bounds(month: date) -> tuple[date, date]:
    start = date(month.year, month.month, 1)
    return start, start - timedelta(days=1)


def _money(amount_paise: int) -> str:
    return f"₹{amount_paise / 100:,.2f}"


def _monthly_spending(transactions: Iterable[Any], start: date, end: date) -> int:
    expenses = 0
    refunds = 0
    for transaction in transactions:
        transaction_date = _transaction_date(transaction)
        if transaction_date is None or not start <= transaction_date <= end:
            continue
        amount = int(_value(transaction, "amount_paise") or 0)
        if _is_expense(transaction):
            expenses += amount
        elif _is_refund(transaction):
            refunds += amount
    return expenses - refunds


def _category_totals(
    transactions: Iterable[Any],
    start: date,
    end: date,
) -> dict[str, int]:
    totals: dict[str, int] = defaultdict(int)
    labels: dict[str, str] = {}
    for transaction in transactions:
        transaction_date = _transaction_date(transaction)
        if (
            transaction_date is None
            or not start <= transaction_date <= end
            or not _is_expense(transaction)
        ):
            continue
        label = str(_value(transaction, "category") or "Other").strip() or "Other"
        key = label.casefold()
        labels.setdefault(key, label)
        totals[labels[key]] += int(_value(transaction, "amount_paise") or 0)
    return dict(totals)


def _merchant_totals(
    transactions: Iterable[Any],
    start: date,
    end: date,
) -> list[dict[str, Any]]:
    totals: dict[str, dict[str, Any]] = {}
    for transaction in transactions:
        transaction_date = _transaction_date(transaction)
        if (
            transaction_date is None
            or not start <= transaction_date <= end
            or not _is_expense(transaction)
        ):
            continue
        merchant = str(
            _value(transaction, "merchant")
            or _value(transaction, "description")
            or "Unspecified merchant"
        ).strip()
        key = merchant.casefold()
        if key not in totals:
            totals[key] = {
                "merchant": merchant,
                "amount_paise": 0,
                "transaction_count": 0,
            }
        totals[key]["amount_paise"] += int(_value(transaction, "amount_paise") or 0)
        totals[key]["transaction_count"] += 1
    return sorted(
        totals.values(),
        key=lambda item: (-item["amount_paise"], item["merchant"].casefold()),
    )[:5]


def _is_pattern_expense(transaction: Any) -> bool:
    return _is_expense(transaction) and not bool(
        _value(transaction, "is_duplicate")
    )


def _category_label(transaction: Any) -> str:
    return str(_value(transaction, "category") or "Other").strip() or "Other"


def _unusual_spending_insights(
    transactions: list[Any],
    as_of: date,
) -> list[dict[str, Any]]:
    current_start = date(as_of.year, as_of.month, 1)
    history_periods = []
    cursor = current_start - timedelta(days=1)
    for _ in range(3):
        start = date(cursor.year, cursor.month, 1)
        history_periods.append((start, cursor))
        cursor = start - timedelta(days=1)

    labels: dict[str, str] = {}
    current_amounts: dict[str, int] = defaultdict(int)
    current_transactions: dict[str, list[Any]] = defaultdict(list)
    for transaction in transactions:
        transaction_date = _transaction_date(transaction)
        if (
            transaction_date is None
            or not current_start <= transaction_date <= as_of
            or not _is_pattern_expense(transaction)
        ):
            continue
        label = _category_label(transaction)
        key = label.casefold()
        labels.setdefault(key, label)
        current_amounts[key] += int(_value(transaction, "amount_paise") or 0)
        current_transactions[key].append(transaction)

    history_by_month: list[dict[str, tuple[int, list[Any]]]] = []
    for start, end in history_periods:
        monthly_amounts: dict[str, int] = defaultdict(int)
        monthly_transactions: dict[str, list[Any]] = defaultdict(list)
        for transaction in transactions:
            transaction_date = _transaction_date(transaction)
            if (
                transaction_date is None
                or not start <= transaction_date <= end
                or not _is_pattern_expense(transaction)
            ):
                continue
            label = _category_label(transaction)
            key = label.casefold()
            labels.setdefault(key, label)
            monthly_amounts[key] += int(
                _value(transaction, "amount_paise") or 0
            )
            monthly_transactions[key].append(transaction)
        history_by_month.append({
            key: (monthly_amounts[key], monthly_transactions[key])
            for key in monthly_amounts.keys() | monthly_transactions.keys()
        })

    active_history_months = sum(
        any(month.values()) for month in history_by_month
    )
    if active_history_months < 2:
        return []

    candidates: list[dict[str, Any]] = []
    elapsed_days = as_of.day
    for key in current_amounts.keys() | current_transactions.keys():
        label = labels[key]
        monthly_amounts = [
            month.get(key, (0, []))[0]
            for month in history_by_month
        ]
        monthly_transactions = [
            month.get(key, (0, []))[1]
            for month in history_by_month
        ]
        active_category_months = sum(amount > 0 for amount in monthly_amounts)
        current_amount = current_amounts[key]
        current_records = current_transactions[key]

        if active_category_months == 0 and current_amount > 0:
            candidates.append({
                "kind": "new_category",
                "category": label,
                "message": (
                    f"You recorded {_money(current_amount)} in {label}; there "
                    "was no spending in this category during the last three "
                    "completed months."
                ),
                "ratio": None,
                "current_amount_paise": current_amount,
                "usual_amount_paise": 0,
                "transaction_count": len(current_records),
                "usual_transaction_count": 0,
                "merchant": None,
            })
            continue

        if active_category_months >= 2:
            usual_to_date = round(mean(
                amount * min(
                    elapsed_days,
                    (end - start).days + 1,
                ) / ((end - start).days + 1)
                for amount, (start, end) in zip(
                    monthly_amounts,
                    history_periods,
                )
            ))
            pace_ratio = (
                current_amount / usual_to_date
                if usual_to_date > 0
                else 0
            )
            if pace_ratio >= 2 and current_amount > usual_to_date:
                ratio = round(pace_ratio, 1)
                candidates.append({
                    "kind": "category_pace",
                    "category": label,
                    "message": (
                        f"Your {label} expenses are running at {ratio:.1f}× "
                        f"your usual pace for this point in the month "
                        f"({_money(current_amount)} vs typically "
                        f"{_money(usual_to_date)})."
                    ),
                    "ratio": ratio,
                    "current_amount_paise": current_amount,
                    "usual_amount_paise": usual_to_date,
                    "transaction_count": len(current_records),
                    "usual_transaction_count": None,
                    "merchant": None,
                })

            historical_counts = [
                len(category_transactions)
                for category_transactions in monthly_transactions
            ]
            usual_count_to_date = mean(
                count * min(
                    elapsed_days,
                    (end - start).days + 1,
                ) / ((end - start).days + 1)
                for count, (start, end) in zip(
                    historical_counts,
                    history_periods,
                )
            )
            frequency_ratio = (
                len(current_records) / usual_count_to_date
                if usual_count_to_date > 0
                else 0
            )
            if (
                len(current_records) >= 3
                and frequency_ratio >= 2
                and len(current_records) > usual_count_to_date
            ):
                ratio = round(frequency_ratio, 1)
                candidates.append({
                    "kind": "transaction_frequency",
                    "category": label,
                    "message": (
                        f"You've made {len(current_records)} {label} "
                        f"transactions so far, about {ratio:.1f}× your usual "
                        "pace for this point in the month."
                    ),
                    "ratio": ratio,
                    "current_amount_paise": current_amount,
                    "usual_amount_paise": None,
                    "transaction_count": len(current_records),
                    "usual_transaction_count": round(usual_count_to_date, 1),
                    "merchant": None,
                })

        historical_category_transactions = [
            transaction
            for category_transactions in monthly_transactions
            for transaction in category_transactions
        ]
        if (
            active_category_months < 2
            or len(historical_category_transactions) < 3
        ):
            continue
        typical_transaction = median(
            int(_value(transaction, "amount_paise") or 0)
            for transaction in historical_category_transactions
        )
        if typical_transaction <= 0:
            continue
        unusual_transactions = sorted(
            (
                transaction
                for transaction in current_records
                if int(_value(transaction, "amount_paise") or 0)
                >= typical_transaction * 2
            ),
            key=lambda transaction: int(
                _value(transaction, "amount_paise") or 0
            ),
            reverse=True,
        )
        if unusual_transactions:
            transaction = unusual_transactions[0]
            amount = int(_value(transaction, "amount_paise") or 0)
            merchant = _value(transaction, "merchant")
            merchant_suffix = f" at {merchant}" if merchant else ""
            ratio = round(amount / typical_transaction, 1)
            candidates.append({
                "kind": "unusual_purchase",
                "category": label,
                "message": (
                    f"A {_money(amount)} {label} purchase"
                    f"{merchant_suffix} is "
                    f"{ratio:.1f}× your typical {label} transaction "
                    f"({_money(typical_transaction)}) from the last three "
                    "completed months."
                ),
                "ratio": ratio,
                "current_amount_paise": amount,
                "usual_amount_paise": typical_transaction,
                "transaction_count": len(current_records),
                "usual_transaction_count": None,
                "merchant": merchant,
            })

    candidates.sort(
        key=lambda insight: (
            -(insight["ratio"] or 1),
            -(insight["current_amount_paise"] or 0),
            insight["category"].casefold(),
            insight["kind"],
        )
    )
    return candidates[:5]


def _insights(
    current_categories: dict[str, int],
    previous_categories: dict[str, int],
    current_gross_expenses: int,
    current_spending: int,
    previous_spending: int,
    spending_change_percent: float | None,
    merchants: list[dict[str, Any]],
) -> list[dict[str, str]]:
    insights = []
    category_changes = []
    for category in current_categories.keys() | previous_categories.keys():
        current = current_categories.get(category, 0)
        previous = previous_categories.get(category, 0)
        if previous <= 0 or current <= 0:
            continue
        change = round((current - previous) / previous * 100)
        if abs(change) >= 10:
            category_changes.append((abs(change), current, category, change))

    for _, _, category, change in sorted(
        category_changes,
        key=lambda item: (-item[0], -item[1], item[2].casefold()),
    )[:2]:
        direction = "increased" if change > 0 else "decreased"
        insights.append({
            "kind": "category_change",
            "message": (
                f"Your {category} spending {direction} by {abs(change)}% "
                "compared with last month."
            ),
        })

    if current_gross_expenses > 0 and current_categories:
        category, amount = max(
            current_categories.items(),
            key=lambda item: (item[1], item[0].casefold()),
        )
        share = round(amount / current_gross_expenses * 100)
        if share >= 10:
            insights.append({
                "kind": "category_share",
                "message": (
                    f"{category} accounts for {share}% of your recorded expenses "
                    "this month."
                ),
            })

    if (
        spending_change_percent is not None
        and abs(spending_change_percent) >= 10
    ):
        direction = "increased" if spending_change_percent > 0 else "decreased"
        insights.append({
            "kind": "monthly_change",
            "message": (
                f"Overall spending {direction} by "
                f"{abs(round(spending_change_percent))}% compared with last month."
            ),
        })

    if merchants:
        merchant = merchants[0]
        insights.append({
            "kind": "top_merchant",
            "message": (
                f"Your top merchant this month is {merchant['merchant']} "
                f"at {_money(merchant['amount_paise'])}."
            ),
        })

    if not insights:
        if current_spending > 0:
            insights.append({
                "kind": "info",
                "message": "Your recorded spending has no notable month-over-month changes yet.",
            })
        else:
            insights.append({
                "kind": "info",
                "message": "No approved expenses have been recorded this month yet.",
            })
    return insights


def build_transaction_dashboard(
    transactions: Iterable[Any],
    as_of: date,
) -> dict[str, Any]:
    transactions = list(transactions)
    current_start, _ = _month_bounds(as_of)
    previous_end = current_start - timedelta(days=1)
    previous_start, _ = _month_bounds(previous_end)

    total_income = sum(
        int(_value(transaction, "amount_paise") or 0)
        for transaction in transactions
        if _is_income(transaction)
    )
    total_expenses = sum(
        int(_value(transaction, "amount_paise") or 0)
        for transaction in transactions
        if _is_expense(transaction)
    )
    total_refunds = sum(
        int(_value(transaction, "amount_paise") or 0)
        for transaction in transactions
        if _is_refund(transaction)
    )
    current_spending = _monthly_spending(transactions, current_start, as_of)
    previous_spending = _monthly_spending(
        transactions,
        previous_start,
        previous_end,
    )
    spending_change_percent = (
        round((current_spending - previous_spending) / previous_spending * 100, 1)
        if previous_spending > 0
        else None
    )
    current_categories = _category_totals(transactions, current_start, as_of)
    previous_categories = _category_totals(
        transactions,
        previous_start,
        previous_end,
    )
    current_gross_expenses = sum(current_categories.values())

    category_spending = [
        {
            "category": category,
            "amount_paise": amount,
            "share_percent": round(
                amount / current_gross_expenses * 100,
                1,
            ) if current_gross_expenses else 0,
        }
        for category, amount in sorted(
            current_categories.items(),
            key=lambda item: (-item[1], item[0].casefold()),
        )
    ]
    merchants = _merchant_totals(transactions, current_start, as_of)

    daily_totals: dict[date, int] = defaultdict(int)
    for transaction in transactions:
        transaction_date = _transaction_date(transaction)
        if (
            transaction_date is not None
            and current_start <= transaction_date <= as_of
            and _is_expense(transaction)
        ):
            daily_totals[transaction_date] += int(
                _value(transaction, "amount_paise") or 0
            )
    daily_spending = [
        {
            "day": current_start + timedelta(days=day_number - 1),
            "spending_paise": daily_totals[
                current_start + timedelta(days=day_number - 1)
            ],
        }
        for day_number in range(1, as_of.day + 1)
    ]

    recent_transactions = sorted(
        transactions,
        key=lambda transaction: (
            _transaction_date(transaction) or date.min,
            _value(transaction, "id") or 0,
        ),
        reverse=True,
    )[:8]
    return {
        "total_income_paise": total_income,
        "total_expenses_paise": total_expenses,
        "net_savings_paise": total_income - (total_expenses - total_refunds),
        "current_month_spending_paise": current_spending,
        "previous_month_spending_paise": previous_spending,
        "spending_change_percent": spending_change_percent,
        "current_month_label": as_of.strftime("%B %Y"),
        "previous_month_label": previous_end.strftime("%B %Y"),
        "category_spending": category_spending,
        "top_merchants": merchants,
        "daily_spending": daily_spending,
        "insights": _insights(
            current_categories,
            previous_categories,
            current_gross_expenses,
            current_spending,
            previous_spending,
            spending_change_percent,
            merchants,
        ),
        "unusual_spending_insights": _unusual_spending_insights(
            transactions,
            as_of,
        ),
        "recent_transactions": recent_transactions,
    }
