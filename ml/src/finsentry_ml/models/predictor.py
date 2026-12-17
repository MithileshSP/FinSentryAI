
from pathlib import Path
from functools import lru_cache

import joblib
import pandas as pd

from finsentry_ml.contracts import RiskResult
from finsentry_ml.features.engineering import create_features

MODEL_PATH = (
    Path(__file__).resolve().parents[3]
    / "models"
    / "finsentry_sgd_log_v1.joblib"
)

REQUIRED_FIELDS = {
    "type",
    "amount",
    "oldbalanceOrg",
    "oldbalanceDest",
}

VALID_TRANSACTION_TYPES = {
    "CASH_IN",
    "CASH_OUT",
    "DEBIT",
    "PAYMENT",
    "TRANSFER",
}


@lru_cache(maxsize=1)
def load_model_artifact():
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Trained model not found: {MODEL_PATH}"
        )

    return joblib.load(MODEL_PATH)


def validate_transaction(transaction: dict):
    if not isinstance(transaction, dict):
        raise ValueError("Transaction must be a dictionary")

    missing = REQUIRED_FIELDS - transaction.keys()

    if missing:
        raise ValueError(
            f"Missing required fields: {sorted(missing)}"
        )

    transaction_type = transaction["type"]

    if not isinstance(transaction_type, str):
        raise ValueError("Transaction type must be a string")

    if transaction_type not in VALID_TRANSACTION_TYPES:
        raise ValueError("Invalid transaction type")

    for field in [
        "amount",
        "oldbalanceOrg",
        "oldbalanceDest",
    ]:
        value = transaction[field]

        if isinstance(value, bool):
            raise ValueError(f"{field} must be numeric")

        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{field} must be numeric")

        if not pd.notna(numeric_value) or numeric_value < 0:
            raise ValueError(
                f"{field} must be a finite non-negative number"
            )


def predict_transaction(transaction: dict) -> RiskResult:
    validate_transaction(transaction)

    artifact = load_model_artifact()

    transaction_df = pd.DataFrame([transaction])
    features = create_features(transaction_df)

    transformed_features = artifact["preprocessor"].transform(
        features
    )

    fraud_score = artifact["model"].predict_proba(
        transformed_features
    )[0][1]

    threshold = artifact["threshold"]
    is_fraud = fraud_score >= threshold

    risk_score = round(fraud_score * 100)

    risk_level = "HIGH" if is_fraud else "LOW"

    return RiskResult(
        risk_level=risk_level,
        risk_score=risk_score,
        classification="FRAUD" if is_fraud else "LEGITIMATE",
        reasons=[],
        is_confirmed_fraud=False
    )
