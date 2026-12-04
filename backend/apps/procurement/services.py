from decimal import Decimal

from django.db import transaction
from django.db.models import Max, Sum
from django.utils import timezone

from apps.contracts.models import Contract, ContractItem, ContractStatus
from apps.core import audit
from apps.finance import services as fin
from apps.finance.services import FinanceError, money

from .models import (
    Delivery, DeliveryItem, DeliveryStatus, GoodsReceipt, GoodsReceiptItem, POStatus, PriceRequirement, Procurement,
    ProcurementItem, SupplierPayment,
)

ZERO = Decimal("0.00")
QZERO = Decimal("0.000")


class ProcurementError(FinanceError):
    """Business-rule violation in procurement/delivery (HTTP 400)."""


def qty(v) -> Decimal:
    try:
        d = Decimal(str(v)).quantize(Decimal("0.001"))
    except Exception:
        raise ProcurementError(f"Invalid quantity: {v!r}")
    if d <= 0:
        raise ProcurementError("Quantity must be greater than zero.")
    return d


def _next_ref(model, prefix_code: str, year: int) -> str:
    prefix = f"{prefix_code}-{year}-"
    last = model.objects.filter(reference__startswith=prefix).aggregate(m=Max("reference"))["m"]
    tail = last.rsplit("-", 1)[1] if last else "0"
    return f"{prefix}{(int(tail) if tail.isdigit() else 0) + 1:03d}"


def _require_active(contract: Contract):
    if contract.status != ContractStatus.ACTIVE:
        raise ProcurementError(f"Contract {contract.reference} must be active (it is {contract.status}).")


# ------------------------------------------------------------ price comparison

def compare_quotations(req: PriceRequirement) -> dict:
    """Lowest / highest / average and differences. Pure information: it NEVER selects a supplier."""
    quotes = list(req.quotations.select_related("supplier"))
    if not quotes:
        return {"requirement": req.id, "options": [], "stats": None, "preferred_quotation": None,
                "estimated_total_procurement_cost": None, "note": "No quotations yet."}
    prices = [q.quoted_unit_price for q in quotes]
    totals = [q.total_cost for q in quotes]
    low_p, low_t = min(prices), min(totals)
    options = []
    for q in sorted(quotes, key=lambda q: (q.total_cost, q.id)):
        options.append({
            "quotation": q.id, "supplier": q.supplier.name, "supplier_location": q.supplier.location,
            "supplier_phone": q.supplier.phone, "brand": q.brand or req.brand,
            "quoted_unit_price": str(q.quoted_unit_price), "transport_cost": str(q.transport_cost),
            "additional_charges": str(q.additional_charges), "total_cost": str(q.total_cost),
            "difference_from_lowest_total": str(q.total_cost - low_t),
            "is_lowest_unit_price": q.quoted_unit_price == low_p, "is_lowest_total": q.total_cost == low_t,
            "quotation_date": str(q.quotation_date), "valid_until": str(q.valid_until) if q.valid_until else None,
            "is_expired": bool(q.valid_until and q.valid_until < timezone.localdate()),
            "is_preferred": req.preferred_quotation_id == q.id,
        })
    preferred = next((o for o in options if o["is_preferred"]), None)
    return {
        "requirement": req.id, "product_name": req.product_name, "quantity": str(req.quantity), "unit": req.unit,
        "options": options,
        "stats": {
            "lowest_unit_price": str(low_p), "highest_unit_price": str(max(prices)),
            "average_unit_price": str(money(sum(prices) / len(prices))),
            "unit_price_spread": str(max(prices) - low_p),
            "lowest_total_cost": str(low_t), "highest_total_cost": str(max(totals)),
            "average_total_cost": str(money(sum(totals) / len(totals))),
        },
        "preferred_quotation": preferred["quotation"] if preferred else None,
        "selection_reason": req.selection_reason,
        "estimated_total_procurement_cost": preferred["total_cost"] if preferred else None,
        "note": "The cheapest quote is not selected automatically. The owner chooses the supplier and records why.",
    }


