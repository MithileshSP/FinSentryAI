from pydantic import BaseModel, Field, field_validator, model_validator
from datetime import datetime
from typing import Any, Literal, Optional


TransactionType = Literal[
    "REGULAR_EXPENSE",
    "INCOME",
    "SALARY",
    "REFUND",
    "INTERNAL_TRANSFER",
    "RECURRING_SUBSCRIPTION",
    "CASH_WITHDRAWAL",
    "LOAN_REPAYMENT",
]


class TransactionCreate(BaseModel):

    amount_paise: int = Field(gt=0)

    direction: str

    description: str

    merchant: Optional[str] = None

    category: Optional[str] = Field(default=None, max_length=60)

    payment_method: Optional[str] = None

    external_ref: Optional[str] = Field(default=None, max_length=150)

    transaction_date: datetime

    transaction_type: Optional[TransactionType] = None

    @model_validator(mode="before")
    @classmethod
    def normalize_fields(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value

        normalized = value.copy()
        if isinstance(normalized.get("direction"), str):
            normalized["direction"] = normalized["direction"].strip().lower()

        payment_method = normalized.get("payment_method")
        if isinstance(payment_method, str):
            payment_method = payment_method.strip()
            aliases = {
                "upi": "UPI",
                "phonepe": "UPI",
                "google pay": "UPI",
                "gpay": "UPI",
                "paytm": "UPI",
                "cash": "cash",
                "card": "card",
                "bank": "bank",
                "bank transfer": "bank",
                "neft": "bank",
                "imps": "bank",
                "rtgs": "bank",
            }
            normalized["payment_method"] = (
                aliases.get(payment_method.lower(), payment_method) or None
            )

        if isinstance(normalized.get("description"), str):
            normalized["description"] = normalized["description"].strip()
        if isinstance(normalized.get("external_ref"), str):
            normalized["external_ref"] = normalized["external_ref"].strip() or None

        return normalized

    @field_validator("direction")
    @classmethod
    def validate_direction(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"income", "expense"}:
            raise ValueError("Direction must be income or expense.")
        return normalized

    @field_validator("payment_method")
    @classmethod
    def validate_payment_method(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in {"UPI", "cash", "card", "bank"}:
            raise ValueError("Payment method must be UPI, cash, card, or bank.")
        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        if not value:
            raise ValueError("Description must not be empty.")
        return value

    @field_validator("external_ref")
    @classmethod
    def validate_external_ref(cls, value: Optional[str]) -> Optional[str]:
        return value or None


class TransactionResponse(TransactionCreate):

    id: int

    is_duplicate: bool = False

    is_recurring: bool = False

    classification_confidence: Optional[float] = Field(default=None, ge=0, le=1)

    classification_source: Optional[str] = None

    classification_reason: Optional[str] = None

    class Config:
        from_attributes = True


class TransactionTypePredictionRequest(BaseModel):

    transaction: dict[str, Any]


class TransactionTypePredictionRecord(BaseModel):

    row_number: int = Field(ge=1)

    transaction: dict[str, Any]


class TransactionTypePredictionBatchRequest(BaseModel):

    records: list[TransactionTypePredictionRecord] = Field(min_length=1, max_length=1000)


class TransactionTypePrediction(BaseModel):

    transaction_type: TransactionType

    confidence: float = Field(ge=0, le=1)

    reason: str

    source: Literal["rules"] = "rules"


class TransactionTypePredictionResult(TransactionTypePrediction):

    row_number: int


class TransactionTypePredictionBatchResponse(BaseModel):

    results: list[TransactionTypePredictionResult]


class TransactionFinancialSummary(BaseModel):

    income_paise: int

    gross_expense_paise: int

    refunds_paise: int

    net_spending_paise: int

    internal_transfer_paise: int

    internal_transfer_count: int

    transaction_count: int


class TransactionDuplicateCheckRecord(BaseModel):

    row_number: int = Field(ge=1)

    transaction: dict[str, Any] | None = None


class TransactionDuplicateCheckCreate(BaseModel):

    source: Literal["csv", "manual", "message"]

    records: list[TransactionDuplicateCheckRecord] = Field(min_length=1, max_length=1000)


class TransactionDuplicateCandidate(BaseModel):

    id: int | None = None

    row_number: int | None = None

    source: str

    amount_paise: int

    direction: str

    description: str

    merchant: Optional[str] = None

    external_ref: Optional[str] = None

    transaction_date: datetime

    match_score: float = Field(ge=0, le=1)

    reasons: list[str]


class TransactionDuplicateCheckResult(BaseModel):

    row_number: int

    matches: list[TransactionDuplicateCandidate]


class TransactionDuplicateCheckResponse(BaseModel):

    results: list[TransactionDuplicateCheckResult]


class TransactionImportRecord(BaseModel):

    row_number: int = Field(ge=1)

    transaction: dict[str, Any] | None = None

    errors: list[str] = Field(default_factory=list)

    remember_category: bool = False

    original_source: Optional[str] = None

    confidence: Optional[float] = Field(default=None, ge=0, le=1)

    corrected: bool = False

    duplicate_resolution: Literal["keep", "skip"] | None = None

    classification_source: Optional[Literal["rules", "user"]] = None


class TransactionImportCreate(BaseModel):

    source: Literal["csv", "manual", "message"]

    filename: Optional[str] = Field(default=None, max_length=255)

    records: list[TransactionImportRecord] = Field(min_length=1)


class TransactionImportResponse(BaseModel):

    id: int

    source: str

    filename: Optional[str]

    total_count: int

    successful_count: int

    rejected_count: int

    created_at: datetime

    class Config:
        from_attributes = True