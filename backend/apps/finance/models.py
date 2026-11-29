"""Phase 1 financial core.

Design rules (PRD s.16, s.25, s.26):
* Money is Decimal(14,2); never float.
* Posted transactions are immutable and never deleted - they are reversed.
* Account balance is DERIVED (opening + inflows - outflows), never stored, so it
  cannot drift from the cash book.
* Financing (loans, owner funding) enters the cash book but under financing
  categories, so it can never be mistaken for revenue.
"""
import uuid

from django.db import models
from django.db.models import Q

from apps.core.models import TimeStamped

MONEY = dict(max_digits=14, decimal_places=2)


class AccountType(models.TextChoices):
    BANK = "bank", "Bank account"
    CASH = "cash", "Physical cash"
    MOBILE_MONEY = "mobile_money", "Mobile money"
    OWNER_HELD = "owner_held", "Owner-held business funds"
    OTHER = "other", "Other"


class FinancialAccount(TimeStamped):
    name = models.CharField(max_length=120, unique=True)
    account_type = models.CharField(max_length=20, choices=AccountType.choices)
    currency = models.CharField(max_length=3, default="GHS")
    opening_balance = models.DecimalField(default=0, **MONEY)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.currency})"


class CategoryKind(models.TextChoices):
    RECEIPT = "receipt", "Receipt"
    PAYMENT = "payment", "Payment"
    FINANCING = "financing", "Financing"
    TRANSFER = "transfer", "Transfer"
    ADJUSTMENT = "adjustment", "Adjustment"


class TransactionCategory(TimeStamped):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=12, choices=CategoryKind.choices)
    is_system = models.BooleanField(default=False)
    # Does this category count as business income / expense in profit reporting?
    # Financing, transfers and owner movements never do.
    counts_as_income = models.BooleanField(default=False)
    counts_as_expense = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class Direction(models.TextChoices):
    IN = "in", "Money in"
    OUT = "out", "Money out"


class TxnStatus(models.TextChoices):
    POSTED = "posted", "Posted"
    REVERSED = "reversed", "Reversed"


class TxnSource(models.TextChoices):
    MANUAL = "manual", "Manual entry"
    IMPORT = "import", "Imported"
    OPENING = "opening", "Opening balance"
    SYSTEM = "system", "System generated"


class TxnQuerySet(models.QuerySet):
    def delete(self):
        raise ValueError("Posted financial transactions cannot be deleted; reverse them instead.")

    def update(self, **kwargs):
        raise ValueError("Posted financial transactions are immutable.")


class FinancialTransaction(TimeStamped):
    reference = models.CharField(max_length=24, unique=True, editable=False)
    date = models.DateField(db_index=True)
    account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="transactions")
    direction = models.CharField(max_length=3, choices=Direction.choices)
    amount = models.DecimalField(**MONEY)
    category = models.ForeignKey(TransactionCategory, on_delete=models.PROTECT, related_name="transactions")
    description = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=TxnStatus.choices, default=TxnStatus.POSTED)
    source = models.CharField(max_length=10, choices=TxnSource.choices, default=TxnSource.MANUAL)
    reversal_of = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by")
    transfer_group = models.UUIDField(null=True, blank=True, db_index=True)
    loan = models.ForeignKey("Loan", null=True, blank=True, on_delete=models.PROTECT, related_name="transactions")
    funding = models.ForeignKey("FundingContribution", null=True, blank=True, on_delete=models.PROTECT, related_name="transactions")
    # Phase 2 will add a Contract FK; until then keep a free-text pointer.
    contract_reference = models.CharField(max_length=60, blank=True)
    document_path = models.CharField(max_length=500, blank=True)  # Supabase Storage object path
    idempotency_key = models.CharField(max_length=80, unique=True, null=True, blank=True)
    created_by = models.CharField(max_length=255, blank=True)

    objects = TxnQuerySet.as_manager()

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="txn_amount_positive"),
            models.CheckConstraint(condition=Q(direction__in=["in", "out"]), name="txn_direction_valid"),
        ]
        indexes = [models.Index(fields=["account", "date"])]

    def save(self, *args, **kwargs):
        if self.pk:  # posted entries are immutable except the reversal flag
            if set(kwargs.get("update_fields") or []) - {"status", "updated_at"} or not kwargs.get("update_fields"):
                raise ValueError("Posted financial transactions are immutable; reverse them instead.")
        elif not self.reference:
            self.reference = f"TXN-{uuid.uuid4().hex[:10].upper()}"
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Posted financial transactions cannot be deleted; reverse them instead.")


