from datetime import datetime, timezone
from difflib import SequenceMatcher
import re
from typing import Any, Iterable


MERCHANT_SIMILARITY_THRESHOLD = 0.65
DATE_WINDOW_SECONDS = 24 * 60 * 60


def _value(transaction: Any, field: str) -> Any:
    if isinstance(transaction, dict):
        return transaction.get(field)
    return getattr(transaction, field, None)


def _normalized_text(value: Any) -> str:
    if not value:
        return ""
    return " ".join(
        re.findall(r"[^\W_]+", str(value).casefold(), flags=re.UNICODE)
    )


def _merchant_similarity(first: Any, second: Any) -> float:
    first_merchant = _normalized_text(_value(first, "merchant"))
    second_merchant = _normalized_text(_value(second, "merchant"))
    first_text = first_merchant or _normalized_text(_value(first, "description"))
    second_text = second_merchant or _normalized_text(_value(second, "description"))
    if not first_text or not second_text:
        return 0
    if first_text == second_text:
        return 1
    if min(len(first_text), len(second_text)) >= 4 and (
        first_text in second_text or second_text in first_text
    ):
        return 0.9

    first_tokens = set(first_text.split())
    second_tokens = set(second_text.split())
    union = first_tokens | second_tokens
    token_similarity = len(first_tokens & second_tokens) / len(union) if union else 0
    sequence_similarity = SequenceMatcher(None, first_text, second_text).ratio()
    return max(token_similarity, sequence_similarity)


def _datetime(value: Any) -> datetime | None:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _same_reference(first: Any, second: Any) -> bool:
    first_ref = _value(first, "external_ref")
    second_ref = _value(second, "external_ref")
    return bool(
        first_ref
        and second_ref
        and str(first_ref).strip().casefold() == str(second_ref).strip().casefold()
    )


def find_duplicate_matches(
    transaction: Any,
    candidates: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    matches = []
    transaction_date = _datetime(_value(transaction, "transaction_date"))

    for candidate in candidates:
        candidate_transaction = candidate["transaction"]
        same_reference = _same_reference(transaction, candidate_transaction)
        same_amount = (
            _value(transaction, "amount_paise")
            == _value(candidate_transaction, "amount_paise")
        )
        same_direction = (
            str(_value(transaction, "direction") or "").casefold()
            == str(_value(candidate_transaction, "direction") or "").casefold()
        )
        merchant_similarity = _merchant_similarity(
            transaction,
            candidate_transaction,
        )
        candidate_date = _datetime(
            _value(candidate_transaction, "transaction_date")
        )
        date_difference = (
            abs((transaction_date - candidate_date).total_seconds())
            if transaction_date and candidate_date
            else None
        )
        close_in_time = (
            date_difference is not None
            and date_difference <= DATE_WINDOW_SECONDS
        )

        if same_reference:
            score = 1.0
        elif (
            same_amount
            and same_direction
            and merchant_similarity >= MERCHANT_SIMILARITY_THRESHOLD
            and close_in_time
        ):
            score = round(
                0.8
                + merchant_similarity * 0.15
                + (1 - date_difference / DATE_WINDOW_SECONDS) * 0.05,
                2,
            )
        else:
            continue

        reasons = ["Same account"]
        if same_reference:
            reasons.append("Same external reference")
        if same_amount:
            reasons.append("Same amount")
        if same_direction:
            reasons.append("Same transaction direction")
        if merchant_similarity >= MERCHANT_SIMILARITY_THRESHOLD:
            reasons.append(
                f"Merchant/name similarity ({round(merchant_similarity * 100)}%)"
            )
        if close_in_time:
            reasons.append("Transaction date/time within 24 hours")

        matches.append({
            "id": candidate.get("id"),
            "row_number": candidate.get("row_number"),
            "source": candidate.get("source", "unknown"),
            "amount_paise": _value(candidate_transaction, "amount_paise"),
            "direction": _value(candidate_transaction, "direction"),
            "description": _value(candidate_transaction, "description"),
            "merchant": _value(candidate_transaction, "merchant"),
            "external_ref": _value(candidate_transaction, "external_ref"),
            "transaction_date": _value(candidate_transaction, "transaction_date"),
            "match_score": score,
            "reasons": reasons,
        })

    return sorted(matches, key=lambda match: match["match_score"], reverse=True)
