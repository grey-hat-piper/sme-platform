"""All financial business rules live here. Views only validate input and call these."""
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core import audit

from .models import (
    ASSET_KINDS, AccountType, CategoryKind, Direction, FinancialAccount, FinancialTransaction,
    FundingContribution, FundingSource, Loan, LoanStatus, OpeningItem, OpeningPosition,
    TransactionCategory, TxnSource, TxnStatus,
)

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


class FinanceError(ValueError):
    """Business-rule violation; surfaced to the API as HTTP 400."""


def money(value) -> Decimal:
    """Single rounding rule for the whole system: 2 d.p., half-up."""
    try:
        return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except Exception:
        raise FinanceError(f"Invalid amount: {value!r}")


SYSTEM_CATEGORIES = [
    # code, name, kind, counts_as_income, counts_as_expense
    ("customer_receipt", "Customer receipt", CategoryKind.RECEIPT, True, False),
    ("supplier_payment", "Supplier payment", CategoryKind.PAYMENT, False, False),  # cost of sales, Phase 3/4
    ("expense", "Expense", CategoryKind.PAYMENT, False, True),
    ("tax_payment", "Tax payment", CategoryKind.PAYMENT, False, True),
    ("owner_contribution", "Owner contribution", CategoryKind.FINANCING, False, False),
    ("owner_advance", "Owner advance", CategoryKind.FINANCING, False, False),
    ("owner_advance_repayment", "Owner advance repayment", CategoryKind.FINANCING, False, False),
    ("owner_withdrawal", "Owner withdrawal", CategoryKind.FINANCING, False, False),
    ("loan_receipt", "Loan receipt", CategoryKind.FINANCING, False, False),
    ("loan_repayment", "Loan repayment", CategoryKind.FINANCING, False, False),
    ("transfer", "Transfer between accounts", CategoryKind.TRANSFER, False, False),
    ("adjustment", "Other financial adjustment", CategoryKind.ADJUSTMENT, False, False),
    ("reversal", "Reversal", CategoryKind.ADJUSTMENT, False, False),
]


def ensure_system_categories():
    for code, name, kind, inc, exp in SYSTEM_CATEGORIES:
        TransactionCategory.objects.get_or_create(
            code=code,
            defaults=dict(name=name, kind=kind, is_system=True, counts_as_income=inc, counts_as_expense=exp),
        )


# ---------------------------------------------------------------- balances

def _sum(qs, direction):
    return qs.filter(direction=direction).aggregate(
        t=Coalesce(Sum("amount"), Value(ZERO), output_field=DecimalField(max_digits=16, decimal_places=2))
    )["t"]


def account_balance(account: FinancialAccount, as_of=None) -> Decimal:
    """opening + inflows - outflows. Reversals are ordinary opposite entries, so they net out."""
    qs = account.transactions.all()
    if as_of:
        qs = qs.filter(date__lte=as_of)
    return account.opening_balance + _sum(qs, Direction.IN) - _sum(qs, Direction.OUT)


# ---------------------------------------------------------------- posting

@transaction.atomic
def post_transaction(*, account, direction, amount, category_code, date, actor="", description="",
                     idempotency_key=None, source=TxnSource.MANUAL, allow_negative=False, **links):
    """Post one cash-book entry. Idempotent when `idempotency_key` is supplied."""
    if idempotency_key:
        existing = FinancialTransaction.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing
    amount = money(amount)
    if amount <= 0:
        raise FinanceError("Amount must be greater than zero.")
    if direction not in (Direction.IN, Direction.OUT):
        raise FinanceError("Direction must be 'in' or 'out'.")
    account = FinancialAccount.objects.select_for_update().get(pk=account.pk)
    if not account.is_active:
        raise FinanceError("Account is inactive.")
    ensure_system_categories()
    category = TransactionCategory.objects.get(code=category_code)
    if direction == Direction.OUT and not allow_negative and account_balance(account) - amount < 0:
        raise FinanceError(
            f"Insufficient funds in {account.name}: balance {account_balance(account)}, payment {amount}."
        )
    txn = FinancialTransaction.objects.create(
        account=account, direction=direction, amount=amount, category=category, date=date,
        description=description, idempotency_key=idempotency_key, source=source,
        created_by=str(actor), **links,
    )
    audit.log(actor, "transaction.posted", "FinancialTransaction", txn.pk,
              after=dict(reference=txn.reference, account=account.name, direction=direction,
                         amount=str(amount), category=category_code))
    return txn


