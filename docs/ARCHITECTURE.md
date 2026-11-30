# SME Business Platform - Architecture (Phases 1-2)

## Responsibilities
| Layer | Role |
|---|---|
| React + Vite (Vercel) | UI only. Never writes financial data directly. |
| Supabase Auth | Sign-in. Issues JWTs. |
| Django + DRF | **Authoritative** API: verifies the JWT, enforces owner-only access, runs every financial rule. |
| Supabase Postgres | Primary database, owned by Django migrations (do not hand-edit tables). |
| Supabase Storage | Private bucket for documents (Phase 2+). Paths are stored on records; access via signed URLs issued by Django. |

## Auth flow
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
