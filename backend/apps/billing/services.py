from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.contracts.models import Contract, ContractItem, ContractStatus
from apps.core import audit
from apps.finance import services as fin
from apps.finance.services import FinanceError, money
from apps.procurement import services as proc
from apps.procurement.models import POStatus, Procurement, SupplierPayment

from .models import (
    Expense, ExpenseCategory, Invoice, InvoiceItem, InvoiceStatus, CustomerPayment, PaymentAllocation, PriceRevision,
    ShareDepartment, ShareScheme, TaxKind, TaxPayment, TaxRule,
)

ZERO = Decimal("0.00")
QZERO = Decimal("0.000")


class BillingError(FinanceError):
    """Business-rule violation in billing (HTTP 400)."""


def pct(amount: Decimal, rate: Decimal) -> Decimal:
    return money(amount * rate / 100)


# ------------------------------------------------------------------ tax rules (configuration)

DEFAULT_RULES = [
    (TaxKind.VAT_SALES, "VAT on sales", Decimal("20"), "subtotal"),
    (TaxKind.VAT_PURCHASE, "VAT on purchases", Decimal("20"), "subtotal"),
    (TaxKind.WITHHOLDING, "Withholding tax", Decimal("3"), "subtotal"),
]
SOURCE = "Rate supplied by the owner (contractor data requirements note). Verify the current statutory rate."


def ensure_default_tax_rules():
    """Seed editable starting rules once. They are configuration, not constants in the calculation code."""
    if TaxRule.objects.exists():
        return
    for kind, name, rate, base in DEFAULT_RULES:
        TaxRule.objects.create(kind=kind, name=name, rate=rate, base=base, is_active=True, source_note=SOURCE,
                               effective_from=timezone.localdate())


def active_rule(kind):
    ensure_default_tax_rules()
    return TaxRule.objects.filter(kind=kind, is_active=True).order_by("-effective_from", "-id").first()


@transaction.atomic
def activate_rule(rule: TaxRule, *, actor=""):
    TaxRule.objects.filter(kind=rule.kind, is_active=True).exclude(pk=rule.pk).update(is_active=False)
    rule.is_active = True
    rule.save(update_fields=["is_active", "updated_at"])
    audit.log(actor, "taxrule.activated", "TaxRule", rule.pk, after=dict(kind=rule.kind, rate=str(rule.rate)))
    return rule


# ------------------------------------------------------------------ invoices

def invoiced_qty(ci: ContractItem):
    return InvoiceItem.objects.filter(contract_item=ci, invoice__status=InvoiceStatus.ISSUED).aggregate(
        t=Sum("quantity"))["t"] or QZERO


def invoice_paid(inv: Invoice) -> Decimal:
    return PaymentAllocation.objects.filter(invoice=inv, payment__voided=False).aggregate(t=Sum("amount"))["t"] or ZERO


def invoice_outstanding(inv: Invoice) -> Decimal:
    return ZERO if inv.status == InvoiceStatus.VOID else inv.total - invoice_paid(inv)


def invoice_status(inv: Invoice) -> str:
    if inv.status == InvoiceStatus.VOID:
        return "void"
    paid, out = invoice_paid(inv), invoice_outstanding(inv)
    if out <= 0 and inv.total > 0:
        return "paid"
    if inv.due_date and inv.due_date < timezone.localdate():
        return "overdue"
    return "partially_paid" if paid > 0 else "unpaid"


