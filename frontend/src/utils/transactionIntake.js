const FIELD_ALIASES = {
  amount: ["amount", "transaction amount", "value", "amt", "amount inr", "amount rs"],
  debit: ["debit", "debit amount", "withdrawal", "withdrawn", "withdrawal amount"],
  credit: ["credit", "credit amount", "deposit", "deposited", "deposit amount"],
  direction: ["direction", "type", "transaction type", "dr cr", "transaction direction"],
  description: ["description", "narration", "details", "remarks", "transaction details", "particulars"],
  transaction_date: ["date", "transaction date", "txn date", "value date", "timestamp"],
  merchant: ["merchant", "counterparty", "payee", "recipient", "beneficiary"],
  category: ["category"],
  payment_method: ["payment method", "mode", "channel", "instrument"],
  external_ref: [
    "reference",
    "reference number",
    "reference no",
    "ref no",
    "upi ref no",
    "utr",
    "rrn",
    "transaction id",
    "txn id",
  ],
};

export const CSV_FIELDS = [
  { key: "amount", label: "Amount" },
  { key: "debit", label: "Debit amount" },
  { key: "credit", label: "Credit amount" },
  { key: "direction", label: "Income / expense" },
  { key: "description", label: "Description" },
  { key: "transaction_date", label: "Transaction date" },
  { key: "merchant", label: "Merchant" },
  { key: "category", label: "Category" },
  { key: "payment_method", label: "Payment method" },
  { key: "external_ref", label: "Reference number" },
];

const FIELD_CONFIDENCE_WEIGHTS = {
  amount_paise: 0.25,
  direction: 0.25,
  transaction_date: 0.15,
  merchant: 0.15,
  external_ref: 0.08,
  payment_method: 0.07,
  category: 0.05,
};

function calculateOverallConfidence(fieldConfidence) {
  return Number(
    Object.entries(FIELD_CONFIDENCE_WEIGHTS)
      .reduce(
        (score, [field, weight]) =>
          score + (fieldConfidence[field] || 0) * weight,
        0,
      )
      .toFixed(2),
  );
}

function normalizePaymentMethod(value) {
  const paymentMethod = String(value ?? "").trim().toLowerCase();
  if (!paymentMethod) return null;
  if (/upi|phonepe|google pay|gpay|paytm/.test(paymentMethod)) return "UPI";
  if (paymentMethod === "cash") return "cash";
  if (paymentMethod === "card") return "card";
  if (/^bank$|bank transfer|neft|imps|rtgs/.test(paymentMethod)) return "bank";
  return null;
}

export function parseCsv(text) {
  const rows = [];
  let row = [];
  let cell = "";
  let quoted = false;
  const input = text.replace(/^\uFEFF/, "");

  for (let index = 0; index < input.length; index += 1) {
    const character = input[index];

    if (quoted) {
      if (character === '"' && input[index + 1] === '"') {
        cell += '"';
        index += 1;
      } else if (character === '"') {
        quoted = false;
      } else {
        cell += character;
      }
    } else if (character === '"' && cell.length === 0) {
      quoted = true;
    } else if (character === ",") {
      row.push(cell.trim());
      cell = "";
    } else if (character === "\n" || character === "\r") {
      if (character === "\r" && input[index + 1] === "\n") index += 1;
      row.push(cell.trim());
      if (row.some((value) => value !== "")) rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += character;
    }
  }

  if (quoted) throw new Error("The CSV contains an unclosed quoted field.");
  row.push(cell.trim());
  if (row.some((value) => value !== "")) rows.push(row);

  if (rows.length < 2) {
    throw new Error("The CSV needs a header row and at least one transaction.");
  }

  const headers = rows[0].map((header, index) => header || `Column ${index + 1}`);
  const records = rows.slice(1).map((cells) =>
    Object.fromEntries(headers.map((header, index) => [header, cells[index] ?? ""])),
  );

  return { headers, records };
}

export function suggestCsvMapping(headers) {
  const mapping = {};
  const normalizedHeaders = headers.map((header) =>
    header.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(),
  );

  for (const { key } of CSV_FIELDS) {
    const aliases = FIELD_ALIASES[key];
    const headerIndex = normalizedHeaders.findIndex((header) =>
      aliases.includes(header),
    );
    if (headerIndex !== -1) mapping[key] = headers[headerIndex];
  }

  return mapping;
}

