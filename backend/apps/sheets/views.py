from decimal import Decimal as D
from django.http import HttpResponse
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from . import ledger, services
from .models import Account, Loan, Transaction
from .models import Customer, MarketPrice, PriceSheet, Product, SheetItem, Store, Supplier, SupplyContract

M = dict(max_digits=14, decimal_places=2, required=False, allow_null=True)


class ItemSerializer(serializers.ModelSerializer):
    buying_price = serializers.DecimalField(**M)
    director_price = serializers.DecimalField(**M)
    selling_price = serializers.DecimalField(**M)
    bulk_buying_override = serializers.DecimalField(**M)
    store_prices = serializers.ListField(child=serializers.CharField(allow_null=True, allow_blank=True), required=False)

    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all(), required=False, allow_null=True)
    supplier_ref = serializers.PrimaryKeyRelatedField(queryset=Supplier.objects.all(), required=False, allow_null=True)

    class Meta:
        model = SheetItem
        fields = ["product", "supplier_ref", "item", "brand", "quantity", "unit", "store_prices", "supplier", "phone", "buying_price", "bulk_buying_override", "director_price", "selling_price"]


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "phone", "location", "notes", "is_active"]


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "name", "brand", "description", "unit", "is_active"]


class StoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ["id", "name", "notes", "is_active"]


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "phone", "location", "notes", "is_active"]


class ContractSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True, default="")
    summary = serializers.SerializerMethodField()
    reference = serializers.CharField(read_only=True)

    class Meta:
        model = SupplyContract
        fields = ["id", "reference", "title", "customer", "customer_name", "contract_date", "delivery_date", "delivery_location", "status",
                  "purchased_date", "delivered_date", "paid_date", "notes", "summary", "created_at"]

    def get_summary(self, o): return services.contract_summary(o)
    def create(self, v): return services.create_contract(dict(v))
    def update(self, inst, v): return services.update_contract(inst, dict(v))


class MasterViewSet(viewsets.ModelViewSet):
    pagination_class = None  # small reference lists: return everything


class SupplierViewSet(MasterViewSet):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer


