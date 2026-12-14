from sqlalchemy import Column, Integer, String, DateTime
from datetime import datetime

from app.database.connection import Base


class Transaction(Base):

    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)

    amount_paise = Column(Integer, nullable=False)

    direction = Column(String(10), nullable=False)

    description = Column(String, nullable=False)

    merchant = Column(String(150), nullable=True)

    category = Column(String(60), nullable=True)

    payment_method = Column(String(30), nullable=True)

    transaction_date = Column(DateTime, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)