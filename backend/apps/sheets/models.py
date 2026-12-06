"""Price sheet = one contract's working sheet, same structure as the owner's Excel:
market prices from up to 4 stores, supplier, buying / Director / selling prices, totals, profit, VAT, withholding."""
from django.db import models

from apps.core.models import TimeStamped

MONEY = dict(max_digits=14, decimal_places=2)


def default_stores():
    return ["STORE 1", "STORE 2", "STORE 3", "STORE 4"]


class Supplier(TimeStamped):
    """'COMPANY BOUGHT FROM' + 'PHONE NUMBER' columns."""
    name = models.CharField(max_length=160, unique=True)
    phone = models.CharField(max_length=60, blank=True)
    location = models.CharField(max_length=160, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]


class Product(TimeStamped):
    """'ITEM' + 'UNIT' columns: what you supply (e.g. LAPTOP: HP 15-FD0467TU, i5, 8GB RAM...)."""
    name = models.CharField(max_length=200)  # short name, e.g. "HP 15 Laptop i5"
    brand = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)  # full specification shown on the sheet
    unit = models.CharField(max_length=40, blank=True)  # LAPTOP, DESKTOP, PCS ...
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]


class Store(TimeStamped):
    """'STORE 1..n' columns: the shops/websites you take market prices from."""
    name = models.CharField(max_length=120, unique=True)
    notes = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]


class MarketPrice(TimeStamped):
    """What one store charges for one product. The average across stores is derived, never stored."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="market_prices")
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="market_prices")
    price = models.DecimalField(**MONEY)

    class Meta:
        ordering = ["store_id"]
        constraints = [models.UniqueConstraint(fields=["product", "store"], name="uniq_marketprice_product_store")]


class Customer(TimeStamped):
    """Who the contract is with (ministry, school, company...)."""
    name = models.CharField(max_length=200, unique=True)
    phone = models.CharField(max_length=60, blank=True)
    location = models.CharField(max_length=160, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]


class SupplyContract(TimeStamped):
    """The general details of one supplies contract. Its working sheet (prices, totals) is `sheet`."""
    reference = models.CharField(max_length=30, unique=True, blank=True)
    title = models.CharField(max_length=200)
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    contract_date = models.DateField(null=True, blank=True)
    delivery_date = models.DateField(null=True, blank=True)  # deadline / expected delivery
    delivery_location = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=12, default="quoting",
                              choices=[("quoting", "Quoting"), ("purchased", "Purchased"), ("delivered", "Delivered"), ("paid", "Paid")])
    purchased_date = models.DateField(null=True, blank=True)
    delivered_date = models.DateField(null=True, blank=True)
    paid_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]


class PriceSheet(TimeStamped):
    contract = models.OneToOneField(SupplyContract, null=True, blank=True, on_delete=models.CASCADE, related_name="sheet")
    title = models.CharField(max_length=200, default="ONLINE MARKET PRICES OF COMPUTERS TO SUPPLY")
    customer = models.CharField(max_length=200, blank=True)
    date = models.DateField(null=True, blank=True)
    store_labels = models.JSONField(default=default_stores)
    transport = models.DecimalField(default=0, **MONEY)  # "TRANSPORT & ANCILLIARY", added to buying total
    vat_rate = models.DecimalField(max_digits=6, decimal_places=3, default=20)
    withholding_rate = models.DecimalField(max_digits=6, decimal_places=3, default=3)
    status = models.CharField(max_length=12, default="quoting",
                              choices=[("quoting", "Quoting"), ("purchased", "Purchased"), ("delivered", "Delivered"), ("paid", "Paid")])
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-updated_at"]


class SheetItem(TimeStamped):
    sheet = models.ForeignKey(PriceSheet, on_delete=models.CASCADE, related_name="items")
    line_no = models.PositiveIntegerField(default=1)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    supplier_ref = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    item = models.TextField()
    brand = models.CharField(max_length=120, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=3, default=1)
    unit = models.CharField(max_length=40, blank=True)
    store_prices = models.JSONField(default=list)  # list of numbers/null, one per store label
    supplier = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=60, blank=True)
    buying_price = models.DecimalField(null=True, blank=True, **MONEY)
    bulk_buying_override = models.DecimalField(null=True, blank=True, **MONEY)  # typed bulk total (e.g. net of transport)
    director_price = models.DecimalField(null=True, blank=True, **MONEY)
    selling_price = models.DecimalField(null=True, blank=True, **MONEY)

    class Meta:
        ordering = ["line_no", "id"]


class Account(TimeStamped):
    """A place the company keeps money: bank account, mobile money wallet, cash box."""
    KINDS = [("bank", "Bank"), ("momo", "Mobile money"), ("cash", "Cash"), ("other", "Other")]
    name = models.CharField(max_length=120, unique=True)
    kind = models.CharField(max_length=10, choices=KINDS, default="bank")
    opening_balance = models.DecimalField(default=0, **MONEY)
    notes = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Loan(TimeStamped):
    """Money that came in from outside: loans, supplier credit, customer advances, owner capital."""
    KINDS = [("loan", "Loan"), ("credit", "Supplier credit"), ("advance", "Customer advance"), ("capital", "Owner capital / investment")]
    lender = models.CharField(max_length=160)
    kind = models.CharField(max_length=10, choices=KINDS, default="loan")
    principal = models.DecimalField(**MONEY)
    interest_rate = models.DecimalField(max_digits=6, decimal_places=2, default=0)  # flat % on the principal
    date_taken = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    account = models.ForeignKey(Account, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")  # where the cash landed
    purpose = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-date_taken", "-id"]


class Transaction(TimeStamped):
    """One money movement on an account."""
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="transactions")
    date = models.DateField()
    direction = models.CharField(max_length=3, choices=[("in", "Money in"), ("out", "Money out")])
    amount = models.DecimalField(**MONEY)
    category = models.CharField(max_length=60, blank=True)
    party = models.CharField(max_length=160, blank=True)
    description = models.CharField(max_length=300, blank=True)
    contract = models.ForeignKey("sheets.SupplyContract", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    loan = models.ForeignKey(Loan, null=True, blank=True, on_delete=models.CASCADE, related_name="transactions")

    class Meta:
        ordering = ["-date", "-id"]
