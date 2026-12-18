
import pytest

from finsentry_ml.models.predictor import (
    predict_transaction,
    validate_transaction,
)

VALID_TRANSACTION = {
    "type": "TRANSFER",
    "amount": 500000.0,
    "oldbalanceOrg": 500000.0,
    "oldbalanceDest": 0.0,
}


def test_valid_transaction():
    result = predict_transaction(VALID_TRANSACTION)

    assert result.risk_level in ["LOW", "HIGH"]
    assert result.classification in ["LEGITIMATE", "FRAUD"]
    assert 0 <= result.risk_score <= 100
    assert result.is_confirmed_fraud is False


def test_missing_fields():
    transaction = {
        "type": "TRANSFER",
        "amount": 500000
    }

    with pytest.raises(ValueError, match="Missing required fields"):
        validate_transaction(transaction)


def test_invalid_transaction_type():
    transaction = {
        **VALID_TRANSACTION,
        "type": "UNKNOWN"
    }

    with pytest.raises(ValueError, match="Invalid transaction type"):
        validate_transaction(transaction)


def test_negative_amount():
    transaction = {
        **VALID_TRANSACTION,
        "amount": -500
    }

    with pytest.raises(ValueError, match="finite non-negative"):
        validate_transaction(transaction)


def test_non_numeric_amount():
    transaction = {
        **VALID_TRANSACTION,
        "amount": "invalid"
    }

    with pytest.raises(ValueError, match="must be numeric"):
        validate_transaction(transaction)


def test_negative_balance():
    transaction = {
        **VALID_TRANSACTION,
        "oldbalanceOrg": -100
    }

    with pytest.raises(ValueError, match="finite non-negative"):
        validate_transaction(transaction)