@transaction.atomic
def create_invoice(*, contract, date, items, actor="", apply_vat=True, apply_withholding=True,
                   authorise_excess=False, excess_reason="", **fields) -> Invoice:
    """items: [{contract_item?, description?, quantity, unit_price?}]. Partial invoicing is supported."""
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    if contract.status not in (ContractStatus.ACTIVE, ContractStatus.COMPLETED):
        raise BillingError(f"Contract {contract.reference} must be active or completed to invoice (it is {contract.status}).")
    if not items:
        raise BillingError("Add at least one invoice line.")
    lines, seen = [], set()
    for it in items:
        ci, q = it.get("contract_item"), proc.qty(it["quantity"])
        if ci is not None:
            if ci.contract_id != contract.pk:
                raise BillingError(f"'{ci.description}' is not on contract {contract.reference}.")
            if ci.pk in seen:
                raise BillingError("Each product can appear once per invoice.")
            seen.add(ci.pk)
            if invoiced_qty(ci) + q > ci.quantity_required and not (authorise_excess and excess_reason.strip()):
                raise BillingError(f"Invoicing {q} of '{ci.description}' exceeds the contract quantity "
                                   f"({ci.quantity_required}; already invoiced {invoiced_qty(ci)}). Authorise the excess with a reason.")
        desc = it.get("description") or (ci.description if ci else "")
        if not desc:
            raise BillingError("Every invoice line needs a description.")
        price = it.get("unit_price")
        price = money(price) if price not in (None, "") else (ci.unit_selling_price if ci else None)
        if price is None:
            raise BillingError(f"Enter a unit price for '{desc}'.")
        lines.append((ci, desc, q, price))
    subtotal = sum((money(q * p) for _, _, q, p in lines), ZERO)
    vat_rule = active_rule(TaxKind.VAT_SALES) if apply_vat else None
    wht_rule = active_rule(TaxKind.WITHHOLDING) if apply_withholding else None
    vat_rate = vat_rule.rate if vat_rule else Decimal("0")
    vat = pct(subtotal, vat_rate)
    wht_rate = wht_rule.rate if wht_rule else Decimal("0")
    wht_base = wht_rule.base if wht_rule else "subtotal"
    wht = pct(subtotal if wht_base == "subtotal" else subtotal + vat, wht_rate)
    inv = Invoice.objects.create(
        reference=proc._next_ref(Invoice, "INV", date.year), contract=contract, date=date, subtotal=subtotal,
        vat_rate=vat_rate, original_vat=vat, vat_amount=vat, total=subtotal + vat, withholding_rate=wht_rate,
        withholding_base=wht_base, withholding_expected=wht, excess_reason=excess_reason if authorise_excess else "", **fields)
    for ci, desc, q, p in lines:
        InvoiceItem.objects.create(invoice=inv, contract_item=ci, description=desc, quantity=q, unit_price=p, amount=money(q * p))
    audit.log(actor, "invoice.issued", "Invoice", inv.pk, after=dict(reference=inv.reference, total=str(inv.total), vat_rate=str(vat_rate)))
    return inv


@transaction.atomic
def adjust_invoice_tax(inv: Invoice, *, new_vat, reason: str, actor=""):
    """Manual VAT override. The original calculation is kept in `original_vat`; reason is mandatory."""
    inv = Invoice.objects.select_for_update().get(pk=inv.pk)
    if inv.status == InvoiceStatus.VOID:
        raise BillingError("Invoice is void.")
    if not reason.strip():
        raise BillingError("A reason is required for a manual tax adjustment.")
    new_vat = money(new_vat)
    if new_vat < 0:
        raise BillingError("Tax cannot be negative.")
    if inv.subtotal + new_vat < invoice_paid(inv):
        raise BillingError("The adjusted total would be less than what has already been paid.")
    before = dict(vat=str(inv.vat_amount), total=str(inv.total))
    inv.vat_amount, inv.total = new_vat, inv.subtotal + new_vat
    inv.vat_adjust_reason, inv.vat_adjusted_by = reason.strip(), str(actor)
    if inv.withholding_base == "total":
        inv.withholding_expected = pct(inv.total, inv.withholding_rate)
    inv.save(update_fields=["vat_amount", "total", "vat_adjust_reason", "vat_adjusted_by", "withholding_expected", "updated_at"])
    audit.log(actor, "invoice.tax_adjusted", "Invoice", inv.pk, before=before,
              after=dict(vat=str(new_vat), total=str(inv.total), original_vat=str(inv.original_vat)), reason=reason)
    return inv