class ProductViewSet(MasterViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer


class CustomerViewSet(MasterViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer


class ContractViewSet(viewsets.ModelViewSet):
    queryset = SupplyContract.objects.select_related("customer", "sheet").prefetch_related("sheet__items")
    serializer_class = ContractSerializer

    @action(detail=True, methods=["get", "post"])
    def payments(self, request, pk=None):
        """Money received for this contract. Each payment is income on a cash account."""
        c = self.get_object()
        if request.method == "POST":
            s = TransactionSerializer(data={**request.data, "direction": "in"})
            s.is_valid(raise_exception=True)
            ledger.record_contract_payment(c, {k: v for k, v in s.validated_data.items() if k in ("account", "date", "amount", "description")})
        rows = Transaction.objects.filter(contract=c, direction="in").select_related("account")
        return Response({"payments": TransactionSerializer(rows, many=True).data, **ledger.contract_position(c)}, status=201 if request.method == "POST" else 200)


class StoreViewSet(MasterViewSet):
    queryset = Store.objects.all()
    serializer_class = StoreSerializer


class SheetSerializer(serializers.ModelSerializer):
    items = ItemSerializer(many=True, required=False)
    computed_items = serializers.SerializerMethodField()
    totals = serializers.SerializerMethodField()

    class Meta:
        model = PriceSheet
        fields = ["id", "title", "customer", "date", "store_labels", "transport", "vat_rate", "withholding_rate", "status", "notes",
                  "items", "computed_items", "totals", "updated_at"]

    def get_computed_items(self, o):
        items = list(o.items.all())
        avgs = services.market_averages({i.product_id for i in items if i.product_id})
        return [services.item_row(i, avgs) for i in items]
    def get_totals(self, o): return services.totals(o)

    def create(self, v): return services.save_sheet(dict(v))
    def update(self, inst, v): return services.save_sheet(dict(v), inst)


class SheetViewSet(viewsets.ModelViewSet):
    queryset = PriceSheet.objects.prefetch_related("items")
    serializer_class = SheetSerializer

    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        s = self.get_object()
        resp = HttpResponse(services.export_xlsx(s), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="price-sheet-{s.pk}.xlsx"'
        return resp

    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        s = self.get_object()
        data = SheetSerializer(s).data
        d = {k: data[k] for k in ["title", "customer", "store_labels", "transport", "vat_rate", "withholding_rate", "notes"]}
        d["title"] += " (copy)"
        d["items"] = [dict(x) for x in data["items"]]
        return Response(SheetSerializer(services.save_sheet(d)).data, status=201)


# ---- directory views: everything below is derived from the sheets, nothing extra to enter ----
from rest_framework.decorators import api_view  # noqa: E402


@api_view(["GET"])
def suppliers_directory(request):
    out = {}
    for i in SheetItem.objects.select_related("sheet").exclude(supplier="").order_by("sheet__updated_at"):
        d = out.setdefault(i.supplier.strip().upper(), dict(name=i.supplier.strip(), phone="", sheets=set(), items=0, total_bought=services.D("0"), last_used=None))
        d["phone"] = i.phone or d["phone"]
        d["sheets"].add(i.sheet_id)
        d["items"] += 1
        b = services.bulk_buying(i)
        d["total_bought"] += b or services.D("0")
        d["last_used"] = str(i.sheet.updated_at.date())
    rows = [dict(d, sheets=len(d["sheets"]), total_bought=str(d["total_bought"])) for d in out.values()]
    return Response(sorted(rows, key=lambda r: r["name"]))


@api_view(["GET"])
def items_directory(request):
    out = {}
    avgs = services.market_averages()
    for i in SheetItem.objects.select_related("sheet").order_by("sheet__updated_at", "id"):
        key = " ".join(i.item.lower().split())
        if not key:
            continue
        d = out.setdefault(key, dict(item=i.item, unit=i.unit, history=[]))
        row = services.item_row(i, avgs)
        d["history"].append(dict(sheet=i.sheet.title, sheet_id=i.sheet_id, date=str(i.sheet.updated_at.date()), quantity=str(i.quantity), supplier=i.supplier,
                                 avg_market_price=row["avg_price"], buying_price=str(i.buying_price) if i.buying_price is not None else None,
                                 director_price=str(i.director_price) if i.director_price is not None else None,
                                 selling_price=str(i.selling_price) if i.selling_price is not None else None))
    rows = []
    for d in out.values():
        last = d["history"][-1]
        rows.append(dict(item=d["item"], unit=d["unit"], times_used=len(d["history"]), last_buying_price=last["buying_price"],
                         last_selling_price=last["selling_price"], last_supplier=last["supplier"], history=list(reversed(d["history"]))))
    return Response(sorted(rows, key=lambda r: r["item"].lower()))


@api_view(["GET"])
def dashboard(request):
    from datetime import date as _d, timedelta
    r = request.query_params.get("range", "all")
    today = _d.today()
    start = {"year": _d(today.year, 1, 1), "6m": today - timedelta(days=183), "3m": today - timedelta(days=92)}.get(r)
    return Response(services.dashboard(start, None))


@api_view(["GET"])
def market_prices(request):
    """Grid for the Market Prices tab: one row per product, one column per active store, plus the average."""
    stores = list(Store.objects.filter(is_active=True).order_by("id"))
    prices = {}
    for mp in MarketPrice.objects.all():
        prices.setdefault(mp.product_id, {})[mp.store_id] = mp.price
    rows = []
    for p in Product.objects.filter(is_active=True).order_by("name"):
        pr = prices.get(p.id, {})
        vals = [pr[s.id] for s in stores if s.id in pr]
        rows.append(dict(product_id=p.id, name=p.name, brand=p.brand, unit=p.unit,
                         prices={str(s.id): str(pr[s.id]) for s in stores if s.id in pr},
                         average=str(services.m(sum(vals) / len(vals))) if vals else None, count=len(vals)))
    return Response(dict(stores=[dict(id=s.id, name=s.name) for s in stores], rows=rows))


@api_view(["PUT"])
def set_market_prices(request, product_id):
    """Body: {"prices": {"<store_id>": "12.50" | null}}. Blank/null removes that store's price."""
    product = Product.objects.get(pk=product_id)
    for sid, val in (request.data.get("prices") or {}).items():
        store = Store.objects.get(pk=int(sid))
        price = services.num(val)
        if price is None:
            MarketPrice.objects.filter(product=product, store=store).delete()
        elif price < 0:
            return Response({"detail": "Price cannot be negative."}, status=400)
        else:
            MarketPrice.objects.update_or_create(product=product, store=store, defaults={"price": services.m(price)})
    return Response({"ok": True})


class AccountSerializer(serializers.ModelSerializer):
    opening_balance = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)

    class Meta:
        model = Account
        fields = ["id", "name", "kind", "opening_balance", "notes", "is_active"]


class TransactionSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=D("0.01"))
    account_name = serializers.CharField(source="account.name", read_only=True)

    class Meta:
        model = Transaction
        fields = ["id", "account", "account_name", "date", "direction", "amount", "category", "party", "description", "contract", "loan"]


class LoanSerializer(serializers.ModelSerializer):
    principal = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=D("0.01"))
    figures = serializers.SerializerMethodField()

    class Meta:
        model = Loan
        fields = ["id", "lender", "kind", "principal", "interest_rate", "date_taken", "due_date", "account", "purpose", "notes", "figures"]

    def get_figures(self, o):
        return {k: str(v) if not isinstance(v, float) else v for k, v in ledger.loan_figures(o).items()}

    def create(self, v):
        return ledger.create_loan(dict(v))


class AccountViewSet(MasterViewSet):
    queryset = Account.objects.all()
    serializer_class = AccountSerializer


class TransactionViewSet(viewsets.ModelViewSet):
    serializer_class = TransactionSerializer
    pagination_class = None

    def get_queryset(self):
        qs = Transaction.objects.select_related("account")
        p = self.request.query_params
        for k in ("account", "direction", "loan"):
            if p.get(k):
                qs = qs.filter(**{k: p[k]})
        return qs[:500] if self.action == "list" else qs


class LoanViewSet(viewsets.ModelViewSet):
    queryset = Loan.objects.all()
    serializer_class = LoanSerializer
    pagination_class = None

    @action(detail=True, methods=["post"])
    def repay(self, request, pk=None):
        loan = self.get_object()
        s = TransactionSerializer(data={**request.data, "direction": "out"})
        s.is_valid(raise_exception=True)
        d = {k: v for k, v in s.validated_data.items() if k in ("account", "date", "amount", "description")}
        ledger.repay(loan, d)
        return Response(LoanSerializer(loan).data, status=201)


@api_view(["GET"])
def accounts_summary(request):
    return Response(ledger.summary())
