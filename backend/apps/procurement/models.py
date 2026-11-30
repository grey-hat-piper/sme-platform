"""Phase 3: suppliers, market-price research, contract-linked procurement, goods received,
supplier payments and partial deliveries.

No general inventory (PRD s.9): everything hangs off a contract product line (ContractItem).
A general stock module can later be added by pointing new tables at these records.
"""
from decimal import Decimal

from django.db import models
from django.db.models import Q

from apps.contracts.models import Contract, ContractItem, Document
from apps.core.models import TimeStamped
from apps.finance.models import FinancialAccount, FinancialTransaction

MONEY = dict(max_digits=14, decimal_places=2)
QTY = dict(max_digits=12, decimal_places=3)
CENT = Decimal("0.01")


class Supplier(TimeStamped):
    name = models.CharField(max_length=200, unique=True)
    contact_person = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    location = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class PriceRequirement(TimeStamped):
    """One thing we need to price (may exist before any contract). Holds several supplier quotations."""

    product_name = models.CharField(max_length=255)
    specifications = models.TextField(blank=True)
    brand = models.CharField(max_length=100, blank=True)
    quantity = models.DecimalField(**QTY)
    unit = models.CharField(max_length=30, default="pcs")
    contract_item = models.ForeignKey(ContractItem, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="price_requirements")
    # The OWNER chooses. The system never sets this by itself, and never picks the cheapest for you.
    preferred_quotation = models.ForeignKey("SupplierQuotation", null=True, blank=True, on_delete=models.SET_NULL,
                                            related_name="+")
    selection_reason = models.TextField(blank=True)
    selected_by = models.CharField(max_length=255, blank=True)
    selected_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name="req_qty_positive")]
        ordering = ["-created_at"]


class SupplierQuotation(TimeStamped):
    requirement = models.ForeignKey(PriceRequirement, on_delete=models.CASCADE, related_name="quotations")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="quotations")
    brand = models.CharField(max_length=100, blank=True)
    specifications = models.TextField(blank=True)  # what THIS supplier offers (may differ slightly)
    quoted_unit_price = models.DecimalField(**MONEY)
    quotation_date = models.DateField()
    valid_until = models.DateField(null=True, blank=True)
    transport_cost = models.DecimalField(default=0, **MONEY)
    additional_charges = models.DecimalField(default=0, **MONEY)
    notes = models.TextField(blank=True)
    document = models.ForeignKey(Document, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["quoted_unit_price", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(quoted_unit_price__gte=0), name="quote_price_nonneg"),
            models.CheckConstraint(condition=Q(transport_cost__gte=0) & Q(additional_charges__gte=0),
                                   name="quote_charges_nonneg"),
        ]

    @property
    def total_cost(self) -> Decimal:
        return (self.requirement.quantity * self.quoted_unit_price + self.transport_cost
                + self.additional_charges).quantize(CENT)


class POStatus(models.TextChoices):
    ORDERED = "ordered", "Ordered"
    CANCELLED = "cancelled", "Cancelled"


class Procurement(TimeStamped):
    """A purchase from one supplier for one contract. Status of receipt/payment is DERIVED, not stored."""

    reference = models.CharField(max_length=30, unique=True)
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="procurements")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="procurements")
    quotation = models.ForeignKey(SupplierQuotation, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    purchase_date = models.DateField()
    expected_delivery_date = models.DateField(null=True, blank=True)
    payment_due_date = models.DateField(null=True, blank=True)  # for supplier credit
    additional_charges = models.DecimalField(default=0, **MONEY)  # transport etc. billed by supplier
    status = models.CharField(max_length=10, choices=POStatus.choices, default=POStatus.ORDERED)
    cancel_reason = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-purchase_date", "-id"]
        constraints = [models.CheckConstraint(condition=Q(additional_charges__gte=0), name="po_charges_nonneg")]


class ProcurementItem(TimeStamped):
    procurement = models.ForeignKey(Procurement, on_delete=models.CASCADE, related_name="items")
    contract_item = models.ForeignKey(ContractItem, on_delete=models.PROTECT, related_name="procurement_items")
    quantity_ordered = models.DecimalField(**QTY)
    agreed_unit_price = models.DecimalField(**MONEY)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity_ordered__gt=0), name="poitem_qty_positive"),
            models.CheckConstraint(condition=Q(agreed_unit_price__gte=0), name="poitem_price_nonneg"),
            models.UniqueConstraint(fields=["procurement", "contract_item"], name="poitem_unique_per_po"),
        ]

    @property
    def line_total(self) -> Decimal:
        return (self.quantity_ordered * self.agreed_unit_price).quantize(CENT)


class GoodsReceipt(TimeStamped):
    procurement = models.ForeignKey(Procurement, on_delete=models.PROTECT, related_name="receipts")
    date = models.DateField()
    received_by = models.CharField(max_length=160, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    voided = models.BooleanField(default=False)
    void_reason = models.CharField(max_length=255, blank=True)


class GoodsReceiptItem(models.Model):
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="items")
    procurement_item = models.ForeignKey(ProcurementItem, on_delete=models.PROTECT, related_name="receipt_items")
    quantity_received = models.DecimalField(**QTY)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity_received__gt=0), name="receipt_qty_positive")]


class PaymentKind(models.TextChoices):
    DEPOSIT = "deposit", "Deposit"
    PART = "part", "Part payment"
    FINAL = "final", "Final payment"


class PaymentMethod(models.TextChoices):
    BANK = "bank_transfer", "Bank transfer"
    CASH = "cash", "Cash"
    MOBILE_MONEY = "mobile_money", "Mobile money"
    CHEQUE = "cheque", "Cheque"
    OTHER = "other", "Other"


class SupplierPayment(TimeStamped):
    procurement = models.ForeignKey(Procurement, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(**MONEY)
    date = models.DateField()
    kind = models.CharField(max_length=10, choices=PaymentKind.choices, default=PaymentKind.PART)
    method = models.CharField(max_length=16, choices=PaymentMethod.choices, default=PaymentMethod.BANK)
    account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="supplier_payments")
    transaction_reference = models.CharField(max_length=80, blank=True)  # bank/MoMo reference
    transaction = models.OneToOneField(FinancialTransaction, on_delete=models.PROTECT, related_name="supplier_payment")
    notes = models.CharField(max_length=255, blank=True)
    voided = models.BooleanField(default=False)
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["date", "id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="supplier_payment_positive")]


class DeliveryStatus(models.TextChoices):
    DELIVERED = "delivered", "Delivered"
    VOIDED = "voided", "Voided"


class Delivery(TimeStamped):
    reference = models.CharField(max_length=30, unique=True)
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="deliveries")
    date = models.DateField()
    destination = models.CharField(max_length=255, blank=True)
    recipient = models.CharField(max_length=160, blank=True)  # receiving officer
    notes = models.TextField(blank=True)
    signed_document = models.ForeignKey(Document, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=10, choices=DeliveryStatus.choices, default=DeliveryStatus.DELIVERED)
    void_reason = models.CharField(max_length=255, blank=True)
    excess_authorised = models.BooleanField(default=False)
    excess_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-id"]


class DeliveryItem(models.Model):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name="items")
    contract_item = models.ForeignKey(ContractItem, on_delete=models.PROTECT, related_name="delivery_items")
    quantity_delivered = models.DecimalField(**QTY)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity_delivered__gt=0), name="delivery_qty_positive")]