@transaction.atomic
def transfer(*, from_account, to_account, amount, date, actor="", description="", idempotency_key=None):
    """Move money between accounts. Never income or expense (PRD rule 11)."""
    if from_account.pk == to_account.pk:
        raise FinanceError("Cannot transfer to the same account.")
    if from_account.currency != to_account.currency:
        raise FinanceError("Cross-currency transfers are not supported yet.")
    group = uuid.uuid4()
    desc = description or f"Transfer {from_account.name} -> {to_account.name}"
    out = post_transaction(account=from_account, direction=Direction.OUT, amount=amount, category_code="transfer",
                           date=date, actor=actor, description=desc, transfer_group=group,
                           idempotency_key=f"{idempotency_key}:out" if idempotency_key else None)
    inn = post_transaction(account=to_account, direction=Direction.IN, amount=amount, category_code="transfer",
                           date=date, actor=actor, description=desc, transfer_group=group,
                           idempotency_key=f"{idempotency_key}:in" if idempotency_key else None)
    return out, inn


@transaction.atomic
def void_transaction(txn: FinancialTransaction, *, reason: str, actor=""):
    """Controlled reversal. The original stays visible, flagged reversed, with an opposite entry."""
    if not reason or not reason.strip():
        raise FinanceError("A reason is required to reverse a transaction.")
    txn = FinancialTransaction.objects.select_for_update().get(pk=txn.pk)
    if txn.status == TxnStatus.REVERSED or txn.reversal_of_id:
        raise FinanceError("This transaction is already reversed or is itself a reversal.")
    targets = [txn]
    if txn.transfer_group:  # a transfer is reversed as a pair
        targets = list(FinancialTransaction.objects.select_for_update().filter(
            transfer_group=txn.transfer_group, status=TxnStatus.POSTED))
    reversals = []
    ensure_system_categories()
    cat = TransactionCategory.objects.get(code="reversal")
    for t in targets:
        rev = FinancialTransaction.objects.create(
            account=t.account, date=timezone.localdate(), category=cat, amount=t.amount,
            direction=Direction.OUT if t.direction == Direction.IN else Direction.IN,
            description=f"Reversal of {t.reference}: {reason.strip()}", reversal_of=t,
            source=TxnSource.SYSTEM, created_by=str(actor), loan=t.loan, funding=t.funding,
            contract_reference=t.contract_reference,
        )
        t.status = TxnStatus.REVERSED
        t.save(update_fields=["status", "updated_at"])
        audit.log(actor, "transaction.reversed", "FinancialTransaction", t.pk,
                  before=dict(status="posted"), after=dict(status="reversed", reversal=rev.reference), reason=reason)
        reversals.append(rev)
    return reversals


# ---------------------------------------------------------------- financing

def loan_repaid(loan: Loan) -> Decimal:
    qs = loan.transactions.filter(category__code="loan_repayment", reversal_of__isnull=True, status=TxnStatus.POSTED)
    return _sum(qs, Direction.OUT)


def loan_outstanding(loan: Loan) -> Decimal:
    return loan.principal + loan.interest_and_charges - loan_repaid(loan)


@transaction.atomic
def create_loan(*, actor="", **fields) -> Loan:
    fields["principal"] = money(fields["principal"])
    fields["interest_and_charges"] = money(fields.get("interest_and_charges", 0))
    loan = Loan.objects.create(**fields)
    post_transaction(account=loan.receiving_account, direction=Direction.IN, amount=loan.principal,
                     category_code="loan_receipt", date=loan.date_received, actor=actor,
                     description=f"Loan received from {loan.lender}", loan=loan,
                     contract_reference=loan.contract_reference)
    audit.log(actor, "loan.created", "Loan", loan.pk, after=dict(lender=loan.lender, principal=str(loan.principal)))
    return loan


@transaction.atomic
def repay_loan(loan: Loan, *, account, amount, date, actor="", description=""):
    loan = Loan.objects.select_for_update().get(pk=loan.pk)
    amount = money(amount)
    outstanding = loan_outstanding(loan)
    if amount > outstanding:
        raise FinanceError(f"Repayment {amount} exceeds outstanding loan balance {outstanding}.")
    txn = post_transaction(account=account, direction=Direction.OUT, amount=amount, category_code="loan_repayment",
                           date=date, actor=actor, description=description or f"Loan repayment to {loan.lender}", loan=loan)
    if loan_outstanding(loan) == 0:
        loan.status = LoanStatus.SETTLED
        loan.save(update_fields=["status", "updated_at"])
    return txn