@transaction.atomic
def select_supplier(req: PriceRequirement, quotation, *, reason: str, actor=""):
    if quotation.requirement_id != req.pk:
        raise ProcurementError("That quotation belongs to a different requirement.")
    if not reason or not reason.strip():
        raise ProcurementError("Record why this supplier was selected.")
    before = req.preferred_quotation_id
    req.preferred_quotation, req.selection_reason = quotation, reason.strip()
    req.selected_by, req.selected_at = str(actor), timezone.now()
    req.save(update_fields=["preferred_quotation", "selection_reason", "selected_by", "selected_at", "updated_at"])
    audit.log(actor, "supplier.selected", "PriceRequirement", req.pk,
              before=dict(quotation=before), after=dict(quotation=quotation.pk, supplier=quotation.supplier.name), reason=reason)
    return req


# ------------------------------------------------------------ procurement totals

def po_total(po: Procurement) -> Decimal:
    return sum((i.line_total for i in po.items.all()), ZERO) + po.additional_charges


def po_paid(po: Procurement) -> Decimal:
    return po.payments.filter(voided=False).aggregate(t=Sum("amount"))["t"] or ZERO


def po_outstanding(po: Procurement) -> Decimal:
    return po_total(po) - po_paid(po)


def received_qty(pi: ProcurementItem) -> Decimal:
    return GoodsReceiptItem.objects.filter(procurement_item=pi, receipt__voided=False).aggregate(
        t=Sum("quantity_received"))["t"] or QZERO


def po_summary(po: Procurement) -> dict:
    total, paid = po_total(po), po_paid(po)
    items = list(po.items.select_related("contract_item"))
    ordered = sum((i.quantity_ordered for i in items), QZERO)
    received = sum((received_qty(i) for i in items), QZERO)
    if po.status == POStatus.CANCELLED:
        pay_status, rec_status = "cancelled", "cancelled"
    else:
        pay_status = "paid" if paid >= total and total > 0 else "partially_paid" if paid > 0 else "unpaid"
        rec_status = "received" if received >= ordered else "partially_received" if received > 0 else "awaiting_receipt"
    overdue = bool(po.payment_due_date and po.payment_due_date < timezone.localdate()
                   and total - paid > 0 and po.status != POStatus.CANCELLED)
    return {"total_cost": str(total), "amount_paid": str(paid), "outstanding_balance": str(total - paid),
            "payment_status": pay_status, "receipt_status": rec_status, "payment_overdue": overdue,
            "quantity_ordered": str(ordered), "quantity_received": str(received)}


def ordered_for(contract_item: ContractItem, exclude_po=None) -> Decimal:
    qs = ProcurementItem.objects.filter(contract_item=contract_item).exclude(procurement__status=POStatus.CANCELLED)
    if exclude_po:
        qs = qs.exclude(procurement=exclude_po)
    return qs.aggregate(t=Sum("quantity_ordered"))["t"] or QZERO


def received_for(contract_item: ContractItem) -> Decimal:
    return GoodsReceiptItem.objects.filter(procurement_item__contract_item=contract_item, receipt__voided=False).exclude(
        receipt__procurement__status=POStatus.CANCELLED).aggregate(t=Sum("quantity_received"))["t"] or QZERO


def delivered_for(contract_item: ContractItem) -> Decimal:
    return DeliveryItem.objects.filter(contract_item=contract_item, delivery__status=DeliveryStatus.DELIVERED).aggregate(
        t=Sum("quantity_delivered"))["t"] or QZERO


# ------------------------------------------------------------ procurement execution