@transaction.atomic
def void_invoice(inv: Invoice, *, reason: str, actor=""):
    inv = Invoice.objects.select_for_update().get(pk=inv.pk)
    if not reason.strip():
        raise BillingError("A reason is required to void an invoice.")
    if inv.status == InvoiceStatus.VOID:
        raise BillingError("Invoice is already void.")
    if invoice_paid(inv) > 0:
        raise BillingError("Reverse the payments allocated to this invoice first.")
    inv.status, inv.void_reason = InvoiceStatus.VOID, reason
    inv.save(update_fields=["status", "void_reason", "updated_at"])
    audit.log(actor, "invoice.voided", "Invoice", inv.pk, reason=reason)
    return inv


# ------------------------------------------------------------------ customer payments

def payment_unallocated(p: CustomerPayment) -> Decimal:
    return ZERO if p.voided else p.credited - (p.allocations.aggregate(t=Sum("amount"))["t"] or ZERO)


@transaction.atomic
def record_customer_payment(*, customer, date, cash_amount, account=None, withholding_amount=0, allocations=(),
                            contract=None, method="bank_transfer", transaction_reference="", notes="", actor="",
                            idempotency_key=None) -> CustomerPayment:
    """Records money received. `withholding_amount` is tax the customer deducted at source: it settles the invoice
    but is not cash. Any part not allocated stays visible as a customer advance."""
    cash, wht = money(cash_amount), money(withholding_amount)
    if cash < 0 or wht < 0 or cash + wht <= 0:
        raise BillingError("Enter the cash received and/or the withholding deducted.")
    if cash > 0 and account is None:
        raise BillingError("Choose the account that received the cash.")
    total_alloc, checked = ZERO, []
    for a in allocations:
        inv, amt = Invoice.objects.select_for_update().get(pk=a["invoice"].pk), money(a["amount"])
        if inv.contract.customer_id != customer.pk:
            raise BillingError(f"Invoice {inv.reference} belongs to a different customer.")
        if inv.status == InvoiceStatus.VOID:
            raise BillingError(f"Invoice {inv.reference} is void.")
        if amt <= 0 or amt > invoice_outstanding(inv):
            raise BillingError(f"Allocation {amt} to {inv.reference} must be between 0 and its outstanding balance {invoice_outstanding(inv)}.")
        total_alloc += amt
        checked.append((inv, amt))
    if total_alloc > cash + wht:
        raise BillingError(f"Allocated {total_alloc} is more than the amount received ({cash + wht}).")
    ref_contract = contract or (checked[0][0].contract if checked and len({i.contract_id for i, _ in checked}) == 1 else None)
    txn = None
    if cash > 0:
        txn = fin.post_transaction(account=account, direction="in", amount=cash, category_code="customer_receipt", date=date,
                                   actor=actor, description=f"Payment from {customer.name}",
                                   contract_reference=ref_contract.reference if ref_contract else "", idempotency_key=idempotency_key)
        existing = CustomerPayment.objects.filter(transaction=txn).first()
        if existing:  # idempotent replay
            return existing
    p = CustomerPayment.objects.create(
        reference=proc._next_ref(CustomerPayment, "RCT", date.year), customer=customer, contract=ref_contract, date=date,
        cash_amount=cash, withholding_amount=wht, account=account, method=method, transaction_reference=transaction_reference,
        transaction=txn, notes=notes)
    for inv, amt in checked:
        PaymentAllocation.objects.create(payment=p, invoice=inv, amount=amt)
    audit.log(actor, "customer_payment.recorded", "CustomerPayment", p.pk,
              after=dict(reference=p.reference, cash=str(cash), withholding=str(wht), allocated=str(total_alloc)))
    return p


@transaction.atomic
def allocate_payment(p: CustomerPayment, invoice: Invoice, amount, *, actor=""):
    """Apply an unallocated (advance) amount to an invoice later, keeping a clear allocation history."""
    p = CustomerPayment.objects.select_for_update().get(pk=p.pk)
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    amount = money(amount)
    if p.voided or invoice.status == InvoiceStatus.VOID:
        raise BillingError("Payment or invoice is void.")
    if invoice.contract.customer_id != p.customer_id:
        raise BillingError("Invoice belongs to a different customer.")
    if amount <= 0 or amount > payment_unallocated(p) or amount > invoice_outstanding(invoice):
        raise BillingError(f"Amount must be within the unallocated {payment_unallocated(p)} and the invoice balance {invoice_outstanding(invoice)}.")
    a = PaymentAllocation.objects.create(payment=p, invoice=invoice, amount=amount)
    audit.log(actor, "payment.allocated", "PaymentAllocation", a.pk, after=dict(payment=p.reference, invoice=invoice.reference, amount=str(amount)))
    return a