@transaction.atomic
def record_funding(*, source, amount, date, account=None, actor="", **fields) -> FundingContribution:
    """Owner capital / owner advance create a cash receipt. Retained profit is an allocation of
    money already in the business, so it posts NO cash movement (avoids double counting)."""
    amount = money(amount)
    if source in (FundingSource.OWNER_INVESTMENT, FundingSource.OWNER_ADVANCE) and account is None:
        raise FinanceError("A receiving account is required for owner funding.")
    f = FundingContribution.objects.create(source=source, amount=amount, date=date, account=account, **fields)
    if source != FundingSource.RETAINED_PROFIT:
        code = "owner_contribution" if source == FundingSource.OWNER_INVESTMENT else "owner_advance"
        post_transaction(account=account, direction=Direction.IN, amount=amount, category_code=code, date=date,
                         actor=actor, description=f"{f.get_source_display()}", funding=f,
                         contract_reference=f.contract_reference)
    audit.log(actor, "funding.recorded", "FundingContribution", f.pk, after=dict(source=source, amount=str(amount)))
    return f


def advance_repaid(f: FundingContribution) -> Decimal:
    qs = f.transactions.filter(category__code="owner_advance_repayment", reversal_of__isnull=True, status=TxnStatus.POSTED)
    return _sum(qs, Direction.OUT)


def advance_outstanding(f: FundingContribution) -> Decimal:
    return f.amount - advance_repaid(f) if f.source == FundingSource.OWNER_ADVANCE else ZERO


@transaction.atomic
def repay_owner_advance(f: FundingContribution, *, account, amount, date, actor=""):
    if f.source != FundingSource.OWNER_ADVANCE:
        raise FinanceError("Only owner advances can be repaid.")
    amount = money(amount)
    if amount > advance_outstanding(f):
        raise FinanceError("Repayment exceeds the outstanding owner advance.")
    return post_transaction(account=account, direction=Direction.OUT, amount=amount,
                            category_code="owner_advance_repayment", date=date, actor=actor,
                            description="Repayment of owner advance", funding=f)


@transaction.atomic
def owner_withdrawal(*, account, amount, date, actor="", description="Owner withdrawal"):
    return post_transaction(account=account, direction=Direction.OUT, amount=amount,
                            category_code="owner_withdrawal", date=date, actor=actor, description=description)


# ---------------------------------------------------------------- opening position

def get_opening_position() -> OpeningPosition:
    return OpeningPosition.objects.get_or_create(pk=1)[0]


def require_opening_unlocked():
    if get_opening_position().approved:
        raise FinanceError("The opening position has been approved and is locked. Post an adjustment instead.")


@transaction.atomic
def approve_opening_position(*, as_of_date, actor=""):
    pos = get_opening_position()
    if pos.approved:
        raise FinanceError("Opening position is already approved.")
    pos.approved, pos.as_of_date = True, as_of_date
    pos.approved_at, pos.approved_by = timezone.now(), str(actor)
    pos.save()
    audit.log(actor, "opening.approved", "OpeningPosition", pos.pk, after=dict(as_of=str(as_of_date)))
    return pos


# ---------------------------------------------------------------- financial position

def _billing_figures() -> dict:
    """Receivables, customer advances and VAT payable. Degrades to zero before billing is migrated."""
    from django.apps import apps as _apps
    z = {"receivables": ZERO, "customer_advances": ZERO, "vat_payable": ZERO}
    if not _apps.is_installed("apps.billing"):
        return z
    from django.db import DatabaseError, transaction as _tx
    try:
        with _tx.atomic():
            from apps.billing.services import position_figures
            return position_figures()
    except DatabaseError:
        return z


