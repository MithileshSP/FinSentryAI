import { useEffect, useState } from "react";
import {
  Check,
  CheckCheck,
  Clock3,
  Filter,
  RefreshCw,
  ShieldAlert,
  X,
} from "lucide-react";
import {
  bulkApproveTransactionReviews,
  getTransactionReviews,
  getTransactionReviewSummary,
  updateTransactionReview,
} from "../services/api";
import { TRANSACTION_TYPES, transactionTypeLabel } from "../utils/transactionTypes";
import "./Review.css";

const EMPTY_SUMMARY = {
  pending_count: 0,
  approved_count: 0,
  rejected_count: 0,
  corrected_count: 0,
  low_confidence_count: 0,
};

function dateInputValue(value) {
  const date = String(value ?? "").match(/^(\d{4}-\d{2}-\d{2})/);
  return date?.[1] || "";
}

function dateLabel(value) {
  if (!value) return "Date not set";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date not set"
    : date.toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
      });
}

function sourceLabel(source) {
  return {
    csv: "CSV import",
    message: "Bank message",
    manual: "Manual entry",
  }[source] || source;
}

function errorText(error, fallback) {
  const detail = error.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item?.msg)
      .filter((message) => typeof message === "string");
    if (messages.length) return messages.join("; ");
  }
  return fallback;
}

function makeDrafts(items) {
  return Object.fromEntries(items.map((item) => [
    item.id,
    {
      merchant: item.transaction.merchant || "",
      amount: (item.transaction.amount_paise / 100).toFixed(2),
      category: item.transaction.category || "Other",
      transaction_date: dateInputValue(item.transaction.transaction_date),
      transaction_type: item.transaction.transaction_type || "REGULAR_EXPENSE",
    },
  ]));
}

function loadReviewData(status, lowConfidence) {
  return Promise.all([
    getTransactionReviews({ status, lowConfidence }),
    getTransactionReviewSummary(),
  ]);
}

