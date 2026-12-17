from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import (
    Account,
    CategoryRule,
    Transaction,
    TransactionImport,
    TransactionReview,
    UserSpendingPlan,
)
from app.schemas.category import (
    CategoryPredictionBatchRequest,
    CategoryPredictionBatchResponse,
    CategoryPredictionRequest,
    CategoryPredictionResponse,
    CategoryRuleCreate,
    CategoryRuleResponse,
)
from app.schemas.transaction import (
    TransactionDuplicateCheckCreate,
    TransactionDuplicateCheckResponse,
    TransactionFinancialSummary,
    TransactionImportCreate,
    TransactionImportResponse,
    TransactionCreate,
    TransactionTypePrediction,
    TransactionTypePredictionBatchRequest,
    TransactionTypePredictionBatchResponse,
    TransactionTypePredictionRequest,
    TransactionResponse
)
from app.schemas.transaction_dashboard import TransactionDashboardResponse
from app.services.category_service import (
    DEFAULT_CATEGORIES,
    CategoryPrediction,
    ensure_user_category,
    list_categories,
    predict_category,
    save_category_rule,
)
from app.schemas.transaction_extraction import (
    TransactionMessageExtractionBatchRequest,
    TransactionMessageExtractionBatchResponse,
    TransactionMessageExtractionRequest,
    TransactionMessageExtractionResponse,
)
from app.schemas.transaction_review import (
    BulkReviewApproveRequest,
    BulkReviewApproveResponse,
    TransactionReviewResponse,
    TransactionReviewSummary,
    TransactionReviewUpdate,
)
from app.schemas.transaction_recurring import RecurringPaymentSummary
from app.schemas.transaction_spending_plan import (
    SpendingPlanUpdate,
    TransactionSpendingPlanResponse,
)
from app.services.transaction_extraction import (
    extract_transaction_message as extract_message_fields,
)
from app.services.transaction_duplicate_service import find_duplicate_matches
from app.services.transaction_classification import classify_transaction
from app.services.transaction_dashboard import build_transaction_dashboard
from app.services.transaction_recurring import analyze_recurring_payments
from app.services.transaction_spending_plan import build_transaction_spending_plan

router = APIRouter()


def get_intake_user_id(db: Session) -> int | None:
    user_ids = db.query(Account.user_id).distinct().limit(2).all()
    if not user_ids:
        return None
    if len(user_ids) > 1:
        raise HTTPException(
            status_code=409,
            detail="Transaction categorisation requires a single active user.",
        )
    return user_ids[0][0]


def apply_category_prediction(
    extraction: TransactionMessageExtractionResponse,
    prediction: CategoryPrediction,
) -> TransactionMessageExtractionResponse:
    field_confidence = dict(extraction.field_confidence)
    previous_confidence = field_confidence.get("category", 0)
    field_confidence["category"] = prediction.confidence
    overall_confidence = round(
        extraction.overall_confidence
        + (prediction.confidence - previous_confidence) * 0.05,
        2,
    )
    transaction = extraction.transaction.model_copy(
        update={"category": prediction.category},
    )
    return extraction.model_copy(update={
        "transaction": transaction,
        "field_confidence": field_confidence,
        "overall_confidence": overall_confidence,
        "category_source": prediction.source,
        "category_matched_rule": prediction.matched_rule,
    })


def get_intake_account(db: Session) -> tuple[int, int]:
    accounts = (
        db.query(Account.id, Account.user_id)
        .order_by(Account.id)
        .limit(2)
        .all()
    )
    if not accounts:
        raise HTTPException(
            status_code=409,
            detail="Create a user and account before adding transactions.",
        )
    if len(accounts) > 1:
        raise HTTPException(
            status_code=409,
            detail="Transaction intake requires an account selection when multiple accounts exist.",
        )

    account_id, user_id = accounts[0]
    return user_id, account_id