function parseAmount(value) {
  const text = String(value ?? "").trim();
  if (!text) return null;

  const isParenthesizedNegative = /^\(.*\)$/.test(text);
  const numeric = Number(
    text.replace(/[₹,\s]/g, "").replace(/^(?:INR|Rs\.?)/i, "").replace(/[)]$/, "").replace(/^\(/, ""),
  );
  if (!Number.isFinite(numeric)) return null;

  const signedValue = isParenthesizedNegative ? -Math.abs(numeric) : numeric;
  return {
    paise: Math.round(Math.abs(signedValue) * 100),
    isNegative: signedValue < 0,
  };
}

function parseDate(value) {
  const text = String(value ?? "").trim();
  if (!text) return null;
  const isoDate = text.match(/^(\d{4}-\d{2}-\d{2})(?:$|[ T])/);
  if (isoDate && /^\d{4}-\d{2}-\d{2}$/.test(isoDate[1])) {
    const [year, month, day] = isoDate[1].split("-").map(Number);
    const date = new Date(year, month - 1, day);
    return date.getFullYear() === year &&
      date.getMonth() === month - 1 &&
      date.getDate() === day
      ? `${isoDate[1]}T12:00:00`
      : null;
  }

  const dayFirst = text.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$/);
  let date;
  if (dayFirst) {
    date = new Date(Number(dayFirst[3]), Number(dayFirst[2]) - 1, Number(dayFirst[1]));
    if (
      date.getFullYear() !== Number(dayFirst[3]) ||
      date.getMonth() !== Number(dayFirst[2]) - 1 ||
      date.getDate() !== Number(dayFirst[1])
    ) {
      return null;
    }
  } else {
    date = new Date(text);
  }

  if (Number.isNaN(date.getTime())) return null;
  const localDate = [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
  return `${localDate}T12:00:00`;
}

function normalizeDirection(value) {
  const direction = String(value ?? "").trim().toLowerCase();
  if (
    /^(cr|credit|income|received|deposit|inflow)$/.test(direction) ||
    /\b(credited|received|deposited|inflow)\b/.test(direction)
  ) {
    return "income";
  }
  if (
    /^(dr|debit|expense|paid|withdraw|outflow)$/.test(direction) ||
    /\b(debited|paid|withdrawn|sent|outflow)\b/.test(direction)
  ) {
    return "expense";
  }
  return null;
}

export function validateIntakeTransaction(transaction) {
  const errors = [];
  if (!transaction.amount_paise || transaction.amount_paise <= 0) {
    errors.push("Amount must be greater than zero.");
  }
  if (!transaction.direction) errors.push("Income or expense direction is missing.");
  if (!transaction.description?.trim()) errors.push("Description is missing.");
  if (!transaction.transaction_date) errors.push("A valid transaction date is required.");
  if (
    transaction.payment_method &&
    !normalizePaymentMethod(transaction.payment_method)
  ) {
    errors.push("Payment method must be UPI, cash, card, or bank.");
  }
  return errors;
}

