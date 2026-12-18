
from sklearn.linear_model import SGDClassifier


def create_fraud_classifier():

    model = SGDClassifier(
        loss="log_loss",
        penalty="l2",
        alpha=0.0001,
        class_weight="balanced",
        max_iter=50,
        tol=0.0001,
        random_state=42,
        n_jobs=-1,
        early_stopping=False
    )

    return model
