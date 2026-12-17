import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CategoryPredictionRequest(BaseModel):
    merchant: Optional[str] = Field(default=None, max_length=150)
    description: str = Field(default="", max_length=5000)

    @model_validator(mode="after")
    def require_transaction_text(self):
        if not (self.merchant or self.description).strip():
            raise ValueError("Provide a merchant or transaction description.")
        return self


class CategoryPredictionBatchRequest(BaseModel):
    transactions: list[CategoryPredictionRequest] = Field(min_length=1, max_length=1000)


class CategoryPredictionResponse(BaseModel):
    category: str
    confidence: float = Field(ge=0, le=1)
    source: Literal["user_rule", "merchant", "keyword", "fallback"]
    matched_rule: Optional[str] = None


class CategoryPredictionBatchResponse(BaseModel):
    results: list[CategoryPredictionResponse]


class CategoryRuleCreate(BaseModel):
    rule_type: Literal["merchant", "keyword"]
    match_value: str = Field(min_length=1, max_length=150)
    category: str = Field(min_length=1, max_length=60)

    @field_validator("match_value", "category")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This value cannot be empty.")
        return normalized

    @field_validator("match_value")
    @classmethod
    def require_match_characters(cls, value: str) -> str:
        if not re.sub(r"[^a-z0-9]+", "", value.casefold()):
            raise ValueError("The rule must contain letters or numbers.")
        return value


class CategoryRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_type: Literal["merchant", "keyword"]
    match_value: str
    category: str
