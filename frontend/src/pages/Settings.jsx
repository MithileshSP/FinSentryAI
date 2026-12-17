import { useEffect, useState } from "react";
import { Plus, Tag, Trash2 } from "lucide-react";
import {
  deleteCategoryRule,
  getCategoryRules,
  getTransactionCategories,
  saveCategoryRule,
} from "../services/api";
import "./Settings.css";

const EMPTY_RULE = {
  rule_type: "merchant",
  match_value: "",
  category: "",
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

export default function Settings() {
  const [categories, setCategories] = useState(DEFAULT_CATEGORIES);
  const [rules, setRules] = useState([]);
  const [form, setForm] = useState(EMPTY_RULE);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function loadCategorySettings() {
    setLoading(true);
    setError("");
    try {
      const [nextCategories, nextRules] = await Promise.all([
        getTransactionCategories(),
        getCategoryRules(),
      ]);
      setCategories(nextCategories);
      setRules(nextRules);
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Category rules could not be loaded. Check that the backend is running and retry.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([getTransactionCategories(), getCategoryRules()])
      .then(([nextCategories, nextRules]) => {
        if (!active) return;
        setCategories(nextCategories);
        setRules(nextRules);
      })
      .catch((requestError) => {
        if (active) {
          setError(
            requestError.response?.data?.detail ||
              "Category rules could not be loaded. Check that the backend is running and retry.",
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

  function updateForm(event) {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await saveCategoryRule({
        ...form,
        match_value: form.match_value.trim(),
        category: form.category.trim(),
      });
      setForm((current) => ({ ...EMPTY_RULE, category: current.category }));
      setNotice("Rule saved. Future matching transactions will use this category.");
      await loadCategorySettings();
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "The category rule could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(rule) {
    setDeletingId(rule.id);
    setError("");
    setNotice("");
    try {
      await deleteCategoryRule(rule.id);
      setRules((current) => current.filter((item) => item.id !== rule.id));
      setNotice("Category rule removed.");
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "The category rule could not be removed.",
      );
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="page category-settings">
      <div className="category-settings-heading">
        <div>
          <div className="eyebrow">PERSONALIZATION</div>
          <h1>Transaction categories</h1>
          <p>
            Add rules for merchants or keywords. Category corrections for a
            merchant are also remembered automatically.
          </p>
        </div>
      </div>

      <section className="category-settings-card" aria-labelledby="create-rule-heading">
        <div className="category-settings-section-heading">
          <span className="category-settings-icon"><Plus size={18} /></span>
          <div>
            <h2 id="create-rule-heading">Create a categorisation rule</h2>
            <p>Rules are private to your account and take priority over defaults.</p>
          </div>
        </div>
        <form className="category-rule-form" onSubmit={handleSubmit}>
          <label>
            <span>Match type</span>
            <select name="rule_type" value={form.rule_type} onChange={updateForm}>
              <option value="merchant">Exact merchant</option>
              <option value="keyword">Text contains</option>
            </select>
          </label>
          <label>
            <span>{form.rule_type === "merchant" ? "Merchant name" : "Keyword"}</span>
            <input
              required
              maxLength={150}
              name="match_value"
              value={form.match_value}
              onChange={updateForm}
              placeholder={form.rule_type === "merchant" ? "e.g. Swiggy" : "e.g. monthly rent"}
            />
          </label>
          <label>
            <span>Category</span>
            <input
              required
              maxLength={60}
              list="category-rule-options"
              name="category"
              value={form.category}
              onChange={updateForm}
              placeholder="Choose or enter a custom category"
            />
            <datalist id="category-rule-options">
              {categories.map((category) => <option key={category} value={category} />)}
            </datalist>
          </label>
          <button type="submit" className="button button-primary" disabled={saving}>
            <Plus size={16} />
            {saving ? "Saving…" : "Save rule"}
          </button>
        </form>
        <p className="category-custom-note">
          Entering a new category creates it for your account.
        </p>
      </section>

      <section className="category-settings-card" aria-labelledby="rules-heading">
        <div className="category-settings-section-heading">
          <span className="category-settings-icon"><Tag size={18} /></span>
          <div>
            <h2 id="rules-heading">Your rules</h2>
            <p>Personal rules are checked before merchant and text suggestions.</p>
          </div>
        </div>
        {error && <div className="category-feedback category-feedback-error" role="alert">{error}</div>}
        {notice && <div className="category-feedback category-feedback-success" role="status">{notice}</div>}
        {loading ? (
          <div className="category-settings-empty">Loading your categories…</div>
        ) : rules.length === 0 ? (
          <div className="category-settings-empty">
            No custom rules yet. Correct a merchant category during intake or create one above.
          </div>
        ) : (
          <div className="category-rules-list">
            {rules.map((rule) => (
              <div className="category-rule-row" key={rule.id}>
                <div>
                  <strong>{rule.match_value}</strong>
                  <span>{rule.rule_type === "merchant" ? "Exact merchant" : "Text contains"}</span>
                </div>
                <span className="category-rule-category">{rule.category}</span>
                <button
                  type="button"
                  className="category-rule-delete"
                  aria-label={`Delete rule for ${rule.match_value}`}
                  disabled={deletingId === rule.id}
                  onClick={() => handleDelete(rule)}
                >
                  <Trash2 size={16} />
                  <span>{deletingId === rule.id ? "Removing…" : "Remove"}</span>
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="category-settings-card category-model-note">
        <h2>Prediction confidence</h2>
        <p>
          Confidence currently reflects whether a personal rule, known merchant,
          or transaction-text rule matched. ML category predictions can be
          connected when the model interface is available.
        </p>
      </section>
    </div>
  );
}