@transaction.atomic
def void_customer_payment(p: CustomerPayment, *, reason: str, actor=""):
    p = CustomerPayment.objects.select_for_update().get(pk=p.pk)
    if p.voided:
        raise BillingError("Payment already reversed.")
    if not reason.strip():
        raise BillingError("A reason is required.")
    if p.transaction_id:
        fin.void_transaction(p.transaction, reason=reason, actor=actor)
    p.voided, p.void_reason = True, reason
    p.save(update_fields=["voided", "void_reason", "updated_at"])
    audit.log(actor, "customer_payment.reversed", "CustomerPayment", p.pk, reason=reason)
    return p


# ------------------------------------------------------------------ expenses and tax payments

@transaction.atomic
def create_expense(*, date, category, description, amount, account, contract=None, tax_treatment="none", notes="",
                   actor="", confirm_duplicate=False, idempotency_key=None) -> Expense:
    """Operating expense. Goods bought from suppliers belong in Procurement, so a matching supplier payment is blocked
    unless you confirm it is genuinely a different cost (prevents counting a cost twice)."""
    if category not in ExpenseCategory.values:
        raise BillingError("Unknown expense category.")
    amount = money(amount)
    if amount <= 0:
        raise BillingError("Amount must be greater than zero.")
    if not confirm_duplicate:
        dup = SupplierPayment.objects.filter(voided=False, amount=amount, date=date)
        if contract:
            dup = dup.filter(procurement__contract=contract)
        if dup.exists():
            raise BillingError("A supplier payment with the same amount and date already exists. Procurement costs must not be "
                               "entered again as expenses. If this is a different cost, confirm it explicitly.")
    txn = fin.post_transaction(account=account, direction="out", amount=amount, category_code="expense", date=date, actor=actor,
                               description=f"{dict(ExpenseCategory.choices)[category]}: {description}"[:255],
                               contract_reference=contract.reference if contract else "", idempotency_key=idempotency_key)
    e = Expense.objects.create(reference=proc._next_ref(Expense, "EXP", date.year), date=date, category=category,
                               description=description, amount=amount, contract=contract, account=account,
                               tax_treatment=tax_treatment, transaction=txn, notes=notes)
    audit.log(actor, "expense.recorded", "Expense", e.pk, after=dict(reference=e.reference, amount=str(amount), category=category))
    return e


@transaction.atomic
def void_expense(e: Expense, *, reason: str, actor=""):
    e = Expense.objects.select_for_update().get(pk=e.pk)
    if e.voided:
        raise BillingError("Expense already reversed.")
    fin.void_transaction(e.transaction, reason=reason, actor=actor)
    e.voided, e.void_reason = True, reason
    e.save(update_fields=["voided", "void_reason", "updated_at"])
    return e


@transaction.atomic
def pay_tax(*, date, amount, account, tax_kind="vat_sales", reference="", notes="", actor="") -> TaxPayment:
    txn = fin.post_transaction(account=account, direction="out", amount=amount, category_code="tax_payment", date=date,
                               actor=actor, description=f"Tax payment ({tax_kind}) {reference}".strip())
    t = TaxPayment.objects.create(date=date, tax_kind=tax_kind, amount=money(amount), account=account, reference=reference,
                                  transaction=txn, notes=notes)
    audit.log(actor, "tax.paid", "TaxPayment", t.pk, after=dict(kind=tax_kind, amount=str(t.amount)))
    return t


