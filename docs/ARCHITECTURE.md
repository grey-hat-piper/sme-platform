# SME Business Platform - Architecture (Phases 1-3)

## Responsibilities
| Layer | Role |
|---|---|
| React + Vite (Vercel) | UI only. Never writes financial data directly. |
| Supabase Auth | Sign-in. Issues JWTs. |
| Django + DRF | **Authoritative** API: verifies the JWT, enforces owner-only access, runs every financial rule. |
| Supabase Postgres | Primary database, owned by Django migrations (do not hand-edit tables). |
| Supabase Storage | Private bucket for documents (Phase 2+). Paths are stored on records; access via signed URLs issued by Django. |

## Auth flow (current: owner passcode)
The owner signs in with a passcode at `POST /api/auth/login/`. Django checks it against a salted PBKDF2 hash held in the
`OWNER_PASSCODE_HASH` environment variable (never in the repo) and returns a signed token that expires after 12 h. Login is
rate-limited per IP (best-effort on serverless). Supabase JWT verification remains in the code as an optional second method.
The flow below describes that Supabase JWT method.

## Supabase JWT flow (optional)
1. Browser signs in with Supabase Auth -> access token.
2. Every API call sends `Authorization: Bearer <token>`.
3. Django verifies signature (JWKS, or HS256 secret for legacy projects), issuer, audience and expiry.
4. `IsOwner` then requires the email to be in `OWNER_EMAILS`. Empty list = nobody gets in (fail closed).
5. Because Supabase is used for auth only, anyone able to sign up on the Supabase project still cannot reach data. **Disable public sign-ups in Supabase Auth settings** and create the owner user manually.

## Phase 1 data model
FinancialAccount - TransactionCategory - FinancialTransaction (reversal_of, transfer_group, loan, funding) -
Loan - FundingContribution - OpeningPosition (singleton) - OpeningItem - AuditLog.

## Financial rules (enforced in `apps/finance/services.py`)
- Money is `Decimal(14,2)`, rounded half-up to 2 d.p. in one place (`money()`).
- Account balance is derived: opening + inflows - outflows. It is never stored.
- Posted transactions are immutable and undeletable (model + queryset guards). Corrections are **reversals**: an opposite entry, original flagged `reversed`, reason mandatory, audit-logged. Transfers reverse as a pair.
- Transfers are two entries sharing a `transfer_group`, category `transfer`; they are neither income nor expense.
- Outflows cannot overdraw an account unless explicitly allowed (imports later).
- `idempotency_key` makes retried posts safe.
- Loans: receipt posts to cash book under `loan_receipt`, creates a liability = principal + charges - repayments. Never income.
- Owner investment -> equity. Owner advance -> liability until repaid. Retained-profit allocation posts **no** cash.
- Opening position: accounts' opening balances + opening items (receivables, payables...). Owner approves once; afterwards opening edits are locked.
- Financial position = assets - liabilities; each line returns a plain-language derivation.

## API (all under `/api/`, owner-only)
`accounts/` (+ `{id}/statement/`), `categories/`, `transactions/` (+ `transfer/`, `{id}/void/`, `withdrawal/`),
`loans/` (+ `{id}/repay/`), `funding/` (+ `{id}/repay/`), `opening-items/`, `opening-position/`,
`financial-position/`, `audit-log/`. No DELETE on financial resources.

## Known Phase 1 limits / assumptions
- Receivables/payables come only from opening items until invoicing (Ph.4) and procurement (Ph.3) exist.
- `contract_reference` is free text until the Contract model arrives in Phase 2.
- Opening items have no per-item reversal after approval; use dated adjustments.
- Tax, imports, predictive forms, Storage upload endpoints: later phases.

## Phase 2 - Customers and contracts (`apps/contracts`)
Models: Customer (3 categories, GIFMIS reference as a record only) - Contract (auto ref `SME-YYYY-NNN`, status
draft -> active -> completed, cancel needs a reason) - ContractItem (per-product specs, qty, unit, estimated cost, selling price) -
Document (metadata; file in a PRIVATE Supabase Storage bucket) - ContractFundingAllocation.

