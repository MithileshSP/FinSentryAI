import re
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.database.models import CategoryRule, UserCategory


DEFAULT_CATEGORIES = (
    "Food",
    "Shopping",
    "Transportation",
    "Entertainment",
    "Healthcare",
    "Education",
    "Utilities",
    "Rent",
    "Travel",
    "Salary",
    "Investments",
    "Transfers",
    "Other",
)

CATEGORY_PATTERNS = (
    (
        re.compile(r"\b(?:swiggy|zomato|restaurant|grocery|grocer|food|blinkit|zepto)\b", re.I),
        "Food",
    ),
    (
        re.compile(r"\b(?:amazon|flipkart|myntra|ajio|shopping)\b", re.I),
        "Shopping",
    ),
    (
        re.compile(r"\b(?:uber|ola|rapido|metro|irctc|petrol|fuel|parking)\b", re.I),
        "Transportation",
    ),
    (
        re.compile(r"\b(?:netflix|spotify|hotstar|bookmyshow|cinema)\b", re.I),
        "Entertainment",
    ),
    (
        re.compile(r"\b(?:pharmacy|medical|apollo|netmeds|hospital|clinic)\b", re.I),
        "Healthcare",
    ),
    (
        re.compile(r"\b(?:school|tuition|university|college|education|course fee)\b", re.I),
        "Education",
    ),
    (
        re.compile(r"\b(?:electricity|water bill|internet|broadband|gas bill|airtel|jio)\b", re.I),
        "Utilities",
    ),
    (re.compile(r"\b(?:rent|landlord)\b", re.I), "Rent"),
    (
        re.compile(r"\b(?:flight|hotel|travel|makemytrip|goibibo|airbnb)\b", re.I),
        "Travel",
    ),
    (re.compile(r"\b(?:salary|payroll)\b", re.I), "Salary"),
    (
        re.compile(r"\b(?:mutual fund|stocks?|shares?|sip|zerodha|groww)\b", re.I),
        "Investments",
    ),
    (
        re.compile(r"\b(?:transfer|transferred|wallet load|self transfer)\b", re.I),
        "Transfers",
    ),
)


@dataclass(frozen=True)
class CategoryPrediction:
    category: str
    confidence: float
    source: Literal["user_rule", "merchant", "keyword", "fallback"]
    matched_rule: str | None = None


def normalize_category_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def ensure_user_category(db: Session, user_id: int, category: str | None) -> None:
    name = (category or "").strip()
    normalized_name = normalize_category_text(name)
    if not name or normalized_name in {
        normalize_category_text(default) for default in DEFAULT_CATEGORIES
    }:
        return

    existing = db.query(UserCategory.id).filter(
        UserCategory.user_id == user_id,
        UserCategory.normalized_name == normalized_name,
    ).first()
    if existing is None:
        db.add(UserCategory(
            user_id=user_id,
            name=name,
            normalized_name=normalized_name,
        ))


def save_category_rule(
    db: Session,
    *,
    user_id: int,
    rule_type: Literal["merchant", "keyword"],
    match_value: str,
    category: str,
) -> CategoryRule:
    cleaned_match = match_value.strip()
    normalized_value = normalize_category_text(cleaned_match)
    cleaned_category = category.strip()
    if not normalized_value:
        raise ValueError("The category rule must contain letters or numbers.")
    ensure_user_category(db, user_id, cleaned_category)

    rule = db.query(CategoryRule).filter(
        CategoryRule.user_id == user_id,
        CategoryRule.rule_type == rule_type,
        CategoryRule.normalized_value == normalized_value,
    ).first()
    if rule is None:
        rule = CategoryRule(
            user_id=user_id,
            rule_type=rule_type,
            match_value=cleaned_match,
            normalized_value=normalized_value,
            category=cleaned_category,
        )
        db.add(rule)
    else:
        rule.match_value = cleaned_match
        rule.category = cleaned_category
    return rule


def predict_category(
    db: Session,
    *,
    user_id: int | None,
    merchant: str | None,
    description: str,
) -> CategoryPrediction:
    normalized_merchant = normalize_category_text(merchant or "")
    normalized_text = normalize_category_text(f"{merchant or ''} {description}")

    if user_id is not None:
        rules = db.query(CategoryRule).filter(
            CategoryRule.user_id == user_id,
        ).all()
        for rule in rules:
            if (
                rule.rule_type == "merchant"
                and normalized_merchant
                and rule.normalized_value == normalized_merchant
            ):
                return CategoryPrediction(
                    rule.category,
                    0.99,
                    "user_rule",
                    f"Merchant: {rule.match_value}",
                )

        keyword_rules = sorted(
            (rule for rule in rules if rule.rule_type == "keyword"),
            key=lambda rule: len(rule.normalized_value),
            reverse=True,
        )
        for rule in keyword_rules:
            if (
                rule.normalized_value
                and f" {rule.normalized_value} " in f" {normalized_text} "
            ):
                return CategoryPrediction(
                    rule.category,
                    0.96,
                    "user_rule",
                    f"Contains: {rule.match_value}",
                )

    for pattern, category in CATEGORY_PATTERNS:
        if normalized_merchant and pattern.search(normalized_merchant):
            return CategoryPrediction(category, 0.90, "merchant")

    for pattern, category in CATEGORY_PATTERNS:
        if pattern.search(normalized_text):
            return CategoryPrediction(category, 0.76, "keyword")

    return CategoryPrediction("Other", 0.35, "fallback")


def list_categories(db: Session, user_id: int) -> list[str]:
    custom_categories = db.query(UserCategory.name).filter(
        UserCategory.user_id == user_id,
    ).order_by(UserCategory.name.collate("NOCASE")).all()
    return list(DEFAULT_CATEGORIES) + [name for (name,) in custom_categories]