@transaction.atomic
def void_tax_payment(t: TaxPayment, *, reason: str, actor=""):
    if t.voided:
        raise BillingError("Already reversed.")
    fin.void_transaction(t.transaction, reason=reason, actor=actor)
    t.voided, t.void_reason = True, reason
    t.save(update_fields=["voided", "void_reason", "updated_at"])
    return t


# ------------------------------------------------------------------ price revisions (Director confirmation)

@transaction.atomic
def revise_price(ci: ContractItem, *, new_price, confirmed_by="", note="", date=None, actor="") -> PriceRevision:
    """Record a revised selling price (e.g. after the Director confirms). Updates the product line for FUTURE invoices;
    already-issued invoices keep the price they were issued at."""
    new_price = money(new_price)
    if new_price < 0:
        raise BillingError("Price cannot be negative.")
    ci = ContractItem.objects.select_for_update().get(pk=ci.pk)
    if ci.contract.status in (ContractStatus.CANCELLED,):
        raise BillingError("Contract is cancelled.")
    rev = PriceRevision.objects.create(contract_item=ci, previous_price=ci.unit_selling_price, new_price=new_price,
                                       confirmed_by=confirmed_by, note=note, date=date or timezone.localdate())
    ci.unit_selling_price = new_price
    ci.save(update_fields=["unit_selling_price", "updated_at"])
    audit.log(actor, "price.revised", "ContractItem", ci.pk, before=dict(price=str(rev.previous_price)),
              after=dict(price=str(new_price), confirmed_by=confirmed_by), reason=note)
    return rev


# ------------------------------------------------------------------ profit share (owner-configured)

def share_split(amount: Decimal) -> dict | None:
    scheme = ShareScheme.objects.filter(is_active=True).prefetch_related("departments").first()
    if not scheme or amount <= 0:
        return None
    contractor = pct(amount, scheme.contractor_pct)
    remaining = amount - contractor
    depts = list(scheme.departments.all())
    rows = [dict(name=d.name, pct=str(d.pct), amount=str(pct(remaining, d.pct))) for d in depts]
    return {"scheme": scheme.name, "distributable": str(amount), "contractor_pct": str(scheme.contractor_pct),
            "contractor_amount": str(contractor), "remaining_for_departments": str(remaining), "departments": rows,
            "note": "A proposal calculated from the configured percentages. Nothing is posted automatically."}


@transaction.atomic
def set_share_scheme(*, name, contractor_pct, departments, actor="") -> ShareScheme:
    contractor_pct = Decimal(str(contractor_pct))
    total = sum((Decimal(str(d["pct"])) for d in departments), Decimal("0"))
    if not (0 <= contractor_pct <= 100):
        raise BillingError("Contractor percentage must be between 0 and 100.")
    if total > 100:
        raise BillingError(f"Department percentages add up to {total}%; they cannot exceed 100%.")
    ShareScheme.objects.filter(is_active=True).update(is_active=False)
    s = ShareScheme.objects.create(name=name, contractor_pct=contractor_pct, is_active=True)
    for d in departments:
        ShareDepartment.objects.create(scheme=s, name=d["name"], pct=Decimal(str(d["pct"])))
    audit.log(actor, "share_scheme.set", "ShareScheme", s.pk, after=dict(contractor_pct=str(contractor_pct), departments=len(departments)))
    return s


# ------------------------------------------------------------------ profitability

