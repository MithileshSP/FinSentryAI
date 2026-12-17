import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  CircleHelp,
  Gauge,
  PiggyBank,
  Repeat2,
  Save,
  Wallet,
} from "lucide-react";
import {
  getRecurringPayments,
  getTransactionSpendingPlan,
  saveTransactionSpendingPlan,
} from "../services/api";
import { formatRupees } from "../utils/transactionIntake";
import "./Budgets.css";

function toInputRupees(amountPaise) {
  return amountPaise === null || amountPaise === undefined
    ? ""
    : (amountPaise / 100).toFixed(2);
}

function toPaise(value) {
  return Math.round(Number(value) * 100);
}

function incomeSourceLabel(plan) {
  if (plan.income_source === "configured") return "Using your monthly income plan";
  if (plan.income_source === "historical_average") {
    return `Average of ${plan.income_months_used} recent completed month${plan.income_months_used === 1 ? "" : "s"}`;
  }
  return "Monthly income has not been configured";
}

function formatDueDate(value) {
  const date = new Date(`${String(value).slice(0, 10)}T12:00:00`);
  return Number.isNaN(date.getTime())
    ? "Date unavailable"
    : date.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

export default function Budgets() {
  const [plan, setPlan] = useState(null);
  const [recurring, setRecurring] = useState(null);
  const [incomeInput, setIncomeInput] = useState("");
  const [savingsInput, setSavingsInput] = useState("0.00");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([getTransactionSpendingPlan(), getRecurringPayments()])
      .then(([result, recurringResult]) => {
        if (!active) return;
        setPlan(result);
        setRecurring(recurringResult);
        setIncomeInput(toInputRupees(result.configured_monthly_income_paise));
        setSavingsInput(toInputRupees(result.planned_savings_paise));
      })
      .catch((requestError) => {
        if (active) {
          setError(
            requestError.response?.data?.detail ||
              "Your spending plan could not be loaded. Check the backend connection, then reload.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setNotice("");

    const monthlyIncome = incomeInput.trim() === "" ? null : toPaise(incomeInput);
    const plannedSavings = savingsInput.trim() === "" ? 0 : toPaise(savingsInput);
    if (
      (monthlyIncome !== null && (!Number.isFinite(monthlyIncome) || monthlyIncome < 0))
      || !Number.isFinite(plannedSavings)
      || plannedSavings < 0
    ) {
      setError("Enter valid non-negative rupee amounts.");
      return;
    }

    setSaving(true);
    try {
      const updatedPlan = await saveTransactionSpendingPlan({
        monthly_available_income_paise: monthlyIncome,
        planned_savings_paise: plannedSavings,
      });
      setPlan(updatedPlan);
      setNotice("Your monthly spending plan has been saved.");
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Your spending plan could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  }

  const safeToSpend = plan?.safe_to_spend_paise;
  const isOverPlan = safeToSpend !== null && safeToSpend < 0;
  const consumption = plan?.budget_consumption_percent;
  const progressWidth = consumption === null || consumption === undefined
    ? 0
    : Math.min(Math.max(consumption, 0), 100);
  const recurringPayments = recurring?.recurring_payments || [];

  return (
    <div className="page spending-plan-page">
      <header className="spending-plan-heading">
        <div>
          <div className="eyebrow">ILLUSTRATIVE MONTHLY SPENDING PLAN</div>
          <h1>Spending pace &amp; safe to spend</h1>
          <p>Plan the rest of {plan?.month_label || "this month"} using your income, spending, and upcoming payments.</p>
        </div>
        <span className="spending-plan-period">
          <CalendarClock size={16} />
          {plan?.remaining_days_in_month ?? "—"} days left, including today
        </span>
      </header>

      <div className="spending-plan-disclaimer" role="note">
        <CircleHelp size={17} />
        <p>
          This is an estimate based on recorded transactions and your plan—not
          your live bank balance or a guarantee of available funds.
        </p>
      </div>

      {error && <div className="spending-plan-feedback error" role="alert">{error}</div>}
      {notice && <div className="spending-plan-feedback success" role="status">{notice}</div>}

      {loading ? (
        <div className="spending-plan-loading">Loading your spending plan…</div>
      ) : plan ? (
        <>
          {plan.warning && (
            <div className={`spending-plan-warning ${plan.unsustainable_pace ? "pace-warning" : ""}`} role="status">
              <AlertTriangle size={17} />
              <span>{plan.warning}</span>
            </div>
          )}

          <section className={`safe-spend-card ${isOverPlan ? "over-plan" : ""}`}>
            <div className="safe-spend-copy">
              <span>{safeToSpend === null ? "Available to spend" : isOverPlan ? "Over planned amount" : "Available to spend"}</span>
              <strong>
                {safeToSpend === null
                  ? "Set monthly income"
                  : formatRupees(Math.abs(safeToSpend))}
              </strong>
              <small>
                {safeToSpend === null
                  ? "Enter an income plan or add recorded income history."
                  : isOverPlan
                    ? "Your recorded spending is above the planned amount."
                    : `Illustrative estimate for the remaining ${plan.remaining_days_in_month} days`}
              </small>
            </div>
            <div className="safe-spend-icon"><Wallet size={23} /></div>
          </section>

          <div className="spending-plan-grid">
            <section className="spending-plan-panel" aria-labelledby="plan-input-heading">
              <div className="spending-plan-panel-heading">
                <span className="plan-panel-icon"><PiggyBank size={18} /></span>
                <div>
                  <h2 id="plan-input-heading">Your monthly plan</h2>
                  <p>Set your expected income and savings target.</p>
                </div>
              </div>

              <form className="spending-plan-form" onSubmit={handleSubmit}>
                <label>
                  <span>Monthly available income</span>
                  <div className="rupee-input">
                    <span>₹</span>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={incomeInput}
                      onChange={(event) => setIncomeInput(event.target.value)}
                      placeholder={plan.historical_monthly_income_paise === null
                        ? "Enter expected monthly income"
                        : `Auto estimate: ${formatRupees(plan.historical_monthly_income_paise)}`}
                      aria-describedby="income-source"
                    />
                  </div>
                  <small id="income-source">
                    {incomeInput.trim() === ""
                      ? plan.historical_monthly_income_paise === null
                        ? "No automatic income estimate is available. Enter an amount to calculate safe-to-spend."
                        : `Leave blank to use the automatic estimate. ${incomeSourceLabel(plan)}.`
                      : "Your entered amount is used as the monthly available income."}
                  </small>
                </label>

                <label>
                  <span>Planned savings this month</span>
                  <div className="rupee-input">
                    <span>₹</span>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={savingsInput}
                      onChange={(event) => setSavingsInput(event.target.value)}
                    />
                  </div>
                  <small>This amount is reserved before calculating discretionary spending.</small>
                </label>

                <button className="button button-primary spending-plan-save" type="submit" disabled={saving}>
                  <Save size={16} />
                  {saving ? "Saving…" : "Save plan"}
                </button>
              </form>

              <div className="spending-plan-breakdown">
                <div><span>Monthly available income</span><strong>{plan.monthly_available_income_paise === null ? "Not set" : formatRupees(plan.monthly_available_income_paise)}</strong></div>
                <div><span>Recorded expenses this month</span><strong>− {formatRupees(plan.recorded_expenses_paise)}</strong></div>
                <div><span>Upcoming commitments</span><strong>− {formatRupees(plan.upcoming_commitments_paise)}</strong></div>
                <div><span>Planned savings</span><strong>− {formatRupees(plan.planned_savings_paise)}</strong></div>
                <div className="breakdown-total"><span>Remaining discretionary amount</span><strong>{plan.safe_to_spend_paise === null ? "Not available" : formatRupees(plan.safe_to_spend_paise)}</strong></div>
              </div>
              <p className="plan-formula">
                Available income − recorded expenses − upcoming commitments − planned savings
              </p>
            </section>

            <section className="spending-plan-panel pace-panel" aria-labelledby="pace-heading">
              <div className="spending-plan-panel-heading">
                <span className="plan-panel-icon pace-icon"><Gauge size={18} /></span>
                <div>
                  <h2 id="pace-heading">Spending pace</h2>
                  <p>Compares recorded expenses with your discretionary budget.</p>
                </div>
              </div>

              <div className="pace-allowance">
                <span>Remaining daily allowance</span>
                <strong>
                  {plan.remaining_daily_allowance_paise === null
                    ? "Set income to calculate"
                    : plan.safe_to_spend_paise < 0
                      ? "₹0.00"
                      : formatRupees(plan.remaining_daily_allowance_paise)}
                </strong>
                <small>Safe-to-spend amount divided across the remaining days.</small>
              </div>

              <div className="consumption-block">
                <div className="consumption-heading">
                  <span>Budget consumed</span>
                  <strong>{consumption === null ? "—" : `${consumption.toFixed(1)}%`}</strong>
                </div>
                <div
                  className="consumption-track"
                  role="progressbar"
                  aria-label="Discretionary budget consumed"
                  aria-valuenow={consumption ?? 0}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <span className={plan.unsustainable_pace ? "unsustainable" : ""} style={{ width: `${progressWidth}%` }} />
                </div>
                <small>
                  {plan.discretionary_budget_paise === null
                    ? "Configure income to calculate budget consumption."
                    : `Recorded against ${formatRupees(plan.discretionary_budget_paise)} available after savings and commitments.`}
                </small>
              </div>

              <div className="pace-projection">
                <span>Projected month-end spending</span>
                <strong>{formatRupees(plan.projected_month_end_spending_paise)}</strong>
                <small>Based on your average recorded spend per elapsed day.</small>
              </div>
              {plan.unsustainable_pace && (
                <div className="pace-alert">
                  <AlertTriangle size={15} />
                  Your current spending pace may exceed your planned discretionary budget.
                </div>
              )}
            </section>
          </div>

          <section className="spending-plan-panel upcoming-panel" aria-labelledby="commitments-heading">
            <div className="spending-plan-panel-heading">
              <span className="plan-panel-icon commitments-icon"><CalendarClock size={18} /></span>
              <div>
                <h2 id="commitments-heading">Upcoming recurring payments</h2>
                <p>Estimated from recurring classifications and repeated payment history.</p>
              </div>
              <strong className="commitments-total">{formatRupees(plan.upcoming_commitments_paise)}</strong>
            </div>
            {plan.upcoming_commitments.length ? (
              <div className="commitment-list">
                {plan.upcoming_commitments.map((commitment) => (
                  <div className="commitment-row" key={`${commitment.merchant}-${commitment.due_date}-${commitment.amount_paise}`}>
                    <span className="commitment-dot" />
                    <strong>{commitment.merchant}</strong>
                    <span>{commitment.recurrence} · due {formatDueDate(commitment.due_date)}</span>
                    <b>{formatRupees(commitment.amount_paise)}</b>
                  </div>
                ))}
              </div>
            ) : (
              <p className="commitment-empty">
                No upcoming recurring payments were identified in approved transaction history.
              </p>
            )}
          </section>

          <section className="spending-plan-panel recurring-intelligence-panel" aria-labelledby="recurring-heading">
            <div className="spending-plan-panel-heading">
              <span className="plan-panel-icon recurring-icon"><Repeat2 size={18} /></span>
              <div>
                <h2 id="recurring-heading">Recurring payment intelligence</h2>
                <p>Repeated payments, estimated dates, and changes in their amounts.</p>
              </div>
              <span className="recurring-summary-count">
                {recurring?.recurring_count ?? 0} detected
              </span>
            </div>

            {recurringPayments.length ? (
              <>
                <div className="recurring-alert-summary">
                  <span>{recurring.amount_increase_count} amount increase{recurring.amount_increase_count === 1 ? "" : "s"}</span>
                  <span>{recurring.possibly_forgotten_count} potentially forgotten subscriptions</span>
                </div>
                <div className="recurring-payment-list">
                  {recurringPayments.map((payment) => (
                    <article
                      className="recurring-payment-row"
                      key={`${payment.merchant}-${payment.last_paid_on}`}
                    >
                      <span className="recurring-payment-icon"><Repeat2 size={15} /></span>
                      <div className="recurring-payment-main">
                        <strong>{payment.merchant}</strong>
                        <span>
                          {payment.category || "Uncategorised"}
                          {" · "}{payment.recurrence}
                          {" · "}{payment.transaction_count} recorded payment{payment.transaction_count === 1 ? "" : "s"}
                        </span>
                      </div>
                      <div className="recurring-payment-dates">
                        <span>Last paid {formatDueDate(payment.last_paid_on)}</span>
                        <strong>Next est. {formatDueDate(payment.next_payment_date)}</strong>
                        <small>{Math.round(payment.confidence * 100)}% pattern confidence</small>
                      </div>
                      <div className="recurring-payment-amount">
                        <strong>{formatRupees(payment.latest_amount_paise)}</strong>
                        {payment.amount_changed && (
                          <span className={payment.amount_increased ? "amount-increase" : "amount-decrease"}>
                            {payment.amount_increased ? "↑" : "↓"}
                            {" "}{formatRupees(Math.abs(payment.amount_change_paise))}
                            {payment.amount_change_percent !== null && (
                              <>
                                {" "}({payment.amount_change_percent > 0 ? "+" : ""}
                                {payment.amount_change_percent}%)
                              </>
                            )}
                          </span>
                        )}
                      </div>
                      <div className="recurring-payment-status">
                        {payment.possibly_forgotten && (
                          <span className="recurring-status forgotten">
                            {payment.is_subscription ? "Possibly forgotten" : "Possibly missed"}
                          </span>
                        )}
                        {payment.amount_increased && (
                          <span className="recurring-status increased">Price increased</span>
                        )}
                        {!payment.possibly_forgotten && !payment.amount_increased && (
                          <span className="recurring-status active">On pattern</span>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              </>
            ) : (
              <p className="commitment-empty">
                No recurring payment patterns were detected yet. Repeated, approved
                transactions help identify payment cadence and amount changes.
              </p>
            )}
            <p className="recurring-method-note">
              Estimates use approved transactions. “Possibly forgotten” means a
              subscription payment estimate has passed; it does not confirm
              cancellation. Other overdue recurring bills are marked “Possibly missed.”
            </p>
          </section>

          <p className="spending-plan-method">
            Income defaults to the average of up to three completed months with recorded income. Recurring
            payments are forecasts from approved transactions and may miss bills not yet recorded or classified.
          </p>
        </>
      ) : null}
    </div>
  );
}