@transaction.atomic
def create_procurement(*, contract, supplier, purchase_date, items, actor="", authorise_excess=False,
                       excess_reason="", additional_charges=0, **fields) -> Procurement:
    """items: [{contract_item, quantity_ordered, agreed_unit_price}]. Must be tied to an ACTIVE contract."""
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    _require_active(contract)
    if not items:
        raise ProcurementError("Add at least one product to the procurement.")
    if not supplier.is_active:
        raise ProcurementError("Supplier is inactive.")
    seen = set()
    for it in items:
        ci = it["contract_item"]
        if ci.contract_id != contract.pk:
            raise ProcurementError(f"'{ci.description}' is not a product line of contract {contract.reference}.")
        if ci.pk in seen:
            raise ProcurementError("Each product can appear once per procurement.")
        seen.add(ci.pk)
        q = qty(it["quantity_ordered"])
        if ordered_for(ci) + q > ci.quantity_required:
            if not (authorise_excess and excess_reason.strip()):
                raise ProcurementError(
                    f"Ordering {q} of '{ci.description}' exceeds the contract quantity "
                    f"({ci.quantity_required}; already ordered {ordered_for(ci)}). Authorise the excess with a reason to continue.")
    po = Procurement.objects.create(
        reference=_next_ref(Procurement, "PO", purchase_date.year), contract=contract, supplier=supplier,
        purchase_date=purchase_date, additional_charges=money(additional_charges), **fields)
    for it in items:
        ProcurementItem.objects.create(procurement=po, contract_item=it["contract_item"],
                                       quantity_ordered=qty(it["quantity_ordered"]),
                                       agreed_unit_price=money(it["agreed_unit_price"]))
    audit.log(actor, "procurement.created", "Procurement", po.pk,
              after=dict(reference=po.reference, supplier=supplier.name, total=str(po_total(po)),
                         excess_authorised=bool(authorise_excess), excess_reason=excess_reason))
    return po


@transaction.atomic
def cancel_procurement(po: Procurement, *, reason: str, actor=""):
    po = Procurement.objects.select_for_update().get(pk=po.pk)
    if not reason.strip():
        raise ProcurementError("A reason is required to cancel a procurement.")
    if po.status == POStatus.CANCELLED:
        raise ProcurementError("Already cancelled.")
    if po.payments.filter(voided=False).exists():
        raise ProcurementError("Reverse the supplier payments before cancelling this procurement.")
    if GoodsReceiptItem.objects.filter(receipt__procurement=po, receipt__voided=False).exists():
        raise ProcurementError("Void the goods receipts before cancelling this procurement.")
    po.status, po.cancel_reason = POStatus.CANCELLED, reason
    po.save(update_fields=["status", "cancel_reason", "updated_at"])
    audit.log(actor, "procurement.cancelled", "Procurement", po.pk, reason=reason)
    return po


@transaction.atomic
def receive_goods(po: Procurement, *, date, items, received_by="", notes="", actor="") -> GoodsReceipt:
    """items: [{procurement_item, quantity_received}]. Cannot receive more than was ordered."""
    po = Procurement.objects.select_for_update().get(pk=po.pk)
    if po.status == POStatus.CANCELLED:
        raise ProcurementError("This procurement is cancelled.")
    if not items:
        raise ProcurementError("Enter at least one received quantity.")
    r = GoodsReceipt.objects.create(procurement=po, date=date, received_by=received_by, notes=notes)
    for it in items:
        pi, q = it["procurement_item"], qty(it["quantity_received"])
        if pi.procurement_id != po.pk:
            raise ProcurementError("Product is not part of this procurement.")
        already = received_qty(pi)
        if already + q > pi.quantity_ordered:
            raise ProcurementError(
                f"Cannot receive {q} of '{pi.contract_item.description}': ordered {pi.quantity_ordered}, "
                f"already received {already}.")
        GoodsReceiptItem.objects.create(receipt=r, procurement_item=pi, quantity_received=q)
    audit.log(actor, "goods.received", "GoodsReceipt", r.pk, after=dict(procurement=po.reference, date=str(date)))
    return r