def contract_profitability(contract: Contract) -> dict:
    """Gross and net profit with a transparent breakdown. VAT collected is a tax liability (not revenue);
    withholding deducted by the customer is a tax prepayment (not an expense)."""
    invs = list(contract.invoices.filter(status=InvoiceStatus.ISSUED))
    revenue = sum((i.subtotal for i in invs), ZERO)
    vat_out = sum((i.vat_amount for i in invs), ZERO)
    invoiced = sum((i.total for i in invs), ZERO)
    collected = withheld = ZERO
    for a in PaymentAllocation.objects.filter(invoice__in=invs, payment__voided=False).select_related("payment"):
        collected += a.amount
        withheld += money(a.amount * a.payment.withholding_amount / a.payment.credited)
    pos = [po for po in contract.procurements.exclude(status=POStatus.CANCELLED)]
    procurement = sum((proc.po_total(po) for po in pos), ZERO)
    supplier_owed = sum((proc.po_outstanding(po) for po in pos), ZERO)
    exps = list(contract.expenses.filter(voided=False))
    by_cat = {}
    for e in exps:
        by_cat[e.category] = by_cat.get(e.category, ZERO) + e.amount
    financing_exp = by_cat.pop("financing", ZERO)
    interest = ZERO
    for a in contract.funding_allocations.filter(released=False, loan__isnull=False).select_related("loan"):
        interest += money(a.loan.interest_and_charges * a.amount / a.loan.principal)
    operating = sum(by_cat.values(), ZERO)
    financing = financing_exp + interest
    gross = revenue - procurement
    net = gross - operating - financing
    items = list(contract.items.all())
    est_cost = sum((i.estimated_total_cost for i in items), ZERO)
    est_rev = sum((i.total_selling for i in items), ZERO)
    progress = proc.contract_progress(contract)
    final = bool(items) and progress["all_delivered"] and invoiced > 0 and invoiced - collected <= 0 and supplier_owed <= 0
    margin = lambda v: str(money(v / revenue * 100)) if revenue else None  # noqa: E731
    return {
        "reference": contract.reference, "currency": contract.currency,
        "basis": "final" if final else "estimated",
        "basis_note": ("Delivered, fully paid and suppliers settled: figures are final." if final else
                       "Some deliveries, receipts, supplier payments or customer payments are still open: figures may change."),
        "contract_value": str(contract.contract_value), "invoiced_total": str(invoiced), "collected_total": str(collected),
        "revenue": str(revenue),
        "direct_procurement_cost": str(procurement),
        "gross_profit": str(gross), "gross_margin_pct": margin(gross),
        "operating_expenses": {k: str(v) for k, v in sorted(by_cat.items())}, "operating_expenses_total": str(operating),
        "financing_costs": {"expenses": str(financing_exp), "loan_interest_share": str(interest), "total": str(financing)},
        "net_profit": str(net), "net_margin_pct": margin(net),
        "budget_vs_actual": {"estimated_revenue": str(est_rev), "actual_revenue": str(revenue),
                             "estimated_procurement": str(est_cost), "actual_procurement": str(procurement),
                             "procurement_variance": str(procurement - est_cost)},
        "balances": {"outstanding_receivable": str(invoiced - collected), "outstanding_supplier_payments": str(supplier_owed),
                     "financing_outstanding": str(sum((fin.loan_outstanding(a.loan) * a.amount / a.loan.principal
                                                       for a in contract.funding_allocations.filter(released=False, loan__isnull=False).select_related("loan")), ZERO).quantize(Decimal("0.01")))},
        "tax": {"vat_collected_on_invoices": str(vat_out), "withholding_deducted_by_customer": str(withheld),
                "note": "VAT is owed to the tax authority and is not revenue. Withholding is a tax prepayment, not an expense; neither is subtracted from profit."},
        "profit_share": share_split(net),
    }


def quote_vs_invoice(contract: Contract) -> dict:
    """First quotation vs current price vs invoiced: profit and tax effect of price changes (recurring-task step 9)."""
    vat = active_rule(TaxKind.VAT_SALES)
    rate = vat.rate if vat else Decimal("0")
    rows, t_first, t_now, t_cost = [], ZERO, ZERO, ZERO
    for ci in contract.items.all():
        revs = list(ci.price_revisions.all())
        first = revs[0].previous_price if revs else ci.unit_selling_price
        q = ci.quantity_required
        first_rev, now_rev, cost = money(q * first), ci.total_selling, ci.estimated_total_cost
        inv_amt = InvoiceItem.objects.filter(contract_item=ci, invoice__status=InvoiceStatus.ISSUED).aggregate(t=Sum("amount"))["t"] or ZERO
        rows.append({"line_no": ci.line_no, "description": ci.description, "quantity": str(q), "first_quote_price": str(first),
                     "current_price": str(ci.unit_selling_price), "revisions": len(revs), "invoiced_amount": str(inv_amt),
                     "estimated_cost": str(cost), "profit_at_first_quote": str(first_rev - cost), "profit_at_current_price": str(now_rev - cost)})
        t_first += first_rev; t_now += now_rev; t_cost += cost
    return {"reference": contract.reference, "items": rows,
            "totals": {"first_quote_revenue": str(t_first), "current_revenue": str(t_now), "estimated_cost": str(t_cost),
                       "profit_at_first_quote": str(t_first - t_cost), "profit_at_current_price": str(t_now - t_cost),
                       "profit_change": str(t_now - t_first), "vat_rate_used": str(rate),
                       "vat_at_first_quote": str(pct(t_first, rate)), "vat_at_current_price": str(pct(t_now, rate)),
                       "vat_change": str(pct(t_now, rate) - pct(t_first, rate))}}


