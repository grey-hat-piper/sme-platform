# SME Business Platform - Architecture (Phase 1)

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