@transaction.atomic
def void_receipt(r: GoodsReceipt, *, reason: str, actor=""):
    r = GoodsReceipt.objects.select_for_update().get(pk=r.pk)
    if r.voided:
        raise ProcurementError("Receipt already voided.")
    if not reason.strip():
        raise ProcurementError("A reason is required.")
    r.voided, r.void_reason = True, reason
    r.save(update_fields=["voided", "void_reason", "updated_at"])
    for ri in r.items.select_related("procurement_item__contract_item"):  # never leave delivered > received
        ci = ri.procurement_item.contract_item
        if received_for(ci) < delivered_for(ci):
            raise ProcurementError(f"Cannot void: more of '{ci.description}' has been delivered than would remain received.")
    audit.log(actor, "goods.receipt_voided", "GoodsReceipt", r.pk, reason=reason)
    return r


# ------------------------------------------------------------ supplier payments

@transaction.atomic
def pay_supplier(po: Procurement, *, amount, date, account, kind="part", method="bank_transfer",
                 transaction_reference="", notes="", actor="", idempotency_key=None) -> SupplierPayment:
    """Pays through the cash book (category supplier_payment). Cannot overpay; supports deposits and instalments."""
    po = Procurement.objects.select_for_update().get(pk=po.pk)
    if po.status == POStatus.CANCELLED:
        raise ProcurementError("This procurement is cancelled.")
    if idempotency_key:
        existing = SupplierPayment.objects.filter(transaction__idempotency_key=idempotency_key).first()
        if existing:
            return existing
    amount = money(amount)
    outstanding = po_outstanding(po)
    if amount <= 0:
        raise ProcurementError("Payment must be greater than zero.")
    if amount > outstanding:
        raise ProcurementError(f"Payment {amount} exceeds the outstanding balance {outstanding}.")
    txn = fin.post_transaction(
        account=account, direction="out", amount=amount, category_code="supplier_payment", date=date, actor=actor,
        description=f"{po.reference} - {po.supplier.name}", contract_reference=po.contract.reference,
        idempotency_key=idempotency_key)
    p = SupplierPayment.objects.create(procurement=po, amount=amount, date=date, kind=kind, method=method,
                                       account=account, transaction_reference=transaction_reference,
                                       transaction=txn, notes=notes)
    audit.log(actor, "supplier_payment.made", "SupplierPayment", p.pk,
              after=dict(procurement=po.reference, amount=str(amount), txn=txn.reference))
    return p


@transaction.atomic
def void_payment(p: SupplierPayment, *, reason: str, actor=""):
    p = SupplierPayment.objects.select_for_update().get(pk=p.pk)
    if p.voided:
        raise ProcurementError("Payment already reversed.")
    fin.void_transaction(p.transaction, reason=reason, actor=actor)  # raises if reason blank
    p.voided, p.void_reason = True, reason
    p.save(update_fields=["voided", "void_reason", "updated_at"])
    audit.log(actor, "supplier_payment.reversed", "SupplierPayment", p.pk, reason=reason)
    return p


def supplier_balances() -> list[dict]:
    rows = {}
    for po in Procurement.objects.exclude(status=POStatus.CANCELLED).select_related("supplier"):
        out = po_outstanding(po)
        r = rows.setdefault(po.supplier_id, dict(supplier=po.supplier.name, supplier_id=po.supplier_id,
                                                 total_purchases=ZERO, paid=ZERO, outstanding=ZERO, overdue=ZERO))
        r["total_purchases"] += po_total(po)
        r["paid"] += po_paid(po)
        r["outstanding"] += out
        if po.payment_due_date and po.payment_due_date < timezone.localdate():
            r["overdue"] += out
    return [{k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items()} for r in rows.values()]


def total_supplier_payables() -> Decimal:
    return sum((po_outstanding(po) for po in Procurement.objects.exclude(status=POStatus.CANCELLED)), ZERO)


# ------------------------------------------------------------ deliveries