class LoanType(models.TextChoices):
    COMPANY = "company", "Company loan (in the company's name)"
    PERSONAL = "personal", "Personal loan used for business"


class LoanStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    SETTLED = "settled", "Settled"


class Loan(TimeStamped):
    lender = models.CharField(max_length=160)
    loan_type = models.CharField(max_length=10, choices=LoanType.choices)
    principal = models.DecimalField(**MONEY)
    interest_and_charges = models.DecimalField(default=0, **MONEY)  # total expected, entered by owner
    date_received = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    receiving_account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="loans")
    repayment_terms = models.TextField(blank=True)
    contract_reference = models.CharField(max_length=60, blank=True)
    status = models.CharField(max_length=10, choices=LoanStatus.choices, default=LoanStatus.ACTIVE)
    notes = models.TextField(blank=True)
    document_path = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(principal__gt=0), name="loan_principal_positive"),
            models.CheckConstraint(condition=Q(interest_and_charges__gte=0), name="loan_charges_nonneg"),
        ]

    def __str__(self):
        return f"{self.lender} {self.principal}"


class FundingSource(models.TextChoices):
    OWNER_INVESTMENT = "owner_investment", "Owner investment (capital)"
    OWNER_ADVANCE = "owner_advance", "Owner's personal money advanced temporarily"
    RETAINED_PROFIT = "retained_profit", "Retained profits from earlier contracts"
    # personal / company loans live in Loan; supplier credit arrives with procurement (Phase 3)


class FundingContribution(TimeStamped):
    source = models.CharField(max_length=20, choices=FundingSource.choices)
    amount = models.DecimalField(**MONEY)
    amount_used = models.DecimalField(default=0, **MONEY)
    date = models.DateField()
    account = models.ForeignKey(FinancialAccount, null=True, blank=True, on_delete=models.PROTECT, related_name="funding")
    contract_reference = models.CharField(max_length=60, blank=True)
    repayment_terms = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    document_path = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="funding_amount_positive"),
            models.CheckConstraint(condition=Q(amount_used__gte=0) & Q(amount_used__lte=models.F("amount")), name="funding_used_within_amount"),
        ]

    @property
    def amount_remaining(self):
        return self.amount - self.amount_used


class OpeningPosition(TimeStamped):
    """Singleton. Owner reviews then approves the opening position (PRD s.17)."""

    as_of_date = models.DateField(null=True, blank=True)
    approved = models.BooleanField(default=False)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.CharField(max_length=255, blank=True)


class OpeningItemKind(models.TextChoices):
    RECEIVABLE = "receivable", "Customer receivable"
    SUPPLIER_ADVANCE = "supplier_advance", "Supplier advance"
    OTHER_ASSET = "other_asset", "Other asset"
    SUPPLIER_PAYABLE = "supplier_payable", "Supplier payable"
    UNPAID_EXPENSE = "unpaid_expense", "Unpaid expense"
    TAX_LIABILITY = "tax_liability", "Tax liability"
    OTHER_LIABILITY = "other_liability", "Other liability"


ASSET_KINDS = {"receivable", "supplier_advance", "other_asset"}


class OpeningItem(TimeStamped):
    kind = models.CharField(max_length=20, choices=OpeningItemKind.choices)
    party = models.CharField(max_length=160, blank=True)
    description = models.CharField(max_length=255, blank=True)
    amount = models.DecimalField(**MONEY)
    contract_reference = models.CharField(max_length=60, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="opening_item_amount_positive")]
