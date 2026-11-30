"""Phase 2: customers, contracts, contract product lines, documents, funding allocation.

Procurement / delivery progress per product line (quantity purchased, received,
delivered) arrives in Phase 3 as separate tables linked to ContractItem, so the
procurement module can be added without changing these models.
"""
from decimal import Decimal

from django.db import models
from django.db.models import Q

from apps.core.models import TimeStamped
from apps.finance.models import FundingContribution, Loan

MONEY = dict(max_digits=14, decimal_places=2)
QTY = dict(max_digits=12, decimal_places=3)


class CustomerCategory(models.TextChoices):
    GOVERNMENT = "government", "Government institution / ministry"
    MMDA = "mmda", "MMDA (Metropolitan, Municipal or District Assembly)"
    PRIVATE = "private", "Private company / corporate organisation"


class Customer(TimeStamped):
    name = models.CharField(max_length=200, unique=True)
    category = models.CharField(max_length=12, choices=CustomerCategory.choices)
    contact_person = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    tax_id = models.CharField(max_length=60, blank=True)
    gifmis_reference = models.CharField(max_length=80, blank=True)  # records only; no GIFMIS integration
    payment_terms = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ContractStatus(models.TextChoices):
    DRAFT = "draft", "Draft / estimate"
    ACTIVE = "active", "Active"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


# Allowed status moves; anything else is rejected by the service layer.
STATUS_TRANSITIONS = {
    "draft": {"active", "cancelled"},
    "active": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


class Contract(TimeStamped):
    reference = models.CharField(max_length=40, unique=True)  # SME-YYYY-NNN unless the owner supplies one
    customer_reference = models.CharField(max_length=80, blank=True)  # customer's own PO / contract number
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="contracts")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    contract_date = models.DateField()
    expected_completion_date = models.DateField(null=True, blank=True)
    contract_value = models.DecimalField(default=0, **MONEY)
    currency = models.CharField(max_length=3, default="GHS")
    status = models.CharField(max_length=12, choices=ContractStatus.choices, default=ContractStatus.DRAFT)

    class Meta:
        ordering = ["-contract_date", "-id"]
        constraints = [models.CheckConstraint(condition=Q(contract_value__gte=0), name="contract_value_nonneg")]
        indexes = [models.Index(fields=["status"])]

    @property
    def category(self):
        return self.customer.category  # always derived: never drifts from the customer

    def __str__(self):
        return f"{self.reference} {self.title}"


class ContractItem(TimeStamped):
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name="items")
    line_no = models.PositiveIntegerField()
    description = models.CharField(max_length=255)
    specifications = models.TextField(blank=True)
    brand = models.CharField(max_length=100, blank=True)
    quantity_required = models.DecimalField(**QTY)
    unit = models.CharField(max_length=30, default="pcs")
    estimated_unit_cost = models.DecimalField(default=0, **MONEY)  # budgeted procurement price
    unit_selling_price = models.DecimalField(default=0, **MONEY)

    class Meta:
        ordering = ["contract_id", "line_no"]
        constraints = [
            models.UniqueConstraint(fields=["contract", "line_no"], name="item_line_unique_per_contract"),
            models.CheckConstraint(condition=Q(quantity_required__gt=0), name="item_qty_positive"),
            models.CheckConstraint(condition=Q(estimated_unit_cost__gte=0) & Q(unit_selling_price__gte=0),
                                   name="item_prices_nonneg"),
        ]

    @property
    def total_selling(self) -> Decimal:
        return (self.quantity_required * self.unit_selling_price).quantize(Decimal("0.01"))

    @property
    def estimated_total_cost(self) -> Decimal:
        return (self.quantity_required * self.estimated_unit_cost).quantize(Decimal("0.01"))


class DocType(models.TextChoices):
    CONTRACT = "contract", "Contract"
    PURCHASE_ORDER = "purchase_order", "Purchase order"
    QUOTATION = "quotation", "Supplier quotation"
    MARKET_REPORT = "market_report", "Market price report"
    INVOICE = "invoice", "Invoice"
    RECEIPT = "receipt", "Receipt"
    DELIVERY_NOTE = "delivery_note", "Delivery note"
    PAYMENT_EVIDENCE = "payment_evidence", "Payment evidence"
    BANK_STATEMENT = "bank_statement", "Bank statement"
    GIFMIS = "gifmis", "GIFMIS correspondence"
    OTHER = "other", "Other"


class Document(TimeStamped):
    """Metadata only. The file lives in a PRIVATE Supabase Storage bucket; access is by signed URL."""

    doc_type = models.CharField(max_length=20, choices=DocType.choices, default=DocType.OTHER)
    title = models.CharField(max_length=200)
    storage_path = models.CharField(max_length=500, unique=True)
    original_filename = models.CharField(max_length=255, blank=True)
    content_type = models.CharField(max_length=100, blank=True)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    contract = models.ForeignKey(Contract, null=True, blank=True, on_delete=models.PROTECT, related_name="documents")
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.PROTECT, related_name="documents")
    notes = models.TextField(blank=True)
    uploaded_by = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]


class FundingKind(models.TextChoices):
    FUNDING = "funding", "Owner funding / retained profit"
    LOAN = "loan", "Loan (company or personal)"
    # supplier credit is added with procurement in Phase 3


class ContractFundingAllocation(TimeStamped):
    """Records how much of a funding pot or loan was put into a contract.

    Money is NOT moved here (it is already in the cash book); this is an allocation
    of money that already exists, so it can never create income or double-count cash.
    """

    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="funding_allocations")
    funding = models.ForeignKey(FundingContribution, null=True, blank=True, on_delete=models.PROTECT,
                                related_name="allocations")
    loan = models.ForeignKey(Loan, null=True, blank=True, on_delete=models.PROTECT, related_name="allocations")
    amount = models.DecimalField(**MONEY)
    date = models.DateField()
    notes = models.CharField(max_length=255, blank=True)
    released = models.BooleanField(default=False)  # un-allocated (kept for history, not counted)
    released_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="alloc_amount_positive"),
            models.CheckConstraint(
                condition=(Q(funding__isnull=False, loan__isnull=True) | Q(funding__isnull=True, loan__isnull=False)),
                name="alloc_exactly_one_source"),
        ]
