# React + Vite

## Transaction intake

The Transactions page supports CSV statements, manual entries, and pasted
bank/UPI messages through a shared preview-and-save workflow. CSV imports
support manual column mapping, reference-number fields, row validation, import
counts, and history. Bank messages are extracted by backend rules and show
field-level confidence; extracted values can be corrected before saving.

The frontend calls `http://localhost:8000/api/v1` by default. Set
`VITE_API_BASE_URL` to the backend API root, including `/api/v1`, when hosted
elsewhere. Message extraction uses `POST /transactions/extract`; intake uses
`POST /transactions/imports`; history uses `GET /transactions/imports`, all
relative to that root.

## Transaction categorisation

Category suggestions use merchant and transaction-text rules and return a
confidence score and prediction source. CSV rows can be predicted in batches
with `POST /transactions/categories/predict/batch`; custom categories and
per-user rules are exposed by `GET /transactions/categories` and
`/transactions/categories/rules`. Correcting a category for a transaction
with a merchant saves an exact-merchant rule for future predictions. The
categorisation API is structured so a category ML predictor can replace or
augment these rules when its model contract is available.

## Duplicate detection

The preview checks `/transactions/duplicates/check` against saved transactions
in the same account and earlier rows in the current batch. Matching uses an
exact external reference, or the same amount and direction with a similar
merchant/name within 24 hours. Possible matches show the transaction and
matching reasons; the user must skip the row or keep it as a separate,
duplicate-flagged transaction. The import endpoint checks again before saving.

## Transaction classification

The backend classifies salary, refunds, internal transfers, subscriptions,
cash withdrawals, loan repayments, other income, and regular expenses using
explainable rules and prior approved transactions. CSV, manual, and message
previews show the suggested type, rule confidence, and reason; users can
correct the type before saving or during transaction review.

`POST /transactions/classification/predict` and
`POST /transactions/classification/predict/batch` provide suggestions.
`GET /transactions/summary` excludes internal transfers from income and
spending and subtracts refunds from net spending. Existing transaction records
are classified on backend startup; the migration adds columns and backfills
legacy records without dropping transaction data.

## Expense intelligence dashboard

The dashboard calls `GET /transactions/dashboard` to show income, expenses,
net savings, current-month spending, the previous-month comparison,
category/merchant breakdowns, a daily spending trend, and recent transactions.
Only approved and legacy records are included; pending and rejected records
stay out of financial reports. Rule-generated insights describe month-over-month
changes and notable category spending. Internal transfers are excluded from
income and expenses, and refunds reduce net spending.

`GET /transactions/dashboard` also returns unusual-spending observations based
on the user's last three completed months: category spending pace, unusually
large category purchases, transaction frequency, and newly active categories.
Comparisons account for the elapsed portion of the current month and require
enough personal history; they are informational spending-pattern insights,
not fraud determinations.

## Spending pace and safe-to-spend estimate

The Budgets page uses `GET /transactions/spending-plan` and
`PUT /transactions/spending-plan`. Monthly available income can be set by the
user or estimated from up to three completed months with recorded income; the
planned savings amount is saved to the backend. Upcoming commitments are
forecasts of approved recurring transactions due later in the current month.
The calculator subtracts recorded net expenses, forecast commitments, and
planned savings from monthly available income, then divides the remainder
across the days left in the month. It also compares recorded spending pace with
the discretionary budget and warns when the projection exceeds it.

These are estimates from recorded transaction history and user-entered plans,
not a live bank balance or a guarantee of available funds. Pending and rejected
transactions are excluded.

## Recurring payment intelligence

The Budgets page also calls `GET /transactions/recurring` to identify likely
weekly, monthly, and annual payments from approved transaction history. It
shows the detection confidence, last and estimated next payment dates, recent
amount changes, and payments whose estimated due date has passed. A "possibly
forgotten" label is only a reminder to review; it does not determine whether a
subscription was cancelled. Duplicate, pending, and rejected records are
excluded. The spending-plan forecast uses the same recurring-payment
identification, including the latest amount when recurring charges change.

## Transaction review

CSV and bank-message imports are saved as pending review items with their
original source and confidence score. Review decisions and edits use
`GET /transactions/review`, `PATCH /transactions/review/{id}`, and
`POST /transactions/review/bulk-approve`. Pending and rejected items are
excluded from `GET /transactions`; new manual entries are approved on entry.

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and [`typescript-eslint`](https://typescript-eslint.io) in your project.