def _duplicate_candidate(transaction: Transaction) -> dict:
    return {
        "id": transaction.id,
        "source": transaction.source,
        "transaction": {
            "amount_paise": transaction.amount_paise,
            "direction": transaction.direction,
            "description": transaction.description,
            "merchant": transaction.merchant,
            "external_ref": transaction.external_ref,
            "transaction_date": transaction.transaction_date,
        },
    }


def _existing_duplicate_candidates(
    db: Session,
    *,
    user_id: int,
    account_id: int,
) -> list[dict]:
    existing = db.query(Transaction).outerjoin(
        TransactionReview,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        Transaction.user_id == user_id,
        Transaction.account_id == account_id,
        or_(
            TransactionReview.id.is_(None),
            TransactionReview.status != "rejected",
        ),
    ).all()
    return [_duplicate_candidate(transaction) for transaction in existing]


def _approved_classification_history(
    db: Session,
    *,
    user_id: int,
    account_id: int,
) -> list[Transaction]:
    return db.query(Transaction).outerjoin(
        TransactionReview,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        Transaction.user_id == user_id,
        Transaction.account_id == account_id,
        or_(
            TransactionReview.id.is_(None),
            TransactionReview.status == "approved",
        ),
    ).all()


@router.post(
    "/duplicates/check",
    response_model=TransactionDuplicateCheckResponse,
)
def check_transaction_duplicates(
    payload: TransactionDuplicateCheckCreate,
    db: Session = Depends(get_db),
):
    user_id, account_id = get_intake_account(db)
    candidates = _existing_duplicate_candidates(
        db,
        user_id=user_id,
        account_id=account_id,
    )
    results = []
    for record in payload.records:
        try:
            transaction = TransactionCreate.model_validate(record.transaction)
        except ValidationError:
            results.append({"row_number": record.row_number, "matches": []})
            continue

        matches = find_duplicate_matches(transaction, candidates)
        results.append({"row_number": record.row_number, "matches": matches})
        candidates.append({
            "id": None,
            "row_number": record.row_number,
            "source": payload.source.upper(),
            "transaction": transaction.model_dump(),
        })

    return {"results": results}


@router.post(
    "/classification/predict",
    response_model=TransactionTypePrediction,
)
def predict_transaction_type(
    payload: TransactionTypePredictionRequest,
    db: Session = Depends(get_db),
):
    user_id, account_id = get_intake_account(db)
    history = _approved_classification_history(
        db,
        user_id=user_id,
        account_id=account_id,
    )
    return classify_transaction(payload.transaction, history)


@router.post(
    "/classification/predict/batch",
    response_model=TransactionTypePredictionBatchResponse,
)
def predict_transaction_types(
    payload: TransactionTypePredictionBatchRequest,
    db: Session = Depends(get_db),
):
    user_id, account_id = get_intake_account(db)
    history = _approved_classification_history(
        db,
        user_id=user_id,
        account_id=account_id,
    )
    results = []
    for record in payload.records:
        prediction = classify_transaction(record.transaction, history)
        results.append({"row_number": record.row_number, **prediction})
        history.append(record.transaction)
    return {"results": results}


@router.post("/", response_model=TransactionResponse)
def create_transaction(
    transaction: TransactionCreate,
    db: Session = Depends(get_db)
):
    user_id, account_id = get_intake_account(db)
    if transaction.external_ref and db.query(Transaction.id).filter(
        Transaction.user_id == user_id,
        Transaction.external_ref == transaction.external_ref,
    ).first():
        raise HTTPException(
            status_code=409,
            detail="This reference number has already been saved.",
        )

    transaction_data = transaction.model_dump()
    if transaction.transaction_type is None:
        classification = classify_transaction(
            transaction_data,
            _approved_classification_history(
                db,
                user_id=user_id,
                account_id=account_id,
            ),
        )
    else:
        classification = {
            "transaction_type": transaction.transaction_type,
            "confidence": 1.0,
            "reason": "Selected by the user.",
            "source": "user",
        }
    transaction_data.update(
        user_id=user_id,
        account_id=account_id,
        direction=transaction.direction.upper(),
        category=transaction.category or "Other",
        transaction_type=classification["transaction_type"],
        classification_confidence=classification["confidence"],
        classification_source=classification["source"],
        classification_reason=classification["reason"],
        is_recurring=classification["transaction_type"] == "RECURRING_SUBSCRIPTION",
        source="MANUAL",
    )
    ensure_user_category(db, user_id, transaction.category)
    if transaction.merchant and transaction.category:
        save_category_rule(
            db,
            user_id=user_id,
            rule_type="merchant",
            match_value=transaction.merchant,
            category=transaction.category,
        )
    new_transaction = Transaction(**transaction_data)

    db.add(new_transaction)
    db.flush()
    db.add(TransactionReview(
        transaction_id=new_transaction.id,
        status="approved",
        source_type="manual",
        original_source=transaction.description,
        confidence=1.0,
        corrected=False,
        reviewed_at=datetime.utcnow(),
    ))
    db.commit()
    db.refresh(new_transaction)
    return new_transaction


