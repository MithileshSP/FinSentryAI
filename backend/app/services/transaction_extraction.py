import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.schemas.transaction_extraction import (
    ExtractedTransaction,
    TransactionMessageExtractionResponse,
)


AMOUNT_PATTERN = re.compile(
    r"(?:₹|INR\b|Rs\.?)\s*(?P<prefix_amount>\d[\d,]*(?:\.\d{1,2})?)"
    r"|(?P<suffix_amount>\d[\d,]*(?:\.\d{1,2})?)\s*(?:₹|INR\b|Rs\.?)",
    re.IGNORECASE,
)

DIRECTION_PATTERNS = (
    ("expense", re.compile(
        r"\b(?:dr|debited|debit|sent|paid|withdrawn|withdrawal|spent|purchase|purchased)\b",
        re.IGNORECASE,
    )),
    ("income", re.compile(
        r"\b(?:cr|credited|credit|received|deposited|deposit|refund(?:ed)?|cashback)\b",
        re.IGNORECASE,
    )),
)

DATE_PATTERNS = (
    re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?\b"),
    re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"),
    re.compile(
        r"\b\d{1,2}(?:st|nd|rd|th)?[ -](?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|"
        r"Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|"
        r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)[ ,/-]+\d{2,4}\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
        r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
        r"Dec(?:ember)?)[ -]+\d{1,2},?[ -]+\d{2,4}\b",
        re.IGNORECASE,
    ),
)

REFERENCE_PATTERN = re.compile(
    r"\b(?:UPI\s*)?(?:UTR|RRN|reference(?:\s*(?:number|no\.?))?|"
    r"ref(?:\s*(?:number|no\.?))?|transaction\s*(?:id|no\.?|reference)|"
    r"txn\s*(?:id|no\.?|ref))\s*[:#-]?\s*([A-Z0-9][A-Z0-9-]{3,29})\b",
    re.IGNORECASE,
)

MERCHANT_PATTERNS = (
    re.compile(
        r"\b(?:to|at)\s+(?:merchant\s*[:#-]?\s*)?"
        r"(?!your\b|a/c\b|account\b|ac\b|bank\b|upi\b|imps\b|neft\b|rtgs\b)"
        r"([A-Z0-9][A-Z0-9&'(). /-]{0,39}?)"
        r"(?=\s+(?:via|using|on|ref(?:erence)?|utr|rrn|txn|transaction|for|from|"
        r"a/c|account|avl|available|balance)\b|[,.;\n]|$)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bfrom\s+(?!your\b|a/c\b|account\b|ac\b|bank\b|upi\b|imps\b|neft\b|rtgs\b)"
        r"([A-Z][A-Z0-9&'(). /-]{1,39}?)"
        r"(?=\s+(?:via|using|on|ref(?:erence)?|utr|rrn|txn|transaction|for|to|"
        r"a/c|account|avl|available|balance)\b|[,.;\n]|$)",
        re.IGNORECASE,
    ),
)

KNOWN_MERCHANT_PATTERN = re.compile(
    r"(?<![A-Z0-9])"
    r"(Swiggy|Zomato|Uber|Ola|Rapido|Amazon|Flipkart|Myntra|Ajio|"
    r"Netflix|Spotify|Hotstar|BookMyShow|Blinkit|Zepto|Airtel|Jio|"
    r"Apollo Pharmacy|Netmeds)"
    r"(?![A-Z0-9])",
    re.IGNORECASE,
)

CATEGORY_RULES = (
    (re.compile(r"swiggy|zomato|restaurant|grocery|grocer|food|blinkit|zepto", re.I), "Food"),
    (re.compile(r"uber|ola|rapido|metro|irctc|petrol|fuel|parking", re.I), "Transport"),
    (re.compile(r"amazon|flipkart|myntra|ajio|shopping", re.I), "Shopping"),
    (re.compile(r"netflix|spotify|hotstar|bookmyshow|cinema", re.I), "Entertainment"),
    (re.compile(r"pharmacy|medical|apollo|netmeds|hospital|clinic", re.I), "Healthcare"),
    (re.compile(r"electricity|water bill|internet|broadband|gas bill|airtel|jio", re.I), "Bills"),
)

CONFIDENCE_WEIGHTS = {
    "amount_paise": 0.25,
    "direction": 0.25,
    "transaction_date": 0.15,
    "merchant": 0.15,
    "external_ref": 0.08,
    "payment_method": 0.07,
    "category": 0.05,
}


