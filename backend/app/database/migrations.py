from sqlalchemy import Engine, inspect, text

from app.database.models import Transaction, TransactionReview
from app.services.transaction_classification import classify_transaction


def migrate_transaction_classification(engine: Engine) -> None:
    inspector = inspect(engine)
    if "transactions" not in inspector.get_table_names():
        return

    existing_columns = {
        column["name"] for column in inspector.get_columns("transactions")
    }
    added_transaction_type = "transaction_type" not in existing_columns
    columns_to_add = {
        "transaction_type": (
            "VARCHAR(32) NOT NULL DEFAULT 'REGULAR_EXPENSE'"
        ),
        "classification_confidence": "FLOAT",
        "classification_source": "VARCHAR(20)",
        "classification_reason": "TEXT",
    }

    with engine.begin() as connection:
        for column_name, definition in columns_to_add.items():
            if column_name not in existing_columns:
                connection.execute(text(
                    f"ALTER TABLE transactions ADD COLUMN "
                    f"{column_name} {definition}"
                ))

        if added_transaction_type:
            connection.execute(text(
                "UPDATE transactions SET transaction_type = "
                "CASE WHEN UPPER(direction) = 'INCOME' "
                "THEN 'INCOME' ELSE 'REGULAR_EXPENSE' END"
            ))
        else:
            connection.execute(text(
                "UPDATE transactions SET transaction_type = "
                "CASE WHEN UPPER(direction) = 'INCOME' "
                "THEN 'INCOME' ELSE 'REGULAR_EXPENSE' END "
                "WHERE transaction_type IS NULL"
            ))


def backfill_transaction_classifications(session_factory) -> None:
    db = session_factory()
    try:
        has_unclassified = db.query(Transaction.id).filter(
            Transaction.classification_source.is_(None),
        ).first()
        if has_unclassified is None:
            return

        history_by_account = {}
        records = db.query(Transaction, TransactionReview.status).outerjoin(
            TransactionReview,
            TransactionReview.transaction_id == Transaction.id,
        ).order_by(
            Transaction.account_id,
            Transaction.transaction_date,
            Transaction.id,
        ).all()
        for transaction, review_status in records:
            history = history_by_account.setdefault(transaction.account_id, [])
            if transaction.classification_source is None:
                classification = classify_transaction(transaction, history)
                transaction.transaction_type = classification["transaction_type"]
                transaction.classification_confidence = classification["confidence"]
                transaction.classification_source = classification["source"]
                transaction.classification_reason = classification["reason"]
                transaction.is_recurring = (
                    classification["transaction_type"] == "RECURRING_SUBSCRIPTION"
                )
            if review_status in {None, "approved"}:
                history.append(transaction)
        db.commit()
    finally:
        db.close()