def financial_position(as_of=None) -> dict:
    """Simplified balance sheet. Every figure carries a plain-language derivation (PRD s.4)."""
    accounts = FinancialAccount.objects.filter(is_active=True)
    by_type = {t.value: ZERO for t in AccountType}
    for a in accounts:
        by_type[a.account_type] += account_balance(a, as_of)
    cash_total = sum(by_type.values(), ZERO)

    def opening(kinds):
        return OpeningItem.objects.filter(kind__in=kinds).aggregate(
            t=Coalesce(Sum("amount"), Value(ZERO), output_field=DecimalField(max_digits=16, decimal_places=2)))["t"]

    receivables = opening(["receivable"])
    supplier_advances = opening(["supplier_advance"])
    other_assets = opening(["other_asset"])
    total_assets = cash_total + receivables + supplier_advances + other_assets

    loans = list(Loan.objects.filter(status=LoanStatus.ACTIVE))
    company_loans = sum((loan_outstanding(l) for l in loans if l.loan_type == "company"), ZERO)
    personal_loans = sum((loan_outstanding(l) for l in loans if l.loan_type == "personal"), ZERO)
    owner_advances = sum((advance_outstanding(f) for f in
                          FundingContribution.objects.filter(source=FundingSource.OWNER_ADVANCE)), ZERO)
    payables = opening(["supplier_payable"])
    from django.apps import apps as _apps  # procurement imports finance, so import lazily to avoid a cycle
    if _apps.is_installed("apps.procurement"):
        from apps.procurement.services import total_supplier_payables
        payables += total_supplier_payables()
    other_liab = opening(["unpaid_expense", "tax_liability", "other_liability"])
    bill = _billing_figures()
    receivables += bill["receivables"]
    total_assets += bill["receivables"]
    other_liab += bill["vat_payable"]
    customer_advances = bill["customer_advances"]
    total_liabilities = company_loans + personal_loans + owner_advances + payables + other_liab + customer_advances

    net_position = total_assets - total_liabilities
    investments = _sum(FinancialTransaction.objects.filter(category__code="owner_contribution", status=TxnStatus.POSTED, reversal_of__isnull=True), Direction.IN)
    drawings = _sum(FinancialTransaction.objects.filter(category__code="owner_withdrawal", status=TxnStatus.POSTED, reversal_of__isnull=True), Direction.OUT)
    retained = net_position - investments + drawings

    def line(label, value, how):
        return dict(label=label, amount=str(value), derivation=how)

    return {
        "as_of": str(as_of) if as_of else None,
        "currency": "GHS",
        "opening_position_approved": get_opening_position().approved,
        "assets": {
            "total": str(total_assets),
            "lines": [
                line("Bank balances", by_type["bank"], "Sum of active bank accounts: opening balance + money in - money out."),
                line("Cash", by_type["cash"], "Sum of physical cash accounts."),
                line("Mobile money", by_type["mobile_money"], "Sum of mobile money accounts."),
                line("Owner-held business funds", by_type["owner_held"], "Business money held by the owner."),
                line("Other accounts", by_type["other"], "Other configured accounts."),
                line("Customer receivables", receivables, "Opening receivables + issued invoices not yet settled (cash or withholding)."),
                line("Supplier advances", supplier_advances, "Opening supplier advances."),
                line("Other assets", other_assets, "Opening other assets."),
            ],
        },
        "liabilities": {
            "total": str(total_liabilities),
            "lines": [
                line("Company loans", company_loans, "Principal + charges - repayments, active company loans."),
                line("Personal loans used for business", personal_loans, "Principal + charges - repayments, active personal loans."),
                line("Funds advanced by owner", owner_advances, "Owner advances not yet repaid."),
                line("Supplier payables", payables, "Opening supplier payables + unpaid balances on procurements (supplier credit)."),
                line("Customer advances", customer_advances, "Money received from customers not yet applied to an invoice."),
                line("Other obligations", other_liab, "Opening unpaid expenses and other liabilities, plus VAT collected on invoices not yet remitted."),
            ],
        },
        "equity": {
            "total": str(net_position),
            "lines": [
                line("Owner investments", investments, "Owner capital contributions posted to the cash book."),
                line("Owner drawings", -drawings, "Owner withdrawals, shown as a deduction."),
                line("Retained profits & opening equity (derived)", retained,
                     "Net position - investments + drawings. Includes opening equity and accumulated profit."),
            ],
        },
        "available_cash": str(cash_total),
        "net_financial_position": str(net_position),
        "notes": [
            "Cash balance is money held in accounts. It is not profit.",
            "Loans and owner funding raise cash and liabilities/equity; they are never revenue.",
            "Net financial position = total assets - total liabilities.",
        ],
    }


def account_statement(account: FinancialAccount, date_from=None, date_to=None):
    """Chronological cash book for one account with running balance."""
    opening = account.opening_balance
    if date_from:
        prior = account.transactions.filter(date__lt=date_from)
        opening = opening + _sum(prior, Direction.IN) - _sum(prior, Direction.OUT)
    qs = account.transactions.select_related("category").order_by("date", "id")
    if date_from:
        qs = qs.filter(date__gte=date_from)
    if date_to:
        qs = qs.filter(date__lte=date_to)
    running, rows = opening, []
    for t in qs:
        running += t.amount if t.direction == Direction.IN else -t.amount
        rows.append((t, running))
    return opening, rows, running
