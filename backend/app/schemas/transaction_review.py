from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.transaction import TransactionResponse, TransactionType


ReviewStatus = Literal["pending", "approved", "rejected"]


class TransactionReviewResponse(BaseModel):
    id: int
    transaction: TransactionResponse
    status: ReviewStatus
    source_type: str
    original_source: Optional[str] = None
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    corrected: bool
    created_at: datetime
    reviewed_at: Optional[datetime] = None


class TransactionReviewUpdate(BaseModel):
    status: Literal["approved", "rejected"]
    merchant: Optional[str] = Field(default=None, max_length=150)
    amount_paise: Optional[int] = Field(default=None, gt=0)
    category: Optional[str] = Field(default=None, max_length=60)
    transaction_date: Optional[datetime] = None
    transaction_type: Optional[TransactionType] = None


class BulkReviewApproveRequest(BaseModel):
    review_ids: list[int] = Field(min_length=1, max_length=200)


class BulkReviewApproveResponse(BaseModel):
    approved_count: int


class TransactionReviewSummary(BaseModel):
    pending_count: int
    approved_count: int
    rejected_count: int
    corrected_count: int
    low_confidence_count: int
