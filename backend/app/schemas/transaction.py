from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class TransactionCreate(BaseModel):

    amount_paise: int = Field(gt=0)

    direction: str

    description: str

    merchant: Optional[str] = None

    category: Optional[str] = None

    payment_method: Optional[str] = None

    transaction_date: datetime


class TransactionResponse(TransactionCreate):

    id: int

    class Config:
        from_attributes = True