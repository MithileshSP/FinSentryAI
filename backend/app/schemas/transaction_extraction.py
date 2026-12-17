from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class TransactionMessageExtractionRequest(BaseModel):

    message: str = Field(min_length=1, max_length=5000)

    @field_validator("message")
    @classmethod
    def normalize_message(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Paste a non-empty bank notification.")
        return normalized


class ExtractedTransaction(BaseModel):

    amount_paise: Optional[int] = None

    direction: Optional[Literal["income", "expense"]] = None

    description: str

    merchant: Optional[str] = None

    category: Optional[str] = None

    payment_method: Optional[str] = None

    transaction_date: Optional[datetime] = None

    external_ref: Optional[str] = None

    external_ref: Optional[str] = None


class TransactionMessageExtractionResponse(BaseModel):

    transaction: ExtractedTransaction

    field_confidence: dict[str, float]

    overall_confidence: float = Field(ge=0, le=1)

    category_source: Optional[
        Literal["user_rule", "merchant", "keyword", "fallback"]
    ] = None

    category_matched_rule: Optional[str] = None


class TransactionMessageExtractionBatchRequest(BaseModel):

    messages: list[str] = Field(min_length=1, max_length=1000)

    @field_validator("messages")
    @classmethod
    def normalize_messages(cls, values: list[str]) -> list[str]:
        normalized = [value.strip() for value in values]
        if any(not value for value in normalized):
            raise ValueError("Each message must contain text.")
        if any(len(value) > 5000 for value in normalized):
            raise ValueError("Each message must be 5000 characters or fewer.")
        return normalized


class TransactionMessageExtractionBatchResponse(BaseModel):

    results: list[TransactionMessageExtractionResponse]