export default function Review() {
  const [items, setItems] = useState([]);
  const [drafts, setDrafts] = useState({});
  const [summary, setSummary] = useState(EMPTY_SUMMARY);
  const [status, setStatus] = useState("pending");
  const [lowConfidence, setLowConfidence] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [workingId, setWorkingId] = useState(null);
  const [bulkWorking, setBulkWorking] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    loadReviewData(status, lowConfidence)
      .then(([nextItems, nextSummary]) => {
        if (!active) return;
        setItems(nextItems);
        setDrafts(makeDrafts(nextItems));
        setSummary(nextSummary);
        setSelectedIds([]);
      })
      .catch((requestError) => {
        if (active) {
          setError(errorText(
            requestError,
            "The review inbox could not be loaded. Check that the backend is running and retry.",
          ));
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [status, lowConfidence]);

  async function refreshInbox() {
    setRefreshing(true);
    setError("");
    try {
      const [nextItems, nextSummary] = await loadReviewData(status, lowConfidence);
      setItems(nextItems);
      setDrafts(makeDrafts(nextItems));
      setSummary(nextSummary);
      setSelectedIds([]);
    } catch (requestError) {
      setError(errorText(requestError, "The review inbox could not be refreshed."));
    } finally {
      setRefreshing(false);
    }
  }

  function updateDraft(reviewId, field, value) {
    setDrafts((current) => ({
      ...current,
      [reviewId]: { ...current[reviewId], [field]: value },
    }));
  }

  function toggleSelected(reviewId) {
    setSelectedIds((current) =>
      current.includes(reviewId)
        ? current.filter((id) => id !== reviewId)
        : [...current, reviewId],
    );
  }

  function selectVisiblePending() {
    const visibleIds = items
      .filter((item) => item.status === "pending")
      .map((item) => item.id);
    setSelectedIds((current) =>
      visibleIds.every((id) => current.includes(id))
        ? current.filter((id) => !visibleIds.includes(id))
        : [...new Set([...current, ...visibleIds])],
    );
  }

  async function decideItem(item, nextStatus) {
    setWorkingId(item.id);
    setError("");
    setNotice("");
    try {
      const payload = { status: nextStatus };
      if (nextStatus === "approved") {
        const draft = drafts[item.id];
        const amount = Number(draft.amount);
        if (!Number.isFinite(amount) || amount <= 0) {
          setError("Enter an amount greater than zero before approving.");
          return;
        }
        if (!draft.transaction_date) {
          setError("Choose a transaction date before approving.");
          return;
        }
        payload.merchant = draft.merchant.trim() || null;
        payload.amount_paise = Math.round(amount * 100);
        payload.category = draft.category.trim() || "Other";
        payload.transaction_date = `${draft.transaction_date}T12:00:00`;
        payload.transaction_type = draft.transaction_type;
      }

      await updateTransactionReview(item.id, payload);
      setNotice(nextStatus === "approved" ? "Transaction approved." : "Transaction rejected.");
      await refreshInbox();
    } catch (requestError) {
      setError(errorText(requestError, "The review decision could not be saved."));
    } finally {
      setWorkingId(null);
    }
  }

  async function bulkApprove() {
    if (!selectedIds.length) return;
    setBulkWorking(true);
    setError("");
    setNotice("");
    try {
      const result = await bulkApproveTransactionReviews(selectedIds);
      setNotice(`${result.approved_count} transaction${result.approved_count === 1 ? "" : "s"} approved.`);
      await refreshInbox();
    } catch (requestError) {
      setError(errorText(requestError, "Selected transactions could not be approved."));
    } finally {
      setBulkWorking(false);
    }
  }

  const allVisiblePendingSelected = items.some((item) => item.status === "pending") &&
    items.filter((item) => item.status === "pending").every((item) => selectedIds.includes(item.id));

  return (
    <div className="page review-page">
      <header className="review-page-heading">
        <div>
          <div className="eyebrow">TRANSACTION QUALITY</div>
          <h1>Review inbox</h1>
          <p>Unreviewed imports stay out of transaction reports until approved.</p>
        </div>
        <button
          type="button"
          className="review-refresh"
          onClick={refreshInbox}
          disabled={refreshing}
          aria-label="Refresh review inbox"
        >
          <RefreshCw size={16} className={refreshing ? "review-spin" : ""} />
          Refresh
        </button>
      </header>

      <div className="review-summary-grid" aria-label="Review status summary">
        <div className="review-summary-card summary-pending">
          <span>Unreviewed</span>
          <strong>{summary.pending_count}</strong>
        </div>
        <div className="review-summary-card summary-low">
          <span>Low confidence</span>
          <strong>{summary.low_confidence_count}</strong>
        </div>
        <div className="review-summary-card summary-corrected">
          <span>Corrected</span>
          <strong>{summary.corrected_count}</strong>
        </div>
        <div className="review-summary-card summary-rejected">
          <span>Rejected</span>
          <strong>{summary.rejected_count}</strong>
        </div>
      </div>

      <section className="review-inbox-card" aria-labelledby="review-list-heading">
        <div className="review-toolbar">
          <div>
            <h2 id="review-list-heading">Transactions to review</h2>
            <p>{items.length} {items.length === 1 ? "record" : "records"} shown</p>
          </div>
          <div className="review-filters">
            <label>
              <span className="sr-only">Review status</span>
              <select value={status} onChange={(event) => setStatus(event.target.value)}>
                <option value="pending">Unreviewed</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
                <option value="all">All statuses</option>
              </select>
            </label>
            <label className="low-confidence-filter">
              <input
                type="checkbox"
                checked={lowConfidence}
                onChange={(event) => setLowConfidence(event.target.checked)}
              />
              <Filter size={14} />
              Low confidence
            </label>
          </div>
        </div>

        {error && <div className="review-feedback review-error" role="alert">{error}</div>}
        {notice && <div className="review-feedback review-success" role="status">{notice}</div>}

        {items.some((item) => item.status === "pending") && (
          <div className="bulk-review-bar">
            <label>
              <input
                type="checkbox"
                checked={allVisiblePendingSelected}
                onChange={selectVisiblePending}
                aria-label="Select all visible unreviewed transactions"
              />
              Select visible unreviewed
            </label>
            <button
              type="button"
              className="button button-primary"
              disabled={!selectedIds.length || bulkWorking}
              onClick={bulkApprove}
            >
              <CheckCheck size={15} />
              {bulkWorking ? "Approving…" : `Approve selected (${selectedIds.length})`}
            </button>
          </div>
        )}

        {loading ? (
          <div className="review-empty">Loading review records…</div>
        ) : !items.length ? (
          <div className="review-empty">
            <ShieldAlert size={22} />
            <strong>Nothing to review</strong>
            <span>New CSV and bank-message imports will appear here.</span>
          </div>
        ) : (
          <div className="review-list">
            {items.map((item) => {
              const draft = drafts[item.id] || {};
              const isWorking = workingId === item.id;
              return (
                <article className="review-item" key={item.id}>
                  <div className="review-item-top">
                    <div className="review-item-identity">
                      {item.status === "pending" && (
                        <input
                          type="checkbox"
                          checked={selectedIds.includes(item.id)}
                          onChange={() => toggleSelected(item.id)}
                          aria-label={`Select transaction ${item.transaction.description}`}
                        />
                      )}
                      <div>
                        <strong>{item.transaction.description}</strong>
                        <span>
                          {sourceLabel(item.source_type)}
                          {" · "}{dateLabel(item.transaction.transaction_date)}
                        </span>
                      </div>
                    </div>
                    <div className="review-item-badges">
                      <span className={`review-status-badge status-${item.status}`}>
                        {item.status}
                      </span>
                      {item.corrected && <span className="corrected-badge">Corrected</span>}
                      <span className={`confidence-badge ${item.confidence !== null && item.confidence < 0.8 ? "confidence-low" : ""}`}>
                        {item.confidence === null
                          ? "Confidence unavailable"
                          : `${Math.round(item.confidence * 100)}% confidence`}
                      </span>
                      <span className="classification-badge">
                        {transactionTypeLabel(item.transaction.transaction_type)}
                        {item.transaction.classification_confidence === null
                          || item.transaction.classification_confidence === undefined
                          ? ""
                          : ` · ${Math.round(item.transaction.classification_confidence * 100)}%`}
                      </span>
                    </div>
                  </div>

                  <div className="review-edit-grid">
                    <label>
                      <span>Merchant</span>
                      <input
                        type="text"
                        value={draft.merchant || ""}
                        disabled={item.status !== "pending" || isWorking}
                        onChange={(event) => updateDraft(item.id, "merchant", event.target.value)}
                      />
                    </label>
                    <label>
                      <span>Amount (₹)</span>
                      <input
                        type="number"
                        min="0.01"
                        step="0.01"
                        value={draft.amount || ""}
                        disabled={item.status !== "pending" || isWorking}
                        onChange={(event) => updateDraft(item.id, "amount", event.target.value)}
                      />
                    </label>
                    <label>
                      <span>Category</span>
                      <input
                        type="text"
                        value={draft.category || ""}
                        disabled={item.status !== "pending" || isWorking}
                        onChange={(event) => updateDraft(item.id, "category", event.target.value)}
                      />
                    </label>
                    <label>
                      <span>Date</span>
                      <input
                        type="date"
                        value={draft.transaction_date || ""}
                        disabled={item.status !== "pending" || isWorking}
                        onChange={(event) => updateDraft(item.id, "transaction_date", event.target.value)}
                      />
                    </label>
                    <label>
                      <span>Transaction type</span>
                      <select
                        value={draft.transaction_type || "REGULAR_EXPENSE"}
                        disabled={item.status !== "pending" || isWorking}
                        onChange={(event) => updateDraft(item.id, "transaction_type", event.target.value)}
                      >
                        {TRANSACTION_TYPES.map(({ value, label }) => (
                          <option key={value} value={value}>{label}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                  {item.transaction.classification_reason && (
                    <p className="classification-reason">
                      Classification: {item.transaction.classification_reason}
                    </p>
                  )}

                  <details className="review-original-source">
                    <summary>
                      <Clock3 size={14} />
                      Original imported source
                    </summary>
                    <pre>{item.original_source || "No original source was retained."}</pre>
                  </details>

                  {item.status === "pending" && (
                    <div className="review-item-actions">
                      <button
                        type="button"
                        className="button button-reject"
                        disabled={isWorking}
                        onClick={() => decideItem(item, "rejected")}
                      >
                        <X size={15} />
                        Reject
                      </button>
                      <button
                        type="button"
                        className="button button-approve"
                        disabled={isWorking}
                        onClick={() => decideItem(item, "approved")}
                      >
                        <Check size={15} />
                        {isWorking ? "Saving…" : "Approve"}
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