@transaction.atomic
def create_delivery(*, contract, date, items, actor="", authorise_excess=False, excess_reason="", **fields) -> Delivery:
    """items: [{contract_item, quantity_delivered}]. Delivery may happen before payment (rule 6)."""
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    _require_active(contract)
    if not items:
        raise ProcurementError("Add at least one delivered product.")
    seen = set()
    for it in items:
        ci, q = it["contract_item"], qty(it["quantity_delivered"])
        if ci.contract_id != contract.pk:
            raise ProcurementError(f"'{ci.description}' is not on contract {contract.reference}.")
        if ci.pk in seen:
            raise ProcurementError("Each product can appear once per delivery.")
        seen.add(ci.pk)
        delivered = delivered_for(ci)
        problems = []
        if delivered + q > ci.quantity_required:
            problems.append(f"exceeds the contract quantity {ci.quantity_required} (already delivered {delivered})")
        if delivered + q > received_for(ci):
            problems.append(f"exceeds goods received so far ({received_for(ci)})")
        if problems and not (authorise_excess and excess_reason.strip()):
            raise ProcurementError(f"Delivering {q} of '{ci.description}' " + " and ".join(problems)
                                   + ". Authorise the excess with a reason to continue.")
    d = Delivery.objects.create(reference=_next_ref(Delivery, "DEL", date.year), contract=contract, date=date,
                                excess_authorised=bool(authorise_excess), excess_reason=excess_reason, **fields)
    for it in items:
        DeliveryItem.objects.create(delivery=d, contract_item=it["contract_item"], quantity_delivered=qty(it["quantity_delivered"]))
    audit.log(actor, "delivery.recorded", "Delivery", d.pk,
              after=dict(reference=d.reference, contract=contract.reference, excess_authorised=bool(authorise_excess)))
    return d


@transaction.atomic
def void_delivery(d: Delivery, *, reason: str, actor=""):
    d = Delivery.objects.select_for_update().get(pk=d.pk)
    if d.status == DeliveryStatus.VOIDED:
        raise ProcurementError("Delivery already voided.")
    if not reason.strip():
        raise ProcurementError("A reason is required.")
    d.status, d.void_reason = DeliveryStatus.VOIDED, reason
    d.save(update_fields=["status", "void_reason", "updated_at"])
    audit.log(actor, "delivery.voided", "Delivery", d.pk, reason=reason)
    return d


def delivery_note(d: Delivery) -> dict:
    return {
        "reference": d.reference, "status": d.status, "date": str(d.date), "contract": d.contract.reference,
        "contract_title": d.contract.title, "customer": d.contract.customer.name, "destination": d.destination,
        "recipient": d.recipient, "notes": d.notes,
        "items": [dict(line_no=i.contract_item.line_no, description=i.contract_item.description,
                       specifications=i.contract_item.specifications, unit=i.contract_item.unit,
                       quantity_delivered=str(i.quantity_delivered)) for i in d.items.select_related("contract_item")],
    }


# ------------------------------------------------------------ outstanding quantities

def contract_progress(contract: Contract) -> dict:
    """Per product: required, ordered, received, delivered and what is outstanding (PRD s.10)."""
    q3 = lambda d: str(Decimal(d).quantize(Decimal("0.001")))  # noqa: E731
    rows = []
    for ci in contract.items.all():
        ordered, received, delivered = ordered_for(ci), received_for(ci), delivered_for(ci)
        pos = ProcurementItem.objects.filter(contract_item=ci).exclude(procurement__status=POStatus.CANCELLED)
        actual_cost = sum((p.line_total for p in pos), ZERO)
        rows.append({
            "contract_item": ci.id, "line_no": ci.line_no, "description": ci.description, "unit": ci.unit,
            "quantity_required": q3(ci.quantity_required), "quantity_ordered": q3(ordered),
            "quantity_received": q3(received), "quantity_delivered": q3(delivered),
            "outstanding_to_deliver": q3(ci.quantity_required - delivered),
            "still_to_order": q3(max(ci.quantity_required - ordered, QZERO)),
            "awaiting_receipt": q3(ordered - received), "received_not_delivered": q3(received - delivered),
            "actual_procurement_cost": str(actual_cost), "estimated_cost": str(ci.estimated_total_cost),
            "fully_delivered": delivered >= ci.quantity_required,
        })
    return {"contract": contract.reference, "items": rows,
            "all_delivered": bool(rows) and all(r["fully_delivered"] for r in rows)}
