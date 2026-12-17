
import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1",
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 10000,
});

export async function createTransactionImport(payload) {
  const response = await api.post("/transactions/imports", payload);
  return response.data;
}

export async function checkTransactionDuplicates(payload) {
  const response = await api.post("/transactions/duplicates/check", payload);
  return response.data;
}

export async function predictTransactionType(transaction) {
  const response = await api.post("/transactions/classification/predict", {
    transaction,
  });
  return response.data;
}

export async function predictTransactionTypes(records) {
  const results = [];
  for (let index = 0; index < records.length; index += 100) {
    const response = await api.post("/transactions/classification/predict/batch", {
      records: records.slice(index, index + 100),
    });
    results.push(...response.data.results);
  }
  return results;
}

export async function getTransactionFinancialSummary() {
  const response = await api.get("/transactions/summary");
  return response.data;
}

export async function getTransactionDashboard() {
  const response = await api.get("/transactions/dashboard");
  return response.data;
}

export async function getTransactionSpendingPlan() {
  const response = await api.get("/transactions/spending-plan");
  return response.data;
}

export async function saveTransactionSpendingPlan(payload) {
  const response = await api.put("/transactions/spending-plan", payload);
  return response.data;
}

export async function getRecurringPayments() {
  const response = await api.get("/transactions/recurring");
  return response.data;
}

export async function extractTransactionMessage(message) {
  const response = await api.post("/transactions/extract", { message });
  return response.data;
}

export async function extractTransactionMessages(messages) {
  const results = [];
  for (let index = 0; index < messages.length; index += 100) {
    const response = await api.post("/transactions/extract/batch", {
      messages: messages.slice(index, index + 100),
    });
    results.push(...response.data.results);
  }
  return results;
}

export async function getImportHistory() {
  const response = await api.get("/transactions/imports");
  return response.data;
}

export async function getTransactionReviews({ status, lowConfidence }) {
  const response = await api.get("/transactions/review", {
    params: { status, low_confidence: lowConfidence },
  });
  return response.data;
}

export async function getTransactionReviewSummary() {
  const response = await api.get("/transactions/review/summary");
  return response.data;
}

export async function updateTransactionReview(reviewId, payload) {
  const response = await api.patch(`/transactions/review/${reviewId}`, payload);
  return response.data;
}

export async function bulkApproveTransactionReviews(reviewIds) {
  const response = await api.post("/transactions/review/bulk-approve", {
    review_ids: reviewIds,
  });
  return response.data;
}

export async function getTransactionCategories() {
  const response = await api.get("/transactions/categories");
  return response.data;
}

export async function predictTransactionCategory(transaction) {
  const response = await api.post("/transactions/categories/predict", transaction);
  return response.data;
}

export async function predictTransactionCategories(transactions) {
  const results = [];
  for (let index = 0; index < transactions.length; index += 100) {
    const response = await api.post("/transactions/categories/predict/batch", {
      transactions: transactions.slice(index, index + 100),
    });
    results.push(...response.data.results);
  }
  return results;
}

export async function getCategoryRules() {
  const response = await api.get("/transactions/categories/rules");
  return response.data;
}

export async function saveCategoryRule(rule) {
  const response = await api.post("/transactions/categories/rules", rule);
  return response.data;
}

export async function deleteCategoryRule(ruleId) {
  await api.delete(`/transactions/categories/rules/${ruleId}`);
}

export default api;