Rules (`apps/contracts/services.py`):
- Contract category is derived from the customer, never stored twice.
- Activating needs at least one product line. Completed/cancelled contracts are locked.
- Funding allocation records money that is ALREADY in the cash book, so it posts no cash movement and cannot create income.
  A funding pot cannot be allocated beyond its remaining amount; a loan cannot be allocated beyond its principal. Releasing
  an allocation needs a reason and restores the amount. Everything is audit-logged.
- Funding breakdown separates owner investment, owner advance, retained profit, personal loan, company loan (supplier credit: Phase 3)
  and shows each source's repayable share = allocation / source total x source's outstanding balance.
- Contract summary is labelled ESTIMATE (budgeted cost vs selling price, no tax). Actuals arrive in Phases 3-4.

API additions: `customers/`, `contracts/` (+ `{id}/items/`, `status/`, `summary/`, `funding/`, `funding-breakdown/`,
`funding/{alloc}/release/`), `contract-items/{id}/`, `documents/` (+ `request-upload/`, `{id}/download-url/`). No DELETE on contracts/customers.

Documents: Django validates type/size, registers the row and returns a signed upload URL; the browser uploads straight to the
private bucket; downloads use 5-minute signed URLs. Needs `SUPABASE_SERVICE_ROLE_KEY` (server only) and a private bucket `sme-documents`.

## Inputs for Phase 4 (from "contractor data requirements")
VAT on purchases and sales, withholding on payment, loans by source, and the profit "share" split are all **configuration**,
not constants: the 20% VAT and 3% withholding in that note will be seeded as editable TaxConfiguration rows with the source noted,
not hard-coded (PRD s.14). The share/department split and the Director-confirmed revised price need their rules confirmed with the owner.

## Phase 3 - Procurement, payments, deliveries (`apps/procurement`)
Models: Supplier - PriceRequirement - SupplierQuotation - Procurement (+ ProcurementItem) - GoodsReceipt (+ items) -
SupplierPayment - Delivery (+ DeliveryItem). Everything hangs off a ContractItem; there is no general stock.

Rules (`apps/procurement/services.py`):
- Comparison gives lowest/highest/average unit price, spread, total per supplier (qty x price + transport + charges) and difference
  from the lowest total. It never selects a supplier: the owner chooses and must record why (audit-logged), even if not the cheapest.
- Procurement needs an ACTIVE contract, products from that contract, and cannot order above the contract quantity unless the
  owner authorises the excess with a reason (recorded).
- Receipt/payment status is derived, never stored. Cannot receive more than ordered; cannot void a receipt that would leave
  delivered > received.
- Supplier payments post to the cash book (category `supplier_payment`), cannot exceed the outstanding balance, support deposits,
  part and final payments, are idempotent with a key, and are reversed (never deleted) with a reason.
- Unpaid procurement balances are supplier payables and feed the Financial Position liabilities (supplier credit, Scenario G).
- Deliveries need an active contract; cumulative delivered cannot exceed contract quantity or goods received unless authorised with a reason.
  Delivery before payment is allowed. Outstanding = required - delivered. Voiding needs a reason.
- `contracts/{id}/progress/` returns required / ordered / received / delivered / outstanding / actual vs estimated cost per product.

API: `suppliers/`, `price-requirements/` (+ `quotations/`, `comparison/`, `select-supplier/`), `quotations/{id}/`, `procurements/`
(+ `receipts/`, `payments/`, `cancel/`), `goods-receipts/{id}/void/`, `supplier-payments/` (+ `{id}/void/`), `deliveries/`
(+ `{id}/void/`, `{id}/note/`), `contracts/{id}/progress/`, `supplier-balances/`.

Phase 3 limits: no PDF/Excel export of the market-price report or printable delivery note yet (data endpoints exist);
supplier advances paid before goods arrive and "goods bought but not yet delivered" are not yet shown as assets in the position;
quotation file attachments link to Document records but the upload UI is not built; no Phase 5 predictive pre-filling yet.
