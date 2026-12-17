import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  Lightbulb,
  RefreshCw,
  Store,
  WalletCards,
} from "lucide-react";
import { getTransactionDashboard } from "../services/api";
import { formatRupees } from "../utils/transactionIntake";
import { transactionTypeLabel } from "../utils/transactionTypes";
import "./Dashboard.css";

const EMPTY_DASHBOARD = {
  total_income_paise: 0,
  total_expenses_paise: 0,
  net_savings_paise: 0,
  current_month_spending_paise: 0,
  previous_month_spending_paise: 0,
  spending_change_percent: null,
  current_month_label: "",
  previous_month_label: "",
  category_spending: [],
  top_merchants: [],
  daily_spending: [],
  insights: [],
  unusual_spending_insights: [],
  recent_transactions: [],
};

function formatDate(value, options = { day: "numeric", month: "short" }) {
  if (!value) return "Date unavailable";
  const date = new Date(`${String(value).slice(0, 10)}T12:00:00`);
  return Number.isNaN(date.getTime())
    ? "Date unavailable"
    : date.toLocaleDateString("en-IN", options);
}

function comparisonLabel(change) {
  if (change === null || change === undefined) {
    return "No previous-month spending to compare";
  }
  if (change === 0) return "Unchanged from last month";
  return `${change > 0 ? "+" : ""}${change.toFixed(1)}% vs last month`;
}

