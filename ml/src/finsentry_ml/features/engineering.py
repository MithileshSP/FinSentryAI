
import numpy as np
import pandas as pd


NUMERICAL_FEATURES = [
    "amount",
    "oldbalanceOrg",
    "oldbalanceDest",
    "amount_to_origin_balance",
    "amount_to_destination_balance",
]

CATEGORICAL_FEATURES = [
    "type",
]

MODEL_FEATURES = NUMERICAL_FEATURES + CATEGORICAL_FEATURES


def create_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Create transaction-time features for fraud detection.

    Uses only information available before or at
    transaction initiation.
    """

    required_columns = [
        "type",
        "amount",
        "oldbalanceOrg",
        "oldbalanceDest",
    ]

    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    features = df[required_columns].copy()

    features["amount_to_origin_balance"] = (
        features["amount"]
        / (features["oldbalanceOrg"] + 1)
    )

    features["amount_to_destination_balance"] = (
        features["amount"]
        / (features["oldbalanceDest"] + 1)
    )

    features.replace(
        [np.inf, -np.inf],
        np.nan,
        inplace=True
    )

    features.fillna(0, inplace=True)

    return features[MODEL_FEATURES]