@router.get("/", response_model=list[TransactionResponse])
def get_transactions(db: Session = Depends(get_db)):
    return db.query(Transaction).outerjoin(
        TransactionReview,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        or_(
            TransactionReview.id.is_(None),
            TransactionReview.status == "approved",
        )
    ).order_by(
        Transaction.transaction_date.desc()
    ).all()


@router.get("/summary", response_model=TransactionFinancialSummary)
def get_transaction_financial_summary(db: Session = Depends(get_db)):
    user_id, account_id = get_intake_account(db)
    transactions = db.query(Transaction).outerjoin(
        TransactionReview,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        Transaction.user_id == user_id,
        Transaction.account_id == account_id,
        or_(
            TransactionReview.id.is_(None),
            TransactionReview.status == "approved",
        ),
    ).all()

    income_paise = sum(
        transaction.amount_paise
        for transaction in transactions
        if transaction.direction.upper() == "INCOME"
        and transaction.transaction_type not in {"REFUND", "INTERNAL_TRANSFER"}
    )
    gross_expense_paise = sum(
        transaction.amount_paise
        for transaction in transactions
        if transaction.direction.upper() == "EXPENSE"
        and transaction.transaction_type not in {"REFUND", "INTERNAL_TRANSFER"}
    )
    refunds_paise = sum(
        transaction.amount_paise
        for transaction in transactions
        if transaction.transaction_type == "REFUND"
    )
    internal_transfers = [
        transaction for transaction in transactions
        if transaction.transaction_type == "INTERNAL_TRANSFER"
    ]

    return {
        "income_paise": income_paise,
        "gross_expense_paise": gross_expense_paise,
        "refunds_paise": refunds_paise,
        "net_spending_paise": gross_expense_paise - refunds_paise,
        "internal_transfer_paise": sum(
            transaction.amount_paise for transaction in internal_transfers
        ),
        "internal_transfer_count": len(internal_transfers),
        "transaction_count": len(transactions),
    }


@router.get("/dashboard", response_model=TransactionDashboardResponse)
def get_transaction_dashboard(db: Session = Depends(get_db)):
    user_id, account_id = get_intake_account(db)
    transactions = db.query(Transaction).outerjoin(
        TransactionReview,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        Transaction.user_id == user_id,
        Transaction.account_id == account_id,
        or_(
            TransactionReview.id.is_(None),
            TransactionReview.status == "approved",
        ),
    ).order_by(
        Transaction.transaction_date.desc(),
        Transaction.id.desc(),
    ).all()
    return build_transaction_dashboard(
        transactions,
        datetime.now(ZoneInfo("Asia/Kolkata")).date(),
    )


