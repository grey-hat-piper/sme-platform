"""Phase 4: tax rules, invoices, customer payments + allocations, expenses, tax payments, price revisions, profit share.
Money is Decimal(14,2). Rates are CONFIGURATION (TaxRule), snapshotted on each invoice so history never changes."""
from decimal import Decimal

from django.db import models
from django.db.models import Q

from apps.contracts.models import Contract, ContractItem, Customer
from apps.core.models import TimeStamped
from apps.finance.models import FinancialAccount, FinancialTransaction

MONEY = dict(max_digits=14, decimal_places=2)
QTY = dict(max_digits=12, decimal_places=3)
RATE = dict(max_digits=6, decimal_places=3)


class TaxKind(models.TextChoices):
    VAT_SALES = "vat_sales", "VAT on sales"
    VAT_PURCHASE = "vat_purchase", "VAT on purchases"
    WITHHOLDING = "withholding", "Withholding tax (deducted by customer)"


class TaxRule(TimeStamped):
    kind = models.CharField(max_length=14, choices=TaxKind.choices)
    name = models.CharField(max_length=120)
    rate = models.DecimalField(**RATE)  # percent, e.g. 20.000
    base = models.CharField(max_length=8, choices=[("subtotal", "Invoice subtotal"), ("total", "Subtotal + VAT")],
                            default="subtotal")  # withholding base
    prices_include_tax = models.BooleanField(default=False)  # purchases: are supplier prices VAT-inclusive?
    is_active = models.BooleanField(default=False)
    effective_from = models.DateField(null=True, blank=True)
    source_note = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(rate__gte=0) & Q(rate__lte=100), name="taxrule_rate_pct")]


class InvoiceStatus(models.TextChoices):
    ISSUED = "issued", "Issued"
    VOID = "void", "Void"


class Invoice(TimeStamped):
    reference = models.CharField(max_length=30, unique=True)
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="invoices")
    customer_invoice_ref = models.CharField(max_length=80, blank=True)
    date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    payment_terms = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=8, choices=InvoiceStatus.choices, default=InvoiceStatus.ISSUED)
    notes = models.TextField(blank=True)
    # snapshots of the rules in force when issued
    vat_rate = models.DecimalField(default=0, **RATE)
    withholding_rate = models.DecimalField(default=0, **RATE)
    withholding_base = models.CharField(max_length=8, default="subtotal")
    subtotal = models.DecimalField(default=0, **MONEY)
    original_vat = models.DecimalField(default=0, **MONEY)  # as calculated
    vat_amount = models.DecimalField(default=0, **MONEY)  # as used (differs only after a manual adjustment)
    vat_adjust_reason = models.CharField(max_length=255, blank=True)
    vat_adjusted_by = models.CharField(max_length=255, blank=True)
    withholding_expected = models.DecimalField(default=0, **MONEY)
    total = models.DecimalField(default=0, **MONEY)
    excess_reason = models.CharField(max_length=255, blank=True)
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [models.CheckConstraint(condition=Q(total__gte=0), name="invoice_total_nonneg")]

    @property
    def vat_adjusted(self) -> bool:
        return self.vat_amount != self.original_vat


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    contract_item = models.ForeignKey(ContractItem, null=True, blank=True, on_delete=models.PROTECT, related_name="invoice_items")
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(**QTY)
    unit_price = models.DecimalField(**MONEY)
    amount = models.DecimalField(**MONEY)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0) & Q(unit_price__gte=0), name="invitem_positive")]


class PayMethod(models.TextChoices):
    BANK = "bank_transfer", "Bank transfer"
    CASH = "cash", "Cash"
    MOBILE_MONEY = "mobile_money", "Mobile money"
    CHEQUE = "cheque", "Cheque"
    GIFMIS = "gifmis", "Government payment (GIFMIS)"
    OTHER = "other", "Other"