def _extract_amount(message: str, direction_matches: list[tuple[int, str]]) -> tuple[int | None, float]:
    candidates = []
    for match in AMOUNT_PATTERN.finditer(message):
        raw_amount = match.group("prefix_amount") or match.group("suffix_amount")
        try:
            amount_paise = int(Decimal(raw_amount.replace(",", "")) * 100)
        except InvalidOperation:
            continue
        if amount_paise <= 0:
            continue

        distance = min(
            (abs(match.start() - position) for position, _ in direction_matches),
            default=match.start(),
        )
        candidates.append((distance, match.start(), amount_paise))

    if not candidates:
        return None, 0.0
    _, _, amount_paise = min(candidates)
    return amount_paise, 0.98


def _extract_direction(message: str) -> tuple[str | None, list[tuple[int, str]], float]:
    matches = [
        (match.start(), direction)
        for direction, pattern in DIRECTION_PATTERNS
        for match in pattern.finditer(message)
    ]
    if not matches:
        return None, [], 0.0

    matches.sort(key=lambda item: item[0])
    return matches[0][1], matches, 0.95


def _parse_date(value: str) -> datetime | None:
    normalized = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", value, flags=re.IGNORECASE)
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?", normalized):
        try:
            return datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        except ValueError:
            return None

    for date_format in (
        "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%Y",
        "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y",
        "%d %b, %Y", "%b %d, %Y",
    ):
        try:
            parsed = datetime.strptime(normalized, date_format)
            if parsed.year < 100:
                parsed = parsed.replace(year=2000 + parsed.year)
            return parsed
        except ValueError:
            continue
    return None


def _extract_date(message: str) -> tuple[datetime | None, float]:
    for pattern in DATE_PATTERNS:
        for match in pattern.finditer(message):
            parsed = _parse_date(match.group())
            if parsed is not None:
                return parsed, 0.95
    return None, 0.0


def _extract_reference(message: str) -> tuple[str | None, float]:
    match = REFERENCE_PATTERN.search(message)
    return (match.group(1), 0.97) if match else (None, 0.0)


def _extract_merchant(message: str) -> tuple[str | None, float]:
    for pattern in MERCHANT_PATTERNS:
        match = pattern.search(message)
        if match:
            merchant = match.group(1).strip(" .,-")
            if merchant:
                return merchant, 0.88
    known_merchant = KNOWN_MERCHANT_PATTERN.search(message)
    if known_merchant:
        return known_merchant.group(1), 0.84
    return None, 0.0


def _extract_payment_method(message: str) -> tuple[str | None, float]:
    if re.search(r"\bupi\b", message, re.IGNORECASE):
        return "UPI", 0.97
    if re.search(r"\b(?:debit|credit)?\s*card\b|\bpos\b", message, re.IGNORECASE):
        return "card", 0.92
    if re.search(r"\b(?:atm|cash withdrawal)\b", message, re.IGNORECASE):
        return "cash", 0.90
    if re.search(r"\b(?:imps|neft|rtgs|net banking|bank transfer)\b", message, re.IGNORECASE):
        return "bank", 0.91
    return None, 0.0


def _infer_category(merchant: str | None, message: str) -> tuple[str | None, float]:
    text = f"{merchant or ''} {message}"
    for pattern, category in CATEGORY_RULES:
        if pattern.search(text):
            return category, 0.82
    return None, 0.0


def extract_transaction_message(
    message: str,
) -> TransactionMessageExtractionResponse:
    normalized_message = message.strip()
    direction, direction_matches, direction_confidence = _extract_direction(normalized_message)
    amount_paise, amount_confidence = _extract_amount(normalized_message, direction_matches)
    transaction_date, date_confidence = _extract_date(normalized_message)
    external_ref, reference_confidence = _extract_reference(normalized_message)
    merchant, merchant_confidence = _extract_merchant(normalized_message)
    payment_method, payment_confidence = _extract_payment_method(normalized_message)
    category, category_confidence = _infer_category(merchant, normalized_message)

    field_confidence = {
        "amount_paise": amount_confidence,
        "direction": direction_confidence,
        "transaction_date": date_confidence,
        "merchant": merchant_confidence,
        "external_ref": reference_confidence,
        "payment_method": payment_confidence,
        "category": category_confidence,
        "description": 0.88 if merchant else 0.55,
    }
    overall_confidence = round(
        sum(field_confidence[field] * weight for field, weight in CONFIDENCE_WEIGHTS.items()),
        2,
    )

    return TransactionMessageExtractionResponse(
        transaction=ExtractedTransaction(
            amount_paise=amount_paise,
            direction=direction,
            description=merchant or "Bank message transaction",
            merchant=merchant,
            category=category,
            payment_method=payment_method,
            transaction_date=transaction_date,
            external_ref=external_ref,
        ),
        field_confidence=field_confidence,
        overall_confidence=overall_confidence,
    )
