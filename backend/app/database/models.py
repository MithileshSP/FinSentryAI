from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from datetime import datetime

from app.database.connection import Base


class User(Base):

    __tablename__ = "users"

    id = Column(Integer, primary_key=True)

    name = Column(String(100), nullable=False)

    email = Column(String(150), nullable=False, unique=True)

    currency = Column(String(3), nullable=False, default="INR")

    created_at = Column(DateTime, default=datetime.utcnow)


class Account(Base):

    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    account_name = Column(String(100), nullable=False)

    account_type = Column(String(30), nullable=False)

    institution = Column(String(100), nullable=True)

    currency = Column(String(3), nullable=False, default="INR")

    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint(
            "account_type IN ('bank', 'UPI', 'cash', 'card')",
            name="check_account_type",
        ),
    )


class Transaction(Base):

    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)

    import_batch_id = Column(Integer, nullable=True)

    external_ref = Column(String(150), nullable=True)

    amount_paise = Column(Integer, nullable=False)

    direction = Column(String(10), nullable=False)

    description = Column(String, nullable=False)

    merchant = Column(String(150), nullable=True)

    category = Column(String(60), nullable=False, default="Other")

    payment_method = Column(String(30), nullable=True)

    transaction_date = Column(DateTime, nullable=False)

    transaction_type = Column(
        String(32),
        nullable=False,
        default="REGULAR_EXPENSE",
        server_default="REGULAR_EXPENSE",
    )

    classification_confidence = Column(Float, nullable=True)

    classification_source = Column(String(20), nullable=True)

    classification_reason = Column(Text, nullable=True)

    source = Column(String(20), nullable=False, default="MANUAL")

    is_recurring = Column(Boolean, nullable=False, default=False)

    is_duplicate = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)


class TransactionImport(Base):

    __tablename__ = "transaction_imports"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    source = Column(String(20), nullable=False)

    filename = Column(String(255), nullable=True)

    total_count = Column(Integer, nullable=False)

    successful_count = Column(Integer, nullable=False)

    rejected_count = Column(Integer, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class UserCategory(Base):

    __tablename__ = "user_categories"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    name = Column(String(60), nullable=False)

    normalized_name = Column(String(60), nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "normalized_name", name="uq_user_category_name"),
    )


class CategoryRule(Base):

    __tablename__ = "category_rules"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    rule_type = Column(String(20), nullable=False)

    match_value = Column(String(150), nullable=False)

    normalized_value = Column(String(150), nullable=False)

    category = Column(String(60), nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "rule_type",
            "normalized_value",
            name="uq_user_category_rule",
        ),
    )


class TransactionReview(Base):

    __tablename__ = "transaction_reviews"

    id = Column(Integer, primary_key=True, index=True)

    transaction_id = Column(
        Integer,
        ForeignKey("transactions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    status = Column(String(12), nullable=False, default="pending")

    source_type = Column(String(20), nullable=False)

    original_source = Column(Text, nullable=True)

    confidence = Column(Float, nullable=True)

    corrected = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    reviewed_at = Column(DateTime, nullable=True)

    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="check_transaction_review_status",
        ),
    )


class UserSpendingPlan(Base):

    __tablename__ = "user_spending_plans"

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    monthly_available_income_paise = Column(Integer, nullable=True)

    planned_savings_paise = Column(Integer, nullable=False, default=0)

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)