export default function Dashboard() {
  const [dashboard, setDashboard] = useState(EMPTY_DASHBOARD);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getTransactionDashboard()
      .then((result) => {
        if (active) setDashboard(result);
      })
      .catch(() => {
        if (active) {
          setError("Your financial overview could not be loaded. Check the backend connection, then reload.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const largestDailySpend = Math.max(
    1,
    ...dashboard.daily_spending.map((item) => item.spending_paise),
  );
  const spendingChange = dashboard.spending_change_percent;
  const spendingClass = spendingChange > 0
    ? "dashboard-change increase"
    : spendingChange < 0
      ? "dashboard-change decrease"
      : "dashboard-change";

  return (
    <div className="page dashboard-page">
      <header className="dashboard-heading">
        <div>
          <div className="eyebrow">PERSONAL FINANCIAL INTELLIGENCE</div>
          <h1>Financial overview</h1>
          <p>Understand where your money is going and what changed.</p>
        </div>
        <div className="dashboard-period">
          <WalletCards size={16} />
          {dashboard.current_month_label || "This month"}
        </div>
      </header>

      {error && <div className="dashboard-error" role="alert">{error}</div>}
      {loading ? (
        <div className="dashboard-loading">Loading your financial overview…</div>
      ) : !error ? (
        <>
          <section className="dashboard-metrics" aria-label="Financial totals">
            <article className="dashboard-metric metric-income">
              <span>Total income</span>
              <strong>{formatRupees(dashboard.total_income_paise)}</strong>
              <small>All-time approved and legacy records</small>
            </article>
            <article className="dashboard-metric metric-expenses">
              <span>Total expenses</span>
              <strong>{formatRupees(dashboard.total_expenses_paise)}</strong>
              <small>Transfers and refunds excluded</small>
            </article>
            <article className="dashboard-metric metric-savings">
              <span>Net savings</span>
              <strong>{formatRupees(dashboard.net_savings_paise)}</strong>
              <small>Income less expenses after refunds</small>
            </article>
            <article className="dashboard-metric metric-current-spend">
              <span>Current month spending</span>
              <strong>{formatRupees(dashboard.current_month_spending_paise)}</strong>
              <small>After refunds · {dashboard.current_month_label}</small>
            </article>
          </section>

          <section className="dashboard-insights" aria-labelledby="insights-heading">
            <div className="dashboard-section-heading">
              <div className="dashboard-section-icon insight-icon">
                <Lightbulb size={17} />
              </div>
              <div>
                <h2 id="insights-heading">Your spending insights</h2>
                <p>Observations from approved transaction history</p>
              </div>
            </div>
            <div className="insight-list">
              {dashboard.insights.map((insight, index) => (
                <article className="insight-item" key={`${insight.kind}-${index}`}>
                  <span className={`insight-marker insight-${insight.kind}`}>
                    <Lightbulb size={14} />
                  </span>
                  <p>{insight.message}</p>
                </article>
              ))}
            </div>
          </section>

          <section className="dashboard-insights unusual-insights" aria-labelledby="unusual-insights-heading">
            <div className="dashboard-section-heading">
              <div className="dashboard-section-icon unusual-insight-icon">
                <AlertTriangle size={17} />
              </div>
              <div>
                <h2 id="unusual-insights-heading">Unusual vs. your history</h2>
                <p>Personal spending patterns—not fraud alerts.</p>
              </div>
            </div>
            {dashboard.unusual_spending_insights.length ? (
              <div className="insight-list">
                {dashboard.unusual_spending_insights.map((insight, index) => (
                  <article
                    className="insight-item unusual-insight-item"
                    key={`${insight.kind}-${insight.category}-${index}`}
                  >
                    <span className={`insight-marker pattern-marker pattern-${insight.kind}`}>
                      <AlertTriangle size={14} />
                    </span>
                    <p>{insight.message}</p>
                  </article>
                ))}
              </div>
            ) : (
              <p className="dashboard-empty">
                No unusual patterns identified from the available history yet.
                These observations are separate from fraud detection.
              </p>
            )}
          </section>

          <div className="dashboard-grid">
            <section className="dashboard-panel category-panel" aria-labelledby="category-heading">
              <div className="dashboard-section-heading">
                <div>
                  <h2 id="category-heading">Expenses by category</h2>
                  <p>{dashboard.current_month_label} · before refunds</p>
                </div>
              </div>
              {dashboard.category_spending.length ? (
                <div className="category-list">
                  {dashboard.category_spending.map((item) => (
                    <div className="category-row" key={item.category}>
                      <div className="category-row-heading">
                        <span>{item.category}</span>
                        <strong>{formatRupees(item.amount_paise)}</strong>
                      </div>
                      <div
                        className="category-track"
                        role="progressbar"
                        aria-label={`${item.category} share of expenses`}
                        aria-valuenow={item.share_percent}
                        aria-valuemin={0}
                        aria-valuemax={100}
                      >
                        <span style={{ width: `${item.share_percent}%` }} />
                      </div>
                      <small>{item.share_percent}% of recorded expenses</small>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="dashboard-empty">No approved expenses in this month yet.</p>
              )}
            </section>

            <section className="dashboard-panel merchants-panel" aria-labelledby="merchant-heading">
              <div className="dashboard-section-heading">
                <div className="dashboard-section-icon merchant-icon">
                  <Store size={17} />
                </div>
                <div>
                  <h2 id="merchant-heading">Top merchants</h2>
                  <p>By recorded expenses this month</p>
                </div>
              </div>
              {dashboard.top_merchants.length ? (
                <ol className="merchant-list">
                  {dashboard.top_merchants.map((merchant, index) => (
                    <li key={`${merchant.merchant}-${index}`}>
                      <span className="merchant-rank">{index + 1}</span>
                      <span className="merchant-name">{merchant.merchant}</span>
                      <span className="merchant-total">{formatRupees(merchant.amount_paise)}</span>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="dashboard-empty">Merchant totals will appear after expenses are approved.</p>
              )}
            </section>
          </div>

          <section className="dashboard-panel trend-panel" aria-labelledby="trend-heading">
            <div className="dashboard-section-heading">
              <div>
                <h2 id="trend-heading">Daily spending trend</h2>
                <p>{dashboard.current_month_label} · expenses before refunds</p>
              </div>
              <span className="trend-caption">
                <span /> Daily expenses
              </span>
            </div>
            <div className="daily-spending-chart" role="img" aria-label={`Daily recorded expenses for ${dashboard.current_month_label}`}>
              {dashboard.daily_spending.map((item, index) => {
                const barHeight = item.spending_paise
                  ? Math.max(4, item.spending_paise / largestDailySpend * 100)
                  : 0;
                const day = new Date(`${item.day}T12:00:00`).getDate();
                return (
                  <div
                    className="daily-spending-column"
                    key={item.day}
                    title={`${formatDate(item.day, { day: "numeric", month: "short" })}: ${formatRupees(item.spending_paise)}`}
                  >
                    <span className="daily-spending-value">
                      {item.spending_paise ? formatRupees(item.spending_paise) : ""}
                    </span>
                    <div className="daily-spending-track">
                      <span style={{ height: `${barHeight}%` }} />
                    </div>
                    <span className="daily-spending-day">
                      {day === 1 || day % 5 === 0 || index === dashboard.daily_spending.length - 1
                        ? day
                        : ""}
                    </span>
                  </div>
                );
              })}
            </div>
            <div className={spendingClass}>
              <RefreshCw size={13} />
              <span>
                {comparisonLabel(spendingChange)} against {dashboard.previous_month_label}
              </span>
              <strong>{formatRupees(dashboard.previous_month_spending_paise)}</strong>
              <span>last month</span>
            </div>
          </section>

          <section className="dashboard-panel recent-panel" aria-labelledby="recent-heading">
            <div className="dashboard-section-heading">
              <div>
                <h2 id="recent-heading">Recent transactions</h2>
                <p>Approved and legacy records</p>
              </div>
            </div>
            {dashboard.recent_transactions.length ? (
              <div className="recent-transaction-list">
                {dashboard.recent_transactions.map((transaction) => {
                  const direction = transaction.direction.toLowerCase();
                  const isIncome = direction === "income";
                  return (
                    <article className="recent-transaction" key={transaction.id}>
                      <span className={`recent-direction ${isIncome ? "is-income" : "is-expense"}`}>
                        {isIncome ? <ArrowDownLeft size={16} /> : <ArrowUpRight size={16} />}
                      </span>
                      <div className="recent-description">
                        <strong>{transaction.merchant || transaction.description}</strong>
                        <span>
                          {transaction.category || "Other"}
                          {" · "}{transactionTypeLabel(transaction.transaction_type)}
                          {" · "}{formatDate(transaction.transaction_date)}
                        </span>
                      </div>
                      <strong className={`recent-amount ${isIncome ? "is-income" : "is-expense"}`}>
                        {isIncome ? "+" : "−"}{formatRupees(transaction.amount_paise)}
                      </strong>
                    </article>
                  );
                })}
              </div>
            ) : (
              <p className="dashboard-empty">Approved transactions will appear here.</p>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
