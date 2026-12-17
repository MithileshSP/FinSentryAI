import { useEffect, useState } from "react";
import { getTransactionFinancialSummary } from "../services/api";
import { formatRupees } from "../utils/transactionIntake";
import "./Analytics.css";

const EMPTY_SUMMARY = {
  income_paise: 0,
  gross_expense_paise: 0,
  refunds_paise: 0,
  net_spending_paise: 0,
  internal_transfer_paise: 0,
  internal_transfer_count: 0,
  transaction_count: 0,
};

const SUMMARY_CARDS = [
  {
    key: "income_paise",
    label: "Income",
    detail: "Excludes refunds and internal transfers",
    className: "summary-income",
  },
  {
    key: "gross_expense_paise",
    label: "Expenses",
    detail: "Before refunds",
    className: "summary-expense",
  },
  {
    key: "refunds_paise",
    label: "Refunds",
    detail: "Applied against spending",
    className: "summary-refunds",
  },
  {
    key: "net_spending_paise",
    label: "Net spending",
    detail: "Expenses minus refunds",
    className: "summary-net",
  },
];

export default function Analytics() {
  const [summary, setSummary] = useState(EMPTY_SUMMARY);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getTransactionFinancialSummary()
      .then((result) => {
        if (active) setSummary(result);
      })
      .catch(() => {
        if (active) {
          setError("Financial totals could not be loaded. Check the backend connection, then reload this page.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="page analytics-page">
      <div className="eyebrow">TRANSACTION INSIGHTS</div>
      <h1>Analytics</h1>
      <p className="analytics-intro">
        Financial totals use classified transactions, not direction alone.
      </p>

      {error && <div className="analytics-error" role="alert">{error}</div>}
      {loading ? (
        <div className="analytics-loading">Loading classified transaction totals…</div>
      ) : !error ? (
        <>
          <section className="analytics-summary-grid" aria-label="Classified financial totals">
            {SUMMARY_CARDS.map(({ key, label, detail, className }) => (
              <article className={`analytics-summary-card ${className}`} key={key}>
                <span>{label}</span>
                <strong>{formatRupees(summary[key])}</strong>
                <small>{detail}</small>
              </article>
            ))}
          </section>

          <section className="transfer-exclusion-card">
            <div>
              <strong>Internal transfers excluded</strong>
              <span>
                Transfers between your accounts are not counted as income or spending.
              </span>
            </div>
            <div className="transfer-exclusion-total">
              <strong>{formatRupees(summary.internal_transfer_paise)}</strong>
              <span>
                {summary.internal_transfer_count} {summary.internal_transfer_count === 1 ? "transfer" : "transfers"}
              </span>
            </div>
          </section>
          <p className="analytics-summary-note">
            Based on {summary.transaction_count} approved or legacy transactions.
            Unreviewed and rejected imports are excluded.
          </p>
        </>
      ) : null}
    </div>
  );
}