export function buildCsvPreview(records, mapping) {
  return records.map((record, index) => {
    const debit = mapping.debit ? parseAmount(record[mapping.debit]) : null;
    const credit = mapping.credit ? parseAmount(record[mapping.credit]) : null;
    const rawAmount = mapping.amount ? parseAmount(record[mapping.amount]) : null;
    const rawPaymentMethod = String(record[mapping.payment_method] ?? "").trim();
    const amount = debit?.paise ? debit : credit?.paise ? credit : rawAmount;
    const direction =
      debit?.paise
        ? "expense"
        : credit?.paise
          ? "income"
          : normalizeDirection(record[mapping.direction]) ||
            (rawAmount?.isNegative ? "expense" : null);

    const transaction = {
      amount_paise: amount?.paise ?? 0,
      direction,
      description:
        String(record[mapping.description] ?? "").trim() ||
        String(record[mapping.merchant] ?? "").trim(),
      merchant: String(record[mapping.merchant] ?? "").trim() || null,
      category: String(record[mapping.category] ?? "").trim() || null,
      payment_method: normalizePaymentMethod(rawPaymentMethod),
      external_ref: String(record[mapping.external_ref] ?? "").trim() || null,
      transaction_date: parseDate(record[mapping.transaction_date]),
    };

    const errors = validateIntakeTransaction(transaction);
    if (rawPaymentMethod && !transaction.payment_method) {
      errors.push("Payment method must be UPI, cash, card, or bank.");
    }
    if (!mapping.amount && !mapping.debit && !mapping.credit) {
      errors.unshift("Map an amount, debit, or credit column.");
    }

    const field_confidence = {
      amount_paise: transaction.amount_paise ? 0.98 : 0,
      direction: transaction.direction
        ? mapping.direction || mapping.debit || mapping.credit
          ? 0.98
          : 0.8
        : 0,
      transaction_date: transaction.transaction_date ? 0.98 : 0,
      merchant: transaction.merchant ? 0.98 : 0,
      category: transaction.category ? 0.98 : 0,
      payment_method: transaction.payment_method ? 0.98 : 0,
      external_ref: transaction.external_ref ? 0.98 : 0,
      description: transaction.description ? 0.98 : 0,
    };

    return {
      row_number: index + 2,
      transaction,
      errors,
      field_confidence,
      overall_confidence: calculateOverallConfidence(field_confidence),
      category_source: transaction.category ? "csv" : null,
    };
  });
}

export function enrichCsvPreview(previewRows, mapping, extractions) {
  return previewRows.map((row, index) => {
    const extracted = extractions[index]?.transaction;
    if (!extracted) return row;

    const original = row.transaction;
    const transaction = {
      ...original,
      amount_paise: original.amount_paise || extracted.amount_paise || 0,
      direction: original.direction || extracted.direction,
      transaction_date: original.transaction_date || extracted.transaction_date,
      merchant: original.merchant || extracted.merchant,
      category: original.category || extracted.category,
      payment_method: original.payment_method || extracted.payment_method,
      external_ref: original.external_ref || extracted.external_ref,
      description: original.description || extracted.merchant || "",
    };
    const field_confidence = {
      ...extractions[index].field_confidence,
      amount_paise: original.amount_paise ? 0.99 : extractions[index].field_confidence.amount_paise,
      direction: original.direction ? 0.99 : extractions[index].field_confidence.direction,
      transaction_date: original.transaction_date ? 0.99 : extractions[index].field_confidence.transaction_date,
      merchant: original.merchant ? 0.99 : extractions[index].field_confidence.merchant,
      category: original.category ? 0.99 : extractions[index].field_confidence.category,
      payment_method: original.payment_method ? 0.99 : extractions[index].field_confidence.payment_method,
      external_ref: original.external_ref ? 0.99 : extractions[index].field_confidence.external_ref,
      description: original.description ? 0.99 : extractions[index].field_confidence.description,
    };
    const errors = validateIntakeTransaction(transaction);
    if (
      row.errors.some((error) => error.startsWith("Payment method must be")) &&
      !transaction.payment_method
    ) {
      errors.push("Payment method must be UPI, cash, card, or bank.");
    }
    if (
      !mapping.amount &&
      !mapping.debit &&
      !mapping.credit &&
      !transaction.amount_paise
    ) {
      errors.unshift("Map an amount, debit, or credit column.");
    }

    return {
      ...row,
      transaction,
      errors,
      field_confidence,
      overall_confidence: calculateOverallConfidence(field_confidence),
      category_source: original.category
        ? "csv"
        : extractions[index].category_source,
      category_matched_rule: extractions[index].category_matched_rule,
    };
  });
}

export function applyCategoryPredictions(previewRows, predictions) {
  return previewRows.map((row, index) => {
    if (row.category_source === "csv") return row;

    const prediction = predictions[index];
    if (!prediction) return row;

    const transaction = {
      ...row.transaction,
      category: prediction.category,
    };
    const field_confidence = {
      ...row.field_confidence,
      category: prediction.confidence,
    };

    return {
      ...row,
      transaction,
      field_confidence,
      overall_confidence: calculateOverallConfidence(field_confidence),
      category_source: prediction.source,
      category_matched_rule: prediction.matched_rule,
    };
  });
}

export function formatRupees(amountPaise) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format((amountPaise || 0) / 100);
}