# ------------------------------------------------------------------ position, tax summary

def position_figures() -> dict:
    issued = Invoice.objects.filter(status=InvoiceStatus.ISSUED)
    receivables = sum((invoice_outstanding(i) for i in issued), ZERO)
    advances = sum((payment_unallocated(p) for p in CustomerPayment.objects.filter(voided=False)), ZERO)
    vat_due = (issued.aggregate(t=Sum("vat_amount"))["t"] or ZERO) - (
        TaxPayment.objects.filter(voided=False, tax_kind="vat_sales").aggregate(t=Sum("amount"))["t"] or ZERO)
    return {"receivables": receivables, "customer_advances": max(advances, ZERO), "vat_payable": max(vat_due, ZERO)}


def tax_summary(date_from=None, date_to=None) -> dict:
    def rng(qs, f="date"):
        if date_from:
            qs = qs.filter(**{f + "__gte": date_from})
        if date_to:
            qs = qs.filter(**{f + "__lte": date_to})
        return qs

    sales = rng(Invoice.objects.filter(status=InvoiceStatus.ISSUED))
    out_vat = money(sales.aggregate(t=Sum("vat_amount"))["t"] or ZERO)
    adjusted = [dict(invoice=i.reference, original=str(i.original_vat), adjusted=str(i.vat_amount), reason=i.vat_adjust_reason)
                for i in sales if i.vat_adjusted]
    prule = active_rule(TaxKind.VAT_PURCHASE)
    prate = prule.rate if prule else Decimal("0")
    inclusive = bool(prule and prule.prices_include_tax)
    exp_vat = ZERO
    for e in rng(Expense.objects.filter(voided=False, tax_treatment="vat_inclusive")):
        exp_vat += money(e.amount * prate / (100 + prate))
    po_base = sum((proc.po_total(po) for po in rng(Procurement.objects.exclude(status=POStatus.CANCELLED), "purchase_date")), ZERO)
    po_vat = money(po_base * prate / (100 + prate)) if inclusive else pct(po_base, prate)
    wht = money(rng(CustomerPayment.objects.filter(voided=False)).aggregate(t=Sum("withholding_amount"))["t"] or ZERO)
    paid = money(rng(TaxPayment.objects.filter(voided=False, tax_kind="vat_sales")).aggregate(t=Sum("amount"))["t"] or ZERO)
    input_vat = exp_vat + po_vat
    return {"period": {"from": str(date_from) if date_from else None, "to": str(date_to) if date_to else None},
            "output_vat_on_sales": str(out_vat), "taxable_sales": str(money(sales.aggregate(t=Sum("subtotal"))["t"] or ZERO)),
            "input_vat_expenses": str(exp_vat), "input_vat_procurement_estimate": str(po_vat),
            "input_vat_total_estimate": str(input_vat), "net_vat_estimate": str(out_vat - input_vat),
            "vat_payments_made": str(paid), "withholding_deducted_by_customers": str(wht),
            "manual_adjustments": adjusted,
            "assumptions": [f"Purchase VAT rate {prate}% ({'VAT-inclusive' if inclusive else 'VAT-exclusive'} supplier prices) is an estimate; "
                            "confirm against supplier invoices.", "Rates are owner-configured rules, not verified statutory rates."]}
