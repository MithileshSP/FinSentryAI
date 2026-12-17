import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Check,
  ChevronDown,
  Clock3,
  FileUp,
  MessageSquareText,
  Plus,
  RefreshCw,
  Upload,
  WalletCards,
  X,
} from "lucide-react";
import {
  buildCsvPreview,
  CSV_FIELDS,
  applyCategoryPredictions,
  enrichCsvPreview,
  formatRupees,
  parseCsv,
  suggestCsvMapping,
  validateIntakeTransaction,
} from "../utils/transactionIntake";
import {
  createTransactionImport,
  checkTransactionDuplicates,
  extractTransactionMessage,
  extractTransactionMessages,
  getImportHistory,
  getTransactionCategories,
  predictTransactionType,
  predictTransactionTypes,
  predictTransactionCategories,
  predictTransactionCategory,
} from "../services/api";
import { TRANSACTION_TYPES } from "../utils/transactionTypes";
import "./Transactions.css";

const INPUT_METHODS = [
  { id: "csv", label: "CSV statement", icon: FileUp },
  { id: "manual", label: "Manual entry", icon: Plus },
  { id: "message", label: "Bank message", icon: MessageSquareText },
];

const EMPTY_MANUAL = {
  amount: "",
  direction: "expense",
  description: "",
  merchant: "",
  category: "",
  payment_method: "",
  external_ref: "",
  transaction_date: new Date().toISOString().slice(0, 10),
};

const DEFAULT_CATEGORIES = [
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
];

const EXTRACTED_FIELDS = [
  { key: "amount_paise", label: "Amount", type: "amount" },
  { key: "direction", label: "Direction", type: "direction" },
  { key: "transaction_date", label: "Date", type: "date" },
  { key: "merchant", label: "Merchant", type: "text" },
  { key: "category", label: "Category", type: "text" },
  { key: "payment_method", label: "Payment method", type: "payment" },
  { key: "external_ref", label: "Reference number", type: "text" },
  { key: "description", label: "Description", type: "text" },
];

const FIELD_LABELS = Object.fromEntries(
  EXTRACTED_FIELDS.map(({ key, label }) => [key, label]),
);

function displayDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "—"
    : date.toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
      });
}

function dateInputValue(value) {
  if (!value) return "";
  const datePart = String(value).match(/^(\d{4}-\d{2}-\d{2})/);
  if (datePart) return datePart[1];
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
}

function dateTimeFromInput(value) {
  return value ? `${value}T12:00:00` : null;
}

function apiErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (typeof detail?.message === "string") return detail.message;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((issue) => issue?.msg)
      .filter((message) => typeof message === "string");
    if (messages.length) return messages.join("; ");
  }
  return fallback;
}

function getReviewFields(row) {
  return Object.entries(row.field_confidence || {})
    .filter(([field, confidence]) => {
      if (confidence >= 0.8) return false;
      const value = row.transaction[field];
      const corrected = row.corrected_fields?.includes(field);
      return !corrected || !String(value ?? "").trim();
    })
    .map(([field]) => FIELD_LABELS[field] || field);
}

function ExtractionFieldGrid({ row, onFieldChange }) {
  return (
    <div className="extraction-grid">
      {EXTRACTED_FIELDS.map(({ key, label, type }) => {
        const confidence = row.field_confidence[key] || 0;
        const corrected = row.corrected_fields?.includes(key);
        const value = row.transaction[key];
        const missingValue =
          type === "amount" || type === "date"
            ? !value
            : !String(value ?? "").trim();
        const needsReview = confidence < 0.8 && (!corrected || missingValue);

        return (
          <label
            key={key}
            className={`extraction-field ${needsReview ? "needs-review" : ""} ${corrected ? "manually-corrected" : ""}`}
          >
            <span className="extraction-field-heading">
              <span>{label}</span>
              <span className="field-confidence">
                {corrected && !missingValue
                  ? "Edited"
                  : `${Math.round(confidence * 100)}%${needsReview ? " · Review" : ""}`}
              </span>
            </span>
            {type === "amount" ? (
              <input
                aria-label={label}
                type="number"
                min="0"
                step="0.01"
                value={value ? value / 100 : ""}
                onChange={(event) => onFieldChange(key, event.target.value)}
              />
            ) : type === "direction" ? (
              <select
                aria-label={label}
                value={value || ""}
                onChange={(event) => onFieldChange(key, event.target.value)}
              >
                <option value="">Select direction</option>
                <option value="expense">Expense</option>
                <option value="income">Income</option>
              </select>
            ) : type === "date" ? (
              <input
                aria-label={label}
                type="date"
                value={dateInputValue(value)}
                onChange={(event) => onFieldChange(key, event.target.value)}
              />
            ) : type === "payment" ? (
              <select
                aria-label={label}
                value={value || ""}
                onChange={(event) => onFieldChange(key, event.target.value)}
              >
                <option value="">Not specified</option>
                <option value="UPI">UPI</option>
                <option value="bank">Bank transfer</option>
                <option value="cash">Cash</option>
                <option value="card">Card</option>
              </select>
            ) : (
              <input
                aria-label={label}
                type="text"
                value={value || ""}
                onChange={(event) => onFieldChange(key, event.target.value)}
              />
            )}
          </label>
        );
      })}
    </div>
  );
}

function sourceLabel(source) {
  return { csv: "CSV statement", manual: "Manual entry", message: "Bank message" }[
    source
  ] || source;
}

function categorySourceLabel(source) {
  return {
    user_rule: "Your rule",
    merchant: "Merchant match",
    keyword: "Text match",
    fallback: "General",
    csv: "Statement",
    user: "Your selection",
  }[source] || "Suggested";
}

