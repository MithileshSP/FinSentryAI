
import numpy as np

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder, FunctionTransformer

from finsentry_ml.features.engineering import (
    NUMERICAL_FEATURES,
    CATEGORICAL_FEATURES
)


def create_preprocessor():

    numerical_transformer = [
        ("log", FunctionTransformer(np.log1p, validate=False)),
        ("scale", StandardScaler())
    ]

    from sklearn.pipeline import Pipeline

    numerical_pipeline = Pipeline(numerical_transformer)

    categorical_transformer = OneHotEncoder(
        handle_unknown="ignore",
        dtype="float32"
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("numerical", numerical_pipeline, NUMERICAL_FEATURES),
            ("categorical", categorical_transformer, CATEGORICAL_FEATURES)
        ],
        sparse_threshold=1.0
    )

    return preprocessor