@router.get(
    "/recurring",
    response_model=RecurringPaymentSummary,
)
def get_recurring_payments(db: Session = Depends(get_db)):
    user_id, account_id = get_intake_account(db)
    transactions = db.query(Transaction).outerjoin(
        TransactionReview,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        Transaction.user_id == user_id,
        Transaction.account_id == account_id,
        or_(
            TransactionReview.id.is_(None),
            TransactionReview.status == "approved",
        ),
    ).order_by(
        Transaction.transaction_date.asc(),
        Transaction.id.asc(),
    ).all()
    recurring_payments = analyze_recurring_payments(
        transactions,
        as_of=datetime.now(ZoneInfo("Asia/Kolkata")).date(),
    )
    return {
        "recurring_payments": recurring_payments,
        "recurring_count": len(recurring_payments),
        "amount_increase_count": sum(
            payment["amount_increased"] for payment in recurring_payments
        ),
        "possibly_forgotten_count": sum(
            payment["possibly_forgotten"] and payment["is_subscription"]
            for payment in recurring_payments
        ),
    }


def _spending_plan_transactions(
    db: Session,
    user_id: int,
    account_id: int,
) -> list[Transaction]:
    return db.query(Transaction).outerjoin(
        TransactionReview,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        Transaction.user_id == user_id,
        Transaction.account_id == account_id,
        or_(
            TransactionReview.id.is_(None),
            TransactionReview.status == "approved",
        ),
    ).all()


def _spending_plan_response(
    db: Session,
    user_id: int,
    account_id: int,
) -> dict:
    plan = db.query(UserSpendingPlan).filter(
        UserSpendingPlan.user_id == user_id,
    ).first()
    transactions = _spending_plan_transactions(db, user_id, account_id)
    return build_transaction_spending_plan(
        transactions,
        today=datetime.now(ZoneInfo("Asia/Kolkata")).date(),
        configured_monthly_income_paise=(
            plan.monthly_available_income_paise if plan else None
        ),
        planned_savings_paise=plan.planned_savings_paise if plan else 0,
    )


@router.get(
    "/spending-plan",
    response_model=TransactionSpendingPlanResponse,
)
def get_transaction_spending_plan(db: Session = Depends(get_db)):
    user_id, account_id = get_intake_account(db)
    return _spending_plan_response(db, user_id, account_id)


@router.put(
    "/spending-plan",
    response_model=TransactionSpendingPlanResponse,
)
def update_transaction_spending_plan(
    payload: SpendingPlanUpdate,
    db: Session = Depends(get_db),
):
    user_id, account_id = get_intake_account(db)
    plan = db.query(UserSpendingPlan).filter(
        UserSpendingPlan.user_id == user_id,
    ).first()
    if plan is None:
        plan = UserSpendingPlan(user_id=user_id)
        db.add(plan)
    plan.monthly_available_income_paise = payload.monthly_available_income_paise
    plan.planned_savings_paise = payload.planned_savings_paise
    db.commit()
    return _spending_plan_response(db, user_id, account_id)


@router.post(
    "/extract",
    response_model=TransactionMessageExtractionResponse,
)
def extract_message(
    payload: TransactionMessageExtractionRequest,
    db: Session = Depends(get_db),
):
    extraction = extract_message_fields(payload.message)
    user_id = get_intake_user_id(db)
    prediction = predict_category(
        db,
        user_id=user_id,
        merchant=extraction.transaction.merchant,
        description=payload.message,
    )
    return apply_category_prediction(extraction, prediction)


@router.post(
    "/extract/batch",
    response_model=TransactionMessageExtractionBatchResponse,
)
def extract_messages(
    payload: TransactionMessageExtractionBatchRequest,
    db: Session = Depends(get_db),
):
    user_id = get_intake_user_id(db)
    results = []
    for message in payload.messages:
        extraction = extract_message_fields(message)
        prediction = predict_category(
            db,
            user_id=user_id,
            merchant=extraction.transaction.merchant,
            description=message,
        )
        results.append(apply_category_prediction(extraction, prediction))
    return {
        "results": results
    }


@router.get("/categories", response_model=list[str])
def get_categories(db: Session = Depends(get_db)):
    user_id = get_intake_user_id(db)
    if user_id is None:
        return list(DEFAULT_CATEGORIES)
    return list_categories(db, user_id)


