from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.transaction import TransactionResponse


class DashboardCategorySpending(BaseModel):
    category: str
    amount_paise: int
    share_percent: float = Field(ge=0, le=100)


class DashboardMerchantSpending(BaseModel):
    merchant: str
    amount_paise: int
    transaction_count: int


class DashboardDailySpending(BaseModel):
    day: date
    spending_paise: int


class DashboardInsight(BaseModel):
    kind: Literal[
        "category_change",
        "category_share",
        "monthly_change",
        "top_merchant",
        "info",
    ]
    message: str


class DashboardUnusualInsight(BaseModel):
    kind: Literal[
        "category_pace",
        "unusual_purchase",
        "transaction_frequency",
        "new_category",
    ]
    category: str
    message: str
    ratio: float | None = Field(default=None, gt=0)
    current_amount_paise: int | None = None
    usual_amount_paise: int | None = None
    transaction_count: int | None = None
    usual_transaction_count: float | None = None
    merchant: str | None = None


class TransactionDashboardResponse(BaseModel):
    total_income_paise: int
    total_expenses_paise: int
    net_savings_paise: int
    current_month_spending_paise: int
    previous_month_spending_paise: int
    spending_change_percent: float | None
    current_month_label: str
    previous_month_label: str
    category_spending: list[DashboardCategorySpending]
    top_merchants: list[DashboardMerchantSpending]
    daily_spending: list[DashboardDailySpending]
    insights: list[DashboardInsight]
    unusual_spending_insights: list[DashboardUnusualInsight]
    recent_transactions: list[TransactionResponse]
