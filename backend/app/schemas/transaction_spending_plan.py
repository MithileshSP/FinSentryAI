from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class SpendingPlanUpdate(BaseModel):
    monthly_available_income_paise: int | None = Field(default=None, ge=0)
    planned_savings_paise: int = Field(ge=0)


class UpcomingCommitment(BaseModel):
    merchant: str
    amount_paise: int
    due_date: date
    recurrence: Literal["weekly", "monthly", "annual"]
    basis: Literal["classified_recurring", "repeated_history"]


class TransactionSpendingPlanResponse(BaseModel):
    month_label: str
    remaining_days_in_month: int
    monthly_available_income_paise: int | None
    configured_monthly_income_paise: int | None
    historical_monthly_income_paise: int | None
    income_source: Literal["configured", "historical_average", "not_configured"]
    income_months_used: int
    recorded_expenses_paise: int
    upcoming_commitments_paise: int
    upcoming_commitments: list[UpcomingCommitment]
    planned_savings_paise: int
    discretionary_budget_paise: int | None
    safe_to_spend_paise: int | None
    remaining_daily_allowance_paise: int | None
    budget_consumption_percent: float | None
    projected_month_end_spending_paise: int | None
    unsustainable_pace: bool | None
    warning: str | None