@router.post(
    "/categories/predict",
    response_model=CategoryPredictionResponse,
)
def predict_transaction_category(
    payload: CategoryPredictionRequest,
    db: Session = Depends(get_db),
):
    user_id = get_intake_user_id(db)
    return predict_category(
        db,
        user_id=user_id,
        merchant=payload.merchant,
        description=payload.description,
    )


@router.post(
    "/categories/predict/batch",
    response_model=CategoryPredictionBatchResponse,
)
def predict_transaction_categories(
    payload: CategoryPredictionBatchRequest,
    db: Session = Depends(get_db),
):
    user_id = get_intake_user_id(db)
    return {
        "results": [
            predict_category(
                db,
                user_id=user_id,
                merchant=transaction.merchant,
                description=transaction.description,
            )
            for transaction in payload.transactions
        ]
    }


@router.get(
    "/categories/rules",
    response_model=list[CategoryRuleResponse],
)
def get_category_rules(db: Session = Depends(get_db)):
    user_id = get_intake_user_id(db)
    if user_id is None:
        return []
    return db.query(CategoryRule).filter(
        CategoryRule.user_id == user_id,
    ).order_by(CategoryRule.created_at.desc()).all()


@router.post(
    "/categories/rules",
    response_model=CategoryRuleResponse,
)
def create_category_rule(
    payload: CategoryRuleCreate,
    db: Session = Depends(get_db),
):
    user_id = get_intake_user_id(db)
    if user_id is None:
        raise HTTPException(
            status_code=409,
            detail="Create a user and account before adding categorisation rules.",
        )
    rule = save_category_rule(
        db,
        user_id=user_id,
        rule_type=payload.rule_type,
        match_value=payload.match_value,
        category=payload.category,
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/categories/rules/{rule_id}", status_code=204)
def delete_category_rule(
    rule_id: int,
    db: Session = Depends(get_db),
):
    user_id = get_intake_user_id(db)
    if user_id is None:
        raise HTTPException(
            status_code=409,
            detail="Create a user and account before managing categorisation rules.",
        )
    rule = db.query(CategoryRule).filter(
        CategoryRule.id == rule_id,
        CategoryRule.user_id == user_id,
    ).first()
    if rule is None:
        raise HTTPException(status_code=404, detail="Categorisation rule not found.")
    db.delete(rule)
    db.commit()


def serialize_review(
    transaction: Transaction,
    review: TransactionReview,
) -> dict:
    return {
        "id": review.id,
        "transaction": transaction,
        "status": review.status,
        "source_type": review.source_type,
        "original_source": review.original_source,
        "confidence": review.confidence,
        "corrected": review.corrected,
        "created_at": review.created_at,
        "reviewed_at": review.reviewed_at,
    }


@router.get(
    "/review",
    response_model=list[TransactionReviewResponse],
)
def get_transaction_reviews(
    status: Literal["pending", "approved", "rejected", "all"] = Query("all"),
    low_confidence: bool = False,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    user_id = get_intake_user_id(db)
    if user_id is None:
        raise HTTPException(
            status_code=409,
            detail="Create a user and account before reviewing transactions.",
        )
    query = db.query(TransactionReview, Transaction).join(
        Transaction,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(Transaction.user_id == user_id)
    if status != "all":
        query = query.filter(TransactionReview.status == status)
    if low_confidence:
        query = query.filter(
            TransactionReview.confidence.isnot(None),
            TransactionReview.confidence < 0.8,
        )

    return [
        serialize_review(transaction, review)
        for review, transaction in query.order_by(
            TransactionReview.created_at.desc()
        ).limit(limit).all()
    ]


@router.get("/review/summary", response_model=TransactionReviewSummary)
def get_transaction_review_summary(db: Session = Depends(get_db)):
    user_id = get_intake_user_id(db)
    if user_id is None:
        return {
            "pending_count": 0,
            "approved_count": 0,
            "rejected_count": 0,
            "corrected_count": 0,
            "low_confidence_count": 0,
        }
    query = db.query(TransactionReview).join(
        Transaction,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(Transaction.user_id == user_id)
    pending_count = query.filter(TransactionReview.status == "pending").count()
    approved_count = db.query(Transaction).outerjoin(
        TransactionReview,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        Transaction.user_id == user_id,
        or_(
            TransactionReview.id.is_(None),
            TransactionReview.status == "approved",
        ),
    ).count()
    rejected_count = query.filter(TransactionReview.status == "rejected").count()
    corrected_count = query.filter(TransactionReview.corrected.is_(True)).count()
    low_confidence_count = query.filter(
        TransactionReview.status == "pending",
        TransactionReview.confidence.isnot(None),
        TransactionReview.confidence < 0.8,
    ).count()
    return {
        "pending_count": pending_count,
        "approved_count": approved_count,
        "rejected_count": rejected_count,
        "corrected_count": corrected_count,
        "low_confidence_count": low_confidence_count,
    }


@router.patch(
    "/review/{review_id}",
    response_model=TransactionReviewResponse,
)
def update_transaction_review(
    review_id: int,
    payload: TransactionReviewUpdate,
    db: Session = Depends(get_db),
):
    user_id = get_intake_user_id(db)
    if user_id is None:
        raise HTTPException(
            status_code=409,
            detail="Create a user and account before reviewing transactions.",
        )
    result = db.query(TransactionReview, Transaction).join(
        Transaction,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        TransactionReview.id == review_id,
        Transaction.user_id == user_id,
    ).first()
    if result is None:
        raise HTTPException(status_code=404, detail="Review item not found.")
    review, transaction = result

    updates = payload.model_dump(exclude={"status"}, exclude_unset=True)
    if updates.get("transaction_type") is None:
        updates.pop("transaction_type", None)
    if updates.get("category") is None and "category" in updates:
        updates["category"] = "Other"
    was_changed = False
    changed_fields = set()
    for field, value in updates.items():
        if getattr(transaction, field) != value:
            setattr(transaction, field, value)
            was_changed = True
            changed_fields.add(field)

    review.status = payload.status
    review.reviewed_at = datetime.utcnow()
    review.corrected = review.corrected or was_changed
    if "transaction_type" in changed_fields:
        transaction.classification_confidence = 1.0
        transaction.classification_source = "user"
        transaction.classification_reason = "Corrected during transaction review."
        transaction.is_recurring = (
            transaction.transaction_type == "RECURRING_SUBSCRIPTION"
        )
    if payload.status == "approved" and (
        "category" in changed_fields or "merchant" in changed_fields
    ):
        ensure_user_category(db, user_id, transaction.category)
        if transaction.merchant and transaction.category:
            save_category_rule(
                db,
                user_id=user_id,
                rule_type="merchant",
                match_value=transaction.merchant,
                category=transaction.category,
            )

    db.commit()
    db.refresh(review)
    db.refresh(transaction)
    return serialize_review(transaction, review)


@router.post(
    "/review/bulk-approve",
    response_model=BulkReviewApproveResponse,
)
def bulk_approve_transaction_reviews(
    payload: BulkReviewApproveRequest,
    db: Session = Depends(get_db),
):
    user_id = get_intake_user_id(db)
    if user_id is None:
        raise HTTPException(
            status_code=409,
            detail="Create a user and account before reviewing transactions.",
        )
    reviews = db.query(TransactionReview).join(
        Transaction,
        TransactionReview.transaction_id == Transaction.id,
    ).filter(
        TransactionReview.id.in_(set(payload.review_ids)),
        Transaction.user_id == user_id,
        TransactionReview.status == "pending",
    ).all()
    reviewed_at = datetime.utcnow()
    for review in reviews:
        review.status = "approved"
        review.reviewed_at = reviewed_at
    db.commit()
    return {"approved_count": len(reviews)}


@router.post("/imports", response_model=TransactionImportResponse)
def create_transaction_import(
    payload: TransactionImportCreate,
    db: Session = Depends(get_db),
):
    user_id, account_id = get_intake_account(db)
    transactions = []
    review_rows = []
    successful_count = 0
    skipped_count = 0
    classification_history = _approved_classification_history(
        db,
        user_id=user_id,
        account_id=account_id,
    )
    candidates = _existing_duplicate_candidates(
        db,
        user_id=user_id,
        account_id=account_id,
    )

    for record in payload.records:
        errors = list(dict.fromkeys(
            error.strip() for error in record.errors if error.strip()
        ))
        transaction = None

        if record.transaction is None:
            if not errors:
                errors.append("Transaction data is missing.")
        else:
            try:
                transaction = TransactionCreate.model_validate(record.transaction)
            except ValidationError as error:
                for issue in error.errors():
                    location = ".".join(str(part) for part in issue["loc"])
                    errors.append(f"{location}: {issue['msg']}")

        if errors:
            continue

        matches = find_duplicate_matches(transaction, candidates)
        if matches and record.duplicate_resolution is None:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Possible duplicate transactions need a decision before saving.",
                    "row_number": record.row_number,
                    "matches": matches,
                },
            )
        if record.duplicate_resolution == "keep" and not matches:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "The duplicate match is no longer available. Check duplicates again.",
                    "row_number": record.row_number,
                },
            )
        if record.duplicate_resolution == "skip":
            if not matches:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": "The duplicate match is no longer available. Check duplicates again.",
                        "row_number": record.row_number,
                    },
                )
            skipped_count += 1
            continue

        if (
            record.classification_source == "user"
            and transaction.transaction_type is not None
        ):
            classification = {
                "transaction_type": transaction.transaction_type,
                "confidence": 1.0,
                "reason": "Selected by the user.",
                "source": "user",
            }
        else:
            classification = classify_transaction(
                transaction.model_dump(),
                classification_history,
            )

        transaction_data = transaction.model_dump()
        transaction_data.update(
            user_id=user_id,
            account_id=account_id,
            direction=transaction.direction.upper(),
            category=transaction.category or "Other",
            transaction_type=classification["transaction_type"],
            classification_confidence=classification["confidence"],
            classification_source=classification["source"],
            classification_reason=classification["reason"],
            is_recurring=(
                classification["transaction_type"] == "RECURRING_SUBSCRIPTION"
            ),
            source=payload.source.upper(),
            is_duplicate=bool(matches),
        )
        ensure_user_category(db, user_id, transaction.category)
        if record.remember_category and transaction.merchant and transaction.category:
            save_category_rule(
                db,
                user_id=user_id,
                rule_type="merchant",
                match_value=transaction.merchant,
                category=transaction.category,
            )
        new_transaction = Transaction(**transaction_data)
        transactions.append(new_transaction)
        review_rows.append((new_transaction, record))
        candidates.append({
            "id": None,
            "row_number": record.row_number,
            "source": payload.source.upper(),
            "transaction": transaction.model_dump(),
        })
        classification_history.append(transaction_data)
        successful_count += 1

    import_record = TransactionImport(
        user_id=user_id,
        source=payload.source,
        filename=payload.filename,
        total_count=len(payload.records) - skipped_count,
        successful_count=successful_count,
        rejected_count=len(payload.records) - skipped_count - successful_count,
    )

    db.add_all(transactions)
    db.flush()
    initial_status = "approved" if payload.source == "manual" else "pending"
    reviewed_at = datetime.utcnow() if initial_status == "approved" else None
    db.add_all([
        TransactionReview(
            transaction_id=transaction.id,
            status=initial_status,
            source_type=payload.source,
            original_source=record.original_source or transaction.description,
            confidence=record.confidence,
            corrected=record.corrected,
            reviewed_at=reviewed_at,
        )
        for transaction, record in review_rows
    ])
    db.add(import_record)
    db.commit()
    db.refresh(import_record)
    return import_record


@router.get("/imports", response_model=list[TransactionImportResponse])
def get_transaction_imports(db: Session = Depends(get_db)):
    user_id, _ = get_intake_account(db)
    return (
        db.query(TransactionImport)
        .filter(TransactionImport.user_id == user_id)
        .order_by(TransactionImport.created_at.desc())
        .limit(100)
        .all()
    )