class CustomerPayment(TimeStamped):
    reference = models.CharField(max_length=30, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="payments")
    contract = models.ForeignKey(Contract, null=True, blank=True, on_delete=models.PROTECT, related_name="customer_payments")
    date = models.DateField()
    cash_amount = models.DecimalField(default=0, **MONEY)  # money that actually reached our account
    withholding_amount = models.DecimalField(default=0, **MONEY)  # deducted by the customer, not cash
    account = models.ForeignKey(FinancialAccount, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    method = models.CharField(max_length=14, choices=PayMethod.choices, default=PayMethod.BANK)
    transaction_reference = models.CharField(max_length=80, blank=True)
    transaction = models.OneToOneField(FinancialTransaction, null=True, blank=True, on_delete=models.PROTECT, related_name="customer_payment")
    receipt_path = models.CharField(max_length=500, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    voided = models.BooleanField(default=False)
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(cash_amount__gte=0) & Q(withholding_amount__gte=0), name="custpay_nonneg"),
            models.CheckConstraint(condition=Q(cash_amount__gt=0) | Q(withholding_amount__gt=0), name="custpay_something"),
        ]

    @property
    def credited(self) -> Decimal:
        return self.cash_amount + self.withholding_amount


class PaymentAllocation(TimeStamped):
    payment = models.ForeignKey(CustomerPayment, on_delete=models.PROTECT, related_name="allocations")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="allocations")
    amount = models.DecimalField(**MONEY)  # credited against the invoice (cash + withholding share)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="alloc_pay_positive")]


class ExpenseCategory(models.TextChoices):
    TRANSPORT = "transport", "Transportation"
    FUEL = "fuel", "Fuel"
    DELIVERY = "delivery", "Delivery"
    LABOUR = "labour", "Labour"
    COMMUNICATION = "communication", "Communication"
    ADMIN = "admin", "Administrative"
    BANK_CHARGES = "bank_charges", "Banking charges"
    FINANCING = "financing", "Financing costs"
    CONTRACT_MISC = "contract_misc", "Contract miscellaneous"
    OTHER = "other", "Other"


class Expense(TimeStamped):
    reference = models.CharField(max_length=30, unique=True)
    date = models.DateField()
    category = models.CharField(max_length=14, choices=ExpenseCategory.choices)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(**MONEY)
    contract = models.ForeignKey(Contract, null=True, blank=True, on_delete=models.PROTECT, related_name="expenses")
    account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="+")
    tax_treatment = models.CharField(max_length=14, default="none", choices=[("none", "No VAT"), ("vat_inclusive", "Amount includes VAT")])
    receipt_path = models.CharField(max_length=500, blank=True)
    transaction = models.OneToOneField(FinancialTransaction, on_delete=models.PROTECT, related_name="expense")
    notes = models.CharField(max_length=255, blank=True)
    voided = models.BooleanField(default=False)
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="expense_positive")]


class TaxPayment(TimeStamped):
    """Remittance of VAT (or other tax) to the revenue authority; reduces the VAT payable."""

    date = models.DateField()
    tax_kind = models.CharField(max_length=14, default="vat_sales")
    amount = models.DecimalField(**MONEY)
    account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="+")
    reference = models.CharField(max_length=80, blank=True)
    transaction = models.OneToOneField(FinancialTransaction, on_delete=models.PROTECT, related_name="tax_payment")
    notes = models.CharField(max_length=255, blank=True)
    voided = models.BooleanField(default=False)
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="taxpay_positive")]


class PriceRevision(TimeStamped):
    """Director-confirmed (or any later) change to a product's selling price. History is never overwritten."""

    contract_item = models.ForeignKey(ContractItem, on_delete=models.PROTECT, related_name="price_revisions")
    previous_price = models.DecimalField(**MONEY)
    new_price = models.DecimalField(**MONEY)
    confirmed_by = models.CharField(max_length=160, blank=True)
    date = models.DateField()
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["id"]


class ShareScheme(TimeStamped):
    """How distributable profit is split. Percentages are the owner's configuration; nothing is posted automatically."""

    name = models.CharField(max_length=120, default="Default")
    contractor_pct = models.DecimalField(default=0, **RATE)
    is_active = models.BooleanField(default=True)


class ShareDepartment(models.Model):
    scheme = models.ForeignKey(ShareScheme, on_delete=models.CASCADE, related_name="departments")
    name = models.CharField(max_length=120)
    pct = models.DecimalField(**RATE)  # share of the amount left AFTER the contractor's percentage