function fallbackTransactionType(direction) {
  return direction === "income" ? "INCOME" : "REGULAR_EXPENSE";
}

function applyTransactionTypePredictions(rows, predictions) {
  const predictionsByRow = new Map(
    predictions.map((prediction) => [prediction.row_number, prediction]),
  );
  return rows.map((row) => {
    const prediction = predictionsByRow.get(row.row_number);
    if (!prediction) {
      return {
        ...row,
        transaction: {
          ...row.transaction,
          transaction_type: fallbackTransactionType(row.transaction.direction),
        },
        classification_confidence: 0.35,
        classification_source: "rules",
        classification_reason: "No type suggestion was returned; backend will classify on save.",
      };
    }
    return {
      ...row,
      transaction: {
        ...row.transaction,
        transaction_type: prediction.transaction_type,
      },
      classification_confidence: prediction.confidence,
      classification_source: prediction.source,
      classification_reason: prediction.reason,
    };
  });
}

export default function Transactions() {
  const fileInput = useRef(null);
  const csvPreviewRequest = useRef(0);
  const duplicateCheckRequest = useRef(0);
  const duplicateCheckTimer = useRef(null);
  const [method, setMethod] = useState("csv");
  const [csvFileName, setCsvFileName] = useState("");
  const [csvData, setCsvData] = useState(null);
  const [mapping, setMapping] = useState({});
  const [previewRows, setPreviewRows] = useState([]);
  const [editingCsvRow, setEditingCsvRow] = useState(null);
  const [messageText, setMessageText] = useState("");
  const [manualForm, setManualForm] = useState(EMPTY_MANUAL);
  const [categories, setCategories] = useState(DEFAULT_CATEGORIES);
  const [importHistory, setImportHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");
  const [pageError, setPageError] = useState("");
  const [notice, setNotice] = useState("");
  const [importing, setImporting] = useState(false);
  const [messageExtracting, setMessageExtracting] = useState(false);
  const [csvExtracting, setCsvExtracting] = useState(false);
  const [duplicateChecking, setDuplicateChecking] = useState(false);

  const validCount = useMemo(
    () => previewRows.filter((row) => row.errors.length === 0).length,
    [previewRows],
  );
  const rejectedCount = previewRows.length - validCount;
  const reviewCount = previewRows.filter(
    (row) => !row.errors.length && (
      getReviewFields(row).length > 0
      || (row.classification_confidence ?? 1) < 0.8
    ),
  ).length;
  const unresolvedDuplicateCount = previewRows.filter(
    (row) => !row.errors.length && row.duplicate_matches?.length && !row.duplicate_resolution,
  ).length;
  const duplicateCheckPending = previewRows.some((row) => row.duplicate_check_stale);
  const skippedDuplicateCount = previewRows.filter(
    (row) => row.duplicate_resolution === "skip",
  ).length;

  useEffect(() => {
    let active = true;
    getTransactionCategories()
      .then((categoryList) => {
        if (active) setCategories(categoryList);
      })
      .catch(() => {
        if (active) {
          setPageError(
            "Transaction categories could not be loaded. Existing intake fields remain available.",
          );
        }
      });
    getImportHistory()
      .then((history) => {
        if (active) setImportHistory(history);
      })
      .catch(() => {
        if (active) {
          setHistoryError(
            "Import history could not be loaded. Check that the backend is running, then retry.",
          );
        }
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });

    return () => {
      active = false;
      clearTimeout(duplicateCheckTimer.current);
    };
  }, []);

  async function refreshHistory() {
    setHistoryLoading(true);
    setHistoryError("");
    try {
      setImportHistory(await getImportHistory());
    } catch {
      setHistoryError("Import history could not be refreshed. Please try again.");
    } finally {
      setHistoryLoading(false);
    }
  }

  function chooseMethod(nextMethod) {
    csvPreviewRequest.current += 1;
    duplicateCheckRequest.current += 1;
    clearTimeout(duplicateCheckTimer.current);
    setDuplicateChecking(false);
    setCsvExtracting(false);
    setMethod(nextMethod);
    setPreviewRows([]);
    setEditingCsvRow(null);
    setPageError("");
    setNotice("");
  }

  async function fetchDuplicateMatches(rows, source) {
    const result = await checkTransactionDuplicates({
      source,
      records: rows.map(({ row_number, transaction }) => ({
        row_number,
        transaction,
      })),
    });
    const matchesByRow = new Map(
      result.results.map(({ row_number, matches }) => [row_number, matches]),
    );
    return rows.map((row) => ({
      ...row,
      duplicate_matches: matchesByRow.get(row.row_number) || [],
      duplicate_resolution: null,
      duplicate_check_stale: false,
    }));
  }

  async function recheckPreviewDuplicates(rows = previewRows, source = method) {
    if (!rows.length) return;
    const requestId = ++duplicateCheckRequest.current;
    clearTimeout(duplicateCheckTimer.current);
    setPreviewRows(rows.map((row) => ({ ...row, duplicate_check_stale: true })));
    setDuplicateChecking(true);
    setPageError("");
    try {
      const checkedRows = await fetchDuplicateMatches(rows, source);
      if (requestId === duplicateCheckRequest.current) setPreviewRows(checkedRows);
    } catch (error) {
      if (requestId === duplicateCheckRequest.current) {
        setPageError(apiErrorMessage(
          error,
          "Duplicate checks failed. Retry before saving these transactions.",
        ));
      }
    } finally {
      if (requestId === duplicateCheckRequest.current) setDuplicateChecking(false);
    }
  }

  function scheduleDuplicateRecheck(rows) {
    const requestId = ++duplicateCheckRequest.current;
    clearTimeout(duplicateCheckTimer.current);
    setDuplicateChecking(true);
    duplicateCheckTimer.current = setTimeout(async () => {
      try {
        const checkedRows = await fetchDuplicateMatches(rows, method);
        if (requestId === duplicateCheckRequest.current) setPreviewRows(checkedRows);
      } catch (error) {
        if (requestId === duplicateCheckRequest.current) {
          setPageError(apiErrorMessage(
            error,
            "Duplicate checks failed. Retry before saving these transactions.",
          ));
        }
      } finally {
        if (requestId === duplicateCheckRequest.current) setDuplicateChecking(false);
      }
    }, 350);
  }

  async function previewCsv(records, nextMapping) {
    const requestId = csvPreviewRequest.current + 1;
    csvPreviewRequest.current = requestId;
    duplicateCheckRequest.current += 1;
    clearTimeout(duplicateCheckTimer.current);
    setDuplicateChecking(false);
    const baseRows = buildCsvPreview(records, nextMapping).map((row, index) => ({
      ...row,
      original_source: JSON.stringify({
        filename: csvFileName,
        record: records[index],
      }),
    }));
    const descriptions = records.map((record, index) => ({
      index,
      text: String(record[nextMapping.description] ?? "").trim(),
    })).filter(({ text }) => text);
    const extractions = Array(records.length).fill(null);

    setPreviewRows(baseRows);
    setCsvExtracting(true);
    setPageError("");
    const predictionErrors = [];
    let rows = baseRows;
    try {
      if (descriptions.length) {
        const results = await extractTransactionMessages(
          descriptions.map(({ text }) => text),
        );
        if (requestId !== csvPreviewRequest.current) return;
        results.forEach((result, index) => {
          extractions[descriptions[index].index] = result;
        });
      }
      rows = enrichCsvPreview(baseRows, nextMapping, extractions);
    } catch (error) {
      predictionErrors.push(apiErrorMessage(
        error,
        "Narration extraction failed. Mapped CSV fields are still available to review.",
      ));
    }

    try {
      if (requestId !== csvPreviewRequest.current) return;
      const predictionRows = rows.map(({ transaction }, index) => ({
        index,
        transaction,
      })).filter(({ transaction }) =>
        transaction.merchant || transaction.description,
      );
      if (predictionRows.length) {
        const predictions = await predictTransactionCategories(
          predictionRows.map(({ transaction }) => ({
            merchant: transaction.merchant,
            description: transaction.description || "",
          })),
        );
        if (requestId !== csvPreviewRequest.current) return;
        const alignedPredictions = Array(rows.length).fill(null);
        predictions.forEach((prediction, index) => {
          alignedPredictions[predictionRows[index].index] = prediction;
        });
        rows = applyCategoryPredictions(rows, alignedPredictions);
      }
    } catch (error) {
      predictionErrors.push(apiErrorMessage(
        error,
        "Category prediction failed. You can still review and edit CSV categories.",
      ));
    }

    try {
      if (requestId !== csvPreviewRequest.current) return;
      const predictions = await predictTransactionTypes(rows.map((row) => ({
        row_number: row.row_number,
        transaction: row.transaction,
      })));
      if (requestId !== csvPreviewRequest.current) return;
      rows = applyTransactionTypePredictions(rows, predictions);
    } catch (error) {
      rows = applyTransactionTypePredictions(rows, []);
      predictionErrors.push(apiErrorMessage(
        error,
        "Transaction types could not be suggested. The backend will classify records when saved.",
      ));
    }

    try {
      if (requestId !== csvPreviewRequest.current) return;
      rows = await fetchDuplicateMatches(rows, "csv");
    } catch (error) {
      rows = rows.map((row) => ({ ...row, duplicate_check_stale: true }));
      predictionErrors.push(apiErrorMessage(
        error,
        "Duplicate checks failed. Retry before saving these transactions.",
      ));
    } finally {
      if (requestId === csvPreviewRequest.current) {
        setPreviewRows(rows);
        if (predictionErrors.length) setPageError(predictionErrors.join(" "));
        setCsvExtracting(false);
      }
    }
  }

  async function handleFileChange(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    duplicateCheckRequest.current += 1;
    clearTimeout(duplicateCheckTimer.current);
    setDuplicateChecking(false);
    setPageError("");
    setNotice("");
    setCsvFileName(file.name);
    setEditingCsvRow(null);
    try {
      const parsed = parseCsv(await file.text());
      const nextMapping = suggestCsvMapping(parsed.headers);
      setCsvData(parsed);
      setMapping(nextMapping);
      await previewCsv(parsed.records, nextMapping);
    } catch (error) {
      setCsvData(null);
      setMapping({});
      setPreviewRows([]);
      setPageError(error.message || "This CSV could not be read.");
    }
  }

  function handleMappingChange(field, value) {
    const nextMapping = { ...mapping, [field]: value };
    if (!value) delete nextMapping[field];
    setMapping(nextMapping);
    if (csvData) void previewCsv(csvData.records, nextMapping);
    setPageError("");
  }

  async function handleMessagePreview(event) {
    event.preventDefault();
    const requestId = ++duplicateCheckRequest.current;
    clearTimeout(duplicateCheckTimer.current);
    setDuplicateChecking(false);
    setPageError("");
    setNotice("");
    if (!messageText.trim()) {
      setPageError("Paste a bank or UPI notification to preview it.");
      return;
    }

    setMessageExtracting(true);
    setDuplicateChecking(true);
    try {
      const extraction = await extractTransactionMessage(messageText.trim());
      const transaction = extraction.transaction;
      let classification;
      try {
        classification = await predictTransactionType(transaction);
      } catch (error) {
        classification = {
          transaction_type: fallbackTransactionType(transaction.direction),
          confidence: 0.35,
          source: "rules",
          reason: "No type suggestion was returned; backend will classify on save.",
        };
        setPageError(apiErrorMessage(
          error,
          "Transaction type could not be suggested. The backend will classify it when saved.",
        ));
      }
      transaction.transaction_type = classification.transaction_type;
      const rows = [{
        row_number: 1,
        transaction,
        errors: validateIntakeTransaction(transaction),
        field_confidence: extraction.field_confidence,
        overall_confidence: extraction.overall_confidence,
        original_source: messageText.trim(),
        corrected_fields: [],
        classification_confidence: classification.confidence,
        classification_source: classification.source,
        classification_reason: classification.reason,
      }];
      try {
        const checkedRows = await fetchDuplicateMatches(rows, "message");
        if (requestId === duplicateCheckRequest.current) setPreviewRows(checkedRows);
      } catch (error) {
        if (requestId === duplicateCheckRequest.current) {
          setPreviewRows(rows.map((row) => ({ ...row, duplicate_check_stale: true })));
          setPageError(apiErrorMessage(
            error,
            "Duplicate checks failed. Retry before saving this transaction.",
          ));
        }
      }
    } catch (error) {
      if (requestId === duplicateCheckRequest.current) {
        setPageError(apiErrorMessage(
          error,
          "The message could not be analyzed. Check the backend connection and try again.",
        ));
      }
    } finally {
      if (requestId === duplicateCheckRequest.current) {
        setMessageExtracting(false);
        setDuplicateChecking(false);
      }
    }
  }

  async function handleManualPreview(event) {
    event.preventDefault();
    const requestId = ++duplicateCheckRequest.current;
    clearTimeout(duplicateCheckTimer.current);
    setDuplicateChecking(false);
    setPageError("");
    setNotice("");

    const amount = Number(manualForm.amount);
    const transaction = {
      amount_paise: Number.isFinite(amount) ? Math.round(amount * 100) : 0,
      direction: manualForm.direction,
      description: manualForm.description.trim(),
      merchant: manualForm.merchant.trim() || null,
      category: manualForm.category.trim() || null,
      payment_method: manualForm.payment_method.trim() || null,
      external_ref: manualForm.external_ref.trim() || null,
      transaction_date: dateTimeFromInput(manualForm.transaction_date),
    };
    let category_source = transaction.category ? "user" : "fallback";
    let category_confidence = transaction.category ? 1 : 0.35;
    if (!transaction.category) {
      try {
        const prediction = await predictTransactionCategory({
          merchant: transaction.merchant,
          description: transaction.description,
        });
        transaction.category = prediction.category;
        category_source = prediction.source;
        category_confidence = prediction.confidence;
      } catch (error) {
        transaction.category = "Other";
        category_confidence = 0.35;
        setPageError(apiErrorMessage(
          error,
          "Category prediction failed; using Other with low confidence. Choose a category to override.",
        ));
      }
    }
    const errors = [];
    if (transaction.amount_paise <= 0) errors.push("Amount must be greater than zero.");
    if (!transaction.description) errors.push("Description is missing.");
    if (!transaction.transaction_date) errors.push("A valid transaction date is required.");
    setDuplicateChecking(true);
    let classification;
    try {
      classification = await predictTransactionType(transaction);
    } catch (error) {
      classification = {
        transaction_type: fallbackTransactionType(transaction.direction),
        confidence: 0.35,
        source: "rules",
        reason: "No type suggestion was returned; backend will classify on save.",
      };
      setPageError(apiErrorMessage(
        error,
        "Transaction type could not be suggested. The backend will classify it when saved.",
      ));
    }
    transaction.transaction_type = classification.transaction_type;
    const rows = [{
      row_number: 1,
      transaction,
      errors,
      field_confidence: { category: category_confidence },
      category_source,
      original_source: JSON.stringify({
        direction: manualForm.direction,
        amount: manualForm.amount,
        description: manualForm.description.trim(),
        merchant: manualForm.merchant.trim() || null,
        category: manualForm.category.trim() || null,
        payment_method: manualForm.payment_method || null,
        external_ref: manualForm.external_ref.trim() || null,
        transaction_date: manualForm.transaction_date,
      }),
      corrected_fields: transaction.category && category_source === "user"
        ? ["category"]
        : [],
      classification_confidence: classification.confidence,
      classification_source: classification.source,
      classification_reason: classification.reason,
    }];
    setDuplicateChecking(true);
    try {
      const checkedRows = await fetchDuplicateMatches(rows, "manual");
      if (requestId === duplicateCheckRequest.current) setPreviewRows(checkedRows);
    } catch (error) {
      if (requestId === duplicateCheckRequest.current) {
        setPreviewRows(rows.map((row) => ({ ...row, duplicate_check_stale: true })));
        setPageError(apiErrorMessage(
          error,
          "Duplicate checks failed. Retry before saving this transaction.",
        ));
      }
    } finally {
      if (requestId === duplicateCheckRequest.current) setDuplicateChecking(false);
    }
  }

  function updateExtractedField(rowNumber, field, value) {
    const updatedRows = previewRows.map((row) => {
      if (row.row_number !== rowNumber) return row;

      let nextValue = value;
      if (field === "amount_paise") {
        nextValue = value === "" ? null : Math.round(Number(value) * 100);
      } else if (field === "transaction_date") {
        nextValue = dateTimeFromInput(value);
      } else if (field === "direction") {
        nextValue = value || null;
      } else if (field !== "description") {
        nextValue = value.trim() || null;
      }

      const transaction = { ...row.transaction, [field]: nextValue };
      return {
        ...row,
        transaction,
        category_source: field === "category" ? "user" : row.category_source,
        errors: validateIntakeTransaction(transaction),
        corrected_fields: [...new Set([...(row.corrected_fields || []), field])],
        duplicate_check_stale: true,
      };
    });
    setPreviewRows(updatedRows);
    scheduleDuplicateRecheck(updatedRows);
  }

  function updateDuplicateResolution(rowNumber, resolution) {
    setPreviewRows((rows) => rows.map((row) => (
      row.row_number === rowNumber
        ? { ...row, duplicate_resolution: resolution }
        : row
    )));
  }

  function updateClassificationType(rowNumber, transactionType) {
    setPreviewRows((rows) => rows.map((row) => {
      if (row.row_number !== rowNumber) return row;
      return {
        ...row,
        transaction: { ...row.transaction, transaction_type: transactionType },
        classification_confidence: 1,
        classification_source: "user",
        classification_reason: "Selected by you.",
        corrected_fields: [
          ...new Set([...(row.corrected_fields || []), "transaction_type"]),
        ],
      };
    }));
  }

  async function savePreview() {
    if (
      !previewRows.length
      || importing
      || duplicateCheckPending
      || duplicateChecking
      || unresolvedDuplicateCount
    ) return;
    setImporting(true);
    setPageError("");
    setNotice("");
    try {
      const skippedCount = skippedDuplicateCount;
      const rowsToSave = previewRows.filter(
        (row) => row.duplicate_resolution !== "skip",
      );
      if (!rowsToSave.length) {
        setNotice(`${skippedCount} possible ${skippedCount === 1 ? "duplicate was" : "duplicates were"} skipped. Nothing else to save.`);
        setPreviewRows([]);
        setEditingCsvRow(null);
        return;
      }
      const result = await createTransactionImport({
        source: method,
        filename: method === "csv" ? csvFileName : null,
        records: rowsToSave.map(({
          row_number,
          transaction,
          errors,
          corrected_fields,
          original_source,
          overall_confidence,
          duplicate_matches,
          duplicate_resolution,
          classification_source,
        }) => ({
          row_number,
          transaction,
          errors,
          remember_category:
            corrected_fields?.includes("category") ||
            corrected_fields?.includes("merchant") ||
            false,
          original_source,
          confidence: overall_confidence,
          corrected: Boolean(corrected_fields?.length),
          duplicate_resolution: duplicate_matches?.length
            ? duplicate_resolution
            : null,
          classification_source,
        })),
      });
      const savedNotice = method === "manual"
        ? `Import complete: ${result.successful_count} saved, ${result.rejected_count} rejected.`
        : `Import complete: ${result.successful_count} saved for review, ${result.rejected_count} rejected.`;
      setNotice(skippedCount
        ? `${savedNotice} ${skippedCount} possible ${skippedCount === 1 ? "duplicate was" : "duplicates were"} skipped.`
        : savedNotice);
      setPreviewRows([]);
      setEditingCsvRow(null);
      if (method === "manual") setManualForm(EMPTY_MANUAL);
      if (method === "message") setMessageText("");
      await refreshHistory();
    } catch (error) {
      const detail = error.response?.data?.detail;
      if (Number.isInteger(detail?.row_number)) {
        setPreviewRows((rows) => rows.map((row) => {
          if (row.row_number !== detail.row_number) return row;
          if (Array.isArray(detail.matches)) {
            return {
              ...row,
              duplicate_matches: detail.matches,
              duplicate_resolution: null,
              duplicate_check_stale: false,
            };
          }
          return {
            ...row,
            duplicate_resolution: null,
            duplicate_check_stale: true,
          };
        }));
      }
      setPageError(apiErrorMessage(
        error,
        "The import could not be saved. Check the backend connection and try again.",
      ));
    } finally {
      setImporting(false);
    }
  }

  function updateManualField(event) {
    const { name, value } = event.target;
    setManualForm((current) => ({ ...current, [name]: value }));
  }

  return (
    <div className="page transaction-page">
      <div className="transactions-heading">
        <div>
          <div className="eyebrow">TRANSACTION MANAGEMENT</div>
          <h1>Transactions</h1>
          <p>Bring every transaction into one clear, reviewable workflow.</p>
        </div>
        <div className="intake-status">
          <span className="status-indicator" />
          Unified intake
        </div>
      </div>

      <section className="intake-card" aria-labelledby="intake-heading">
        <div className="section-heading">
          <div className="section-icon">
            <WalletCards size={19} />
          </div>
          <div>
            <h2 id="intake-heading">Add transactions</h2>
            <p>Choose a source. Review the records before saving.</p>
          </div>
        </div>

        <div className="intake-methods" role="tablist" aria-label="Intake method">
          {INPUT_METHODS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={method === id}
              className={`method-tab ${method === id ? "selected" : ""}`}
              disabled={messageExtracting || csvExtracting}
              onClick={() => chooseMethod(id)}
            >
              <Icon size={17} />
              {label}
            </button>
          ))}
        </div>

        <div className="intake-form">
          {method === "csv" && (
            <div className="csv-intake">
              <input
                ref={fileInput}
                type="file"
                accept=".csv,text/csv"
                onChange={handleFileChange}
                hidden
              />
              <div className="upload-area">
                <div className="upload-icon">
                  <Upload size={20} />
                </div>
                <div className="upload-copy">
                  <strong>{csvFileName || "Upload a bank statement"}</strong>
                  <span>CSV files only. Your file is previewed before import.</span>
                </div>
                <button
                  type="button"
                  className="button button-secondary"
                  disabled={csvExtracting}
                  onClick={() => fileInput.current?.click()}
                >
                  {csvExtracting ? "Analyzing…" : "Choose CSV"}
                </button>
              </div>

              {csvData && (
                <div className="mapping-panel">
                  <div className="mapping-heading">
                    <div>
                      <h3>Match your columns</h3>
                      <p>Map an amount source, a description, and a date. Add a direction column when amounts are not signed.</p>
                    </div>
                    <span>
                      {csvExtracting
                        ? "Extracting row details…"
                        : `${csvData.headers.length} columns found`}
                    </span>
                  </div>
                  <div className="mapping-grid">
                    {CSV_FIELDS.map(({ key, label }) => (
                      <label className="mapping-field" key={key}>
                        <span>{label}{["description", "transaction_date"].includes(key) ? " *" : ""}</span>
                        <div className="select-wrap">
                          <select
                            value={mapping[key] || ""}
                            disabled={csvExtracting}
                            onChange={(event) => handleMappingChange(key, event.target.value)}
                            aria-label={`Map ${label} column`}
                          >
                            <option value="">Not mapped</option>
                            {csvData.headers.map((header) => (
                              <option key={header} value={header}>{header}</option>
                            ))}
                          </select>
                          <ChevronDown size={15} />
                        </div>
                      </label>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {method === "manual" && (
            <form className="manual-form" onSubmit={handleManualPreview}>
              <label>
                <span>Type</span>
                <div className="select-wrap">
                  <select
                    name="direction"
                    value={manualForm.direction}
                    onChange={updateManualField}
                  >
                    <option value="expense">Expense</option>
                    <option value="income">Income</option>
                  </select>
                  <ChevronDown size={15} />
                </div>
              </label>
              <label>
                <span>Amount (₹) *</span>
                <input
                  required
                  min="0.01"
                  step="0.01"
                  type="number"
                  name="amount"
                  value={manualForm.amount}
                  onChange={updateManualField}
                  placeholder="0.00"
                />
              </label>
              <label className="form-field-wide">
                <span>Description *</span>
                <input
                  required
                  name="description"
                  value={manualForm.description}
                  onChange={updateManualField}
                  placeholder="e.g. Grocery shopping"
                />
              </label>
              <label>
                <span>Date *</span>
                <input
                  required
                  type="date"
                  name="transaction_date"
                  value={manualForm.transaction_date}
                  onChange={updateManualField}
                />
              </label>
              <label>
                <span>Merchant</span>
                <input
                  name="merchant"
                  value={manualForm.merchant}
                  onChange={updateManualField}
                  placeholder="Optional"
                />
              </label>
              <label>
                <span>Category</span>
                <input
                  list="manual-transaction-categories"
                  name="category"
                  value={manualForm.category}
                  onChange={updateManualField}
                  placeholder="Optional"
                />
                <datalist id="manual-transaction-categories">
                  {categories.map((category) => (
                    <option key={category} value={category} />
                  ))}
                </datalist>
              </label>
              <label>
                <span>Payment method</span>
                <div className="select-wrap">
                  <select
                  name="payment_method"
                  value={manualForm.payment_method}
                  onChange={updateManualField}
                  >
                  <option value="">Not specified</option>
                  <option value="UPI">UPI</option>
                  <option value="bank">Bank transfer</option>
                  <option value="cash">Cash</option>
                  <option value="card">Card</option>
                  </select>
                  <ChevronDown size={15} />
                </div>
              </label>
              <label>
                <span>Reference number</span>
                <input
                  name="external_ref"
                  value={manualForm.external_ref}
                  onChange={updateManualField}
                  placeholder="Optional"
                />
              </label>
              <button type="submit" className="button button-secondary form-preview-button">
                Preview transaction
              </button>
            </form>
          )}

          {method === "message" && (
            <form className="message-form" onSubmit={handleMessagePreview}>
              <label htmlFor="bank-message">Paste a UPI or bank notification</label>
              <textarea
                id="bank-message"
                rows="4"
                maxLength={5000}
                disabled={messageExtracting}
                value={messageText}
                onChange={(event) => {
                  duplicateCheckRequest.current += 1;
                  clearTimeout(duplicateCheckTimer.current);
                  setDuplicateChecking(false);
                  setMessageText(event.target.value);
                  setPreviewRows([]);
                  setPageError("");
                }}
                placeholder="Example: Rs. 450.00 debited from your account for UPI payment to ..."
              />
              <div className="message-form-footer">
                <span>We’ll extract transaction details and flag fields that need review.</span>
                <button type="submit" className="button button-secondary" disabled={messageExtracting}>
                  {messageExtracting ? "Extracting…" : "Extract and preview"}
                </button>
              </div>
            </form>
          )}
        </div>

        {pageError && <div className="feedback feedback-error" role="alert">{pageError}</div>}
        {notice && <div className="feedback feedback-success" role="status"><Check size={16} />{notice}</div>}
      </section>

      {previewRows.length > 0 && (
        <section className="preview-card" aria-labelledby="preview-heading">
          <div className="preview-header">
            <div className="section-heading">
              <div className="section-icon preview-icon">
                <Clock3 size={18} />
              </div>
              <div>
                <h2 id="preview-heading">Review before saving</h2>
                <p>{previewRows.length} {previewRows.length === 1 ? "record" : "records"} from {sourceLabel(method).toLowerCase()}</p>
              </div>
            </div>
            <div className="preview-actions">
              <span className="count-pill count-valid"><Check size={14} />{validCount} ready</span>
              <span className={`count-pill ${rejectedCount ? "count-invalid" : ""}`}>
                <X size={14} />{rejectedCount} invalid
              </span>
              {reviewCount > 0 && (
                <span className="count-pill count-review">
                  {reviewCount} low confidence
                </span>
              )}
              {unresolvedDuplicateCount > 0 && (
                <span className="count-pill count-duplicate">
                  {unresolvedDuplicateCount} duplicate decision{unresolvedDuplicateCount === 1 ? "" : "s"} needed
                </span>
              )}
              {duplicateChecking && (
                <span className="count-pill count-duplicate">Checking duplicates…</span>
              )}
              {duplicateCheckPending && !duplicateChecking && (
                <button
                  type="button"
                  className="button button-secondary"
                  onClick={() => recheckPreviewDuplicates()}
                >
                  Retry duplicate check
                </button>
              )}
              <button
                type="button"
                className="button button-primary"
                onClick={savePreview}
                disabled={
                  !previewRows.length
                  || importing
                  || csvExtracting
                  || duplicateCheckPending
                  || duplicateChecking
                  || unresolvedDuplicateCount > 0
                }
              >
                {importing
                  ? "Saving..."
                  : validCount - skippedDuplicateCount
                    ? `Save ${validCount - skippedDuplicateCount} ${validCount - skippedDuplicateCount === 1 ? "transaction" : "transactions"}`
                    : "Record rejected rows"}
              </button>
            </div>
          </div>
          {method === "message" && previewRows.some((row) => row.field_confidence) && (
            <div className="extraction-review">
              {previewRows.filter((row) => row.field_confidence).map((row) => (
                <div key={row.row_number}>
                  <div className="extraction-quality">
                    <div>
                      <strong>Initial rule-based extraction confidence</strong>
                      <span>Review low-confidence fields. This score is a heuristic, not an ML probability.</span>
                    </div>
                    <span className={`overall-confidence ${row.overall_confidence < 0.7 ? "confidence-low" : ""}`}>
                      {Math.round(row.overall_confidence * 100)}%
                    </span>
                  </div>
                  <ExtractionFieldGrid
                    row={row}
                    onFieldChange={(field, value) =>
                      updateExtractedField(row.row_number, field, value)
                    }
                  />
                </div>
              ))}
            </div>
          )}
          <div className="preview-table-wrap">
            <table className="preview-table">
              <thead>
                <tr>
                  <th>Row</th>
                  <th>Description</th>
                  <th>Merchant</th>
                  <th>Category</th>
                  <th>Classification</th>
                  <th>Reference</th>
                  <th>Date</th>
                  <th>Type</th>
                  <th>Amount</th>
                  <th>Confidence</th>
                  <th>Review</th>
                </tr>
              </thead>
              <tbody>
                {previewRows.map((row) => (
                  <Fragment key={row.row_number}>
                    <tr className={row.errors.length ? "row-invalid" : ""}>
                      <td className="row-number">#{row.row_number}</td>
                      <td>
                        <strong>{row.transaction.description || "Missing description"}</strong>
                        {row.transaction.merchant && row.transaction.merchant !== row.transaction.description && (
                          <span className="table-subtext">{row.transaction.merchant}</span>
                        )}
                      </td>
                      <td>{row.transaction.merchant || "—"}</td>
                      <td>
                        {row.transaction.category || "—"}
                        {row.transaction.category && row.field_confidence?.category !== undefined && (
                          <span
                            className="category-confidence"
                            title={row.category_source === "user"
                              ? "Category selected by you"
                              : row.category_matched_rule || "Category prediction confidence"}
                          >
                            {row.category_source === "user"
                              ? categorySourceLabel(row.category_source)
                              : `${categorySourceLabel(row.category_source)} · ${Math.round(row.field_confidence.category * 100)}%`}
                          </span>
                        )}
                      </td>
                      <td className="classification-cell">
                        <select
                          aria-label={`Transaction type for row ${row.row_number}`}
                          value={row.transaction.transaction_type || fallbackTransactionType(row.transaction.direction)}
                          onChange={(event) =>
                            updateClassificationType(row.row_number, event.target.value)
                          }
                        >
                          {TRANSACTION_TYPES.map(({ value, label }) => (
                            <option key={value} value={value}>{label}</option>
                          ))}
                        </select>
                        <span
                          className={`classification-note ${(row.classification_confidence ?? 0) < 0.8 && row.classification_source !== "user" ? "classification-low" : ""}`}
                          title={row.classification_reason}
                        >
                          {row.classification_source === "user"
                            ? "Selected by you"
                            : `Rule-based · ${Math.round((row.classification_confidence || 0) * 100)}%`}
                        </span>
                        <span className="classification-reason" title={row.classification_reason}>
                          {row.classification_reason}
                        </span>
                      </td>
                      <td>{row.transaction.external_ref || "—"}</td>
                      <td>{displayDate(row.transaction.transaction_date)}</td>
                      <td>
                        {row.transaction.direction ? (
                          <span className={`transaction-type ${row.transaction.direction}`}>
                            {row.transaction.direction === "income" ? <ArrowDownLeft size={13} /> : <ArrowUpRight size={13} />}
                            {row.transaction.direction}
                          </span>
                        ) : "—"}
                      </td>
                      <td className="amount-cell">{formatRupees(row.transaction.amount_paise)}</td>
                      <td>
                        {typeof row.overall_confidence === "number"
                          ? `${Math.round(row.overall_confidence * 100)}%`
                          : "—"}
                      </td>
                      <td>
                        <div className="review-cell">
                          {row.errors.length ? (
                            <span className="row-error" title={row.errors.join(" ")}>
                              {row.errors.join(" ")}
                            </span>
                          ) : getReviewFields(row).length ? (
                            <span className="row-review" title={getReviewFields(row).join(", ")}>
                              Review: {getReviewFields(row).join(", ")}
                            </span>
                          ) : (
                            <span className="row-ready"><Check size={14} />Ready</span>
                          )}
                          {method === "csv" && (
                            <button
                              type="button"
                              className="table-edit"
                              onClick={() =>
                                setEditingCsvRow(
                                  editingCsvRow === row.row_number ? null : row.row_number,
                                )
                              }
                            >
                              {editingCsvRow === row.row_number ? "Done" : "Edit"}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                    {method === "csv" && editingCsvRow === row.row_number && (
                      <tr className="csv-row-editor">
                        <td colSpan={11}>
                          <div>
                            <strong>Correct this imported record before saving</strong>
                            <ExtractionFieldGrid
                              row={row}
                              onFieldChange={(field, value) =>
                                updateExtractedField(row.row_number, field, value)
                              }
                            />
                          </div>
                        </td>
                      </tr>
                    )}
                    {row.duplicate_check_stale && (
                      <tr className="duplicate-detail-row">
                        <td colSpan={11}>
                          <div className="duplicate-warning">
                            <strong>Duplicate check required</strong>
                            <span>Recheck duplicates before saving this row.</span>
                          </div>
                        </td>
                      </tr>
                    )}
                    {row.duplicate_matches?.length > 0 && (
                      <tr className="duplicate-detail-row">
                        <td colSpan={11}>
                          <div className="duplicate-warning">
                            <div>
                              <strong>Possible duplicate transaction</strong>
                              <span>Review the match and choose how to resolve this record.</span>
                              <span>Match scores are heuristic, not probabilities.</span>
                            </div>
                            <div className="duplicate-matches">
                              {row.duplicate_matches.map((match, index) => (
                                <div
                                  className="duplicate-match"
                                  key={`${match.id ?? `row-${match.row_number}`}-${index}`}
                                >
                                  <div>
                                    <strong>
                                      {match.merchant || match.description || "Transaction"}
                                    </strong>
                                    <span>
                                      {match.row_number
                                        ? `${match.source.toLowerCase()} import row #${match.row_number}`
                                        : `Existing ${match.source.toLowerCase()} transaction`}
                                      {" · "}{displayDate(match.transaction_date)}
                                      {" · "}{formatRupees(match.amount_paise)}
                                    </span>
                                    <span>{match.reasons.join(" · ")}</span>
                                  </div>
                                  <span className="duplicate-score">
                                    {Math.round(match.match_score * 100)}% match
                                  </span>
                                </div>
                              ))}
                            </div>
                            <div className="duplicate-actions">
                              <label>
                                <input
                                  type="radio"
                                  name={`duplicate-${row.row_number}`}
                                  checked={row.duplicate_resolution === "skip"}
                                  onChange={() => updateDuplicateResolution(row.row_number, "skip")}
                                />
                                Skip this transaction
                              </label>
                              <label>
                                <input
                                  type="radio"
                                  name={`duplicate-${row.row_number}`}
                                  checked={row.duplicate_resolution === "keep"}
                                  onChange={() => updateDuplicateResolution(row.row_number, "keep")}
                                />
                                Keep as separate transaction
                              </label>
                              {row.duplicate_resolution === "keep" && (
                                <span className="duplicate-kept">
                                  This transaction will be saved and flagged as a duplicate.
                                </span>
                              )}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="history-card" aria-labelledby="history-heading">
        <div className="history-header">
          <div className="section-heading">
            <div className="section-icon history-icon">
              <Clock3 size={18} />
            </div>
            <div>
              <h2 id="history-heading">Import history</h2>
              <p>Recent transaction intake activity across all sources.</p>
            </div>
          </div>
          <button
            type="button"
            className="icon-action"
            onClick={refreshHistory}
            aria-label="Refresh import history"
            disabled={historyLoading}
          >
            <RefreshCw size={16} className={historyLoading ? "spin" : ""} />
          </button>
        </div>
        {historyError && <div className="history-error" role="alert">{historyError}</div>}
        {historyLoading ? (
          <div className="history-empty">Loading import history…</div>
        ) : importHistory.length === 0 ? (
          <div className="history-empty">
            <div className="empty-history-icon"><FileUp size={19} /></div>
            <strong>No imports yet</strong>
            <span>CSV uploads, manual entries, and messages will appear here.</span>
          </div>
        ) : (
          <div className="history-table-wrap">
            <table className="history-table">
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Imported</th>
                  <th>Records</th>
                  <th>Successful</th>
                  <th>Rejected</th>
                </tr>
              </thead>
              <tbody>
                {importHistory.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <span className="history-source-icon">
                        {item.source === "message" ? <MessageSquareText size={15} /> : item.source === "manual" ? <Plus size={15} /> : <FileUp size={15} />}
                      </span>
                      <span className="history-source-name">
                        {sourceLabel(item.source)}
                        {item.filename && <small>{item.filename}</small>}
                      </span>
                    </td>
                    <td>{displayDate(item.created_at)}</td>
                    <td>{item.total_count}</td>
                    <td><span className="history-success">{item.successful_count}</span></td>
                    <td><span className={item.rejected_count ? "history-rejected" : "history-neutral"}>{item.rejected_count}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
