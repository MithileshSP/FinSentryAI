from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class RecurringPayment(BaseModel):
    merchant: str
    category: str | None
    recurrence: Literal["weekly", "monthly", "annual"]
    is_subscription: bool
    transaction_count: int = Field(ge=1)
    confidence: float = Field(ge=0, le=1)
    last_paid_on: date
    next_payment_date: date
    latest_amount_paise: int = Field(ge=0)
    previous_amount_paise: int | None
    amount_change_paise: int | None
    amount_change_percent: float | None
    amount_increased: bool
    amount_changed: bool
    possibly_forgotten: bool
    detection_basis: Literal[
        "classified",
        "repeated_history",
        "classified_and_repeated",
    ]


class RecurringPaymentSummary(BaseModel):
    recurring_payments: list[RecurringPayment]
    recurring_count: int
    amount_increase_count: int
    possibly_forgotten_count: int
