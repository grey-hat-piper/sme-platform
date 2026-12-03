from datetime import date as _date

from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from apps.contracts.models import Contract
from apps.finance.views import BusinessRuleMixin, _actor

from . import services
from .models import CustomerPayment, Expense, Invoice, ShareScheme, TaxPayment, TaxRule
from .serializers import *  # noqa: F401,F403


class TaxRuleViewSet(BusinessRuleMixin, mixins.CreateModelMixin, mixins.ListModelMixin, mixins.UpdateModelMixin,
                     viewsets.GenericViewSet):
    serializer_class = TaxRuleSerializer

    def get_queryset(self):
        services.ensure_default_tax_rules()
        return TaxRule.objects.order_by("kind", "-is_active", "-id")

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        return Response(TaxRuleSerializer(services.activate_rule(self.get_object(), actor=_actor(request))).data)


class InvoiceViewSet(BusinessRuleMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = InvoiceSerializer

    def get_queryset(self):
        qs = Invoice.objects.select_related("contract__customer").prefetch_related("items")
        p = self.request.query_params
        if p.get("contract"):
            qs = qs.filter(contract_id=p["contract"])
        if p.get("customer"):
            qs = qs.filter(contract__customer_id=p["customer"])
        return qs

    def create(self, request):
        s = InvoiceCreateInput(data=request.data)
        s.is_valid(raise_exception=True)
        inv = services.create_invoice(actor=_actor(request), **s.validated_data)
        return Response(InvoiceSerializer(inv).data, status=201)

    @action(detail=True, methods=["post"], url_path="adjust-tax")
    def adjust_tax(self, request, pk=None):
        s = AdjustTaxInput(data=request.data)
        s.is_valid(raise_exception=True)
        inv = services.adjust_invoice_tax(self.get_object(), actor=_actor(request), **s.validated_data)
        return Response(InvoiceSerializer(inv).data)

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = ReasonInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(InvoiceSerializer(services.void_invoice(self.get_object(), reason=s.validated_data["reason"],
                                                                actor=_actor(request))).data)


class CustomerPaymentViewSet(BusinessRuleMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = CustomerPaymentSerializer

    def get_queryset(self):
        qs = CustomerPayment.objects.select_related("customer").prefetch_related("allocations__invoice")
        if self.request.query_params.get("customer"):
            qs = qs.filter(customer_id=self.request.query_params["customer"])
        return qs

    def create(self, request):
        s = CustomerPaymentInput(data=request.data)
        s.is_valid(raise_exception=True)
        p = services.record_customer_payment(actor=_actor(request), **s.validated_data)
        return Response(CustomerPaymentSerializer(p).data, status=201)

    @action(detail=True, methods=["post"])
    def allocate(self, request, pk=None):
        s = AllocationInput(data=request.data)
        s.is_valid(raise_exception=True)
        services.allocate_payment(self.get_object(), s.validated_data["invoice"], s.validated_data["amount"], actor=_actor(request))
        return Response(CustomerPaymentSerializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = ReasonInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(CustomerPaymentSerializer(services.void_customer_payment(
            self.get_object(), reason=s.validated_data["reason"], actor=_actor(request))).data)


class ExpenseViewSet(BusinessRuleMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ExpenseSerializer

    def get_queryset(self):
        qs = Expense.objects.select_related("contract")
        if self.request.query_params.get("contract"):
            qs = qs.filter(contract_id=self.request.query_params["contract"])
        return qs

    def create(self, request):
        s = ExpenseInput(data=request.data)
        s.is_valid(raise_exception=True)
        e = services.create_expense(actor=_actor(request), **s.validated_data)
        return Response(ExpenseSerializer(e).data, status=201)

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = ReasonInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(ExpenseSerializer(services.void_expense(self.get_object(), reason=s.validated_data["reason"],
                                                                actor=_actor(request))).data)


class TaxPaymentViewSet(BusinessRuleMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = TaxPayment.objects.all()
    serializer_class = TaxPaymentSerializer

    def create(self, request):
        s = TaxPaymentInput(data=request.data)
        s.is_valid(raise_exception=True)
        t = services.pay_tax(actor=_actor(request), **s.validated_data)
        return Response(TaxPaymentSerializer(t).data, status=201)

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = ReasonInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(TaxPaymentSerializer(services.void_tax_payment(self.get_object(), reason=s.validated_data["reason"],
                                                                       actor=_actor(request))).data)


@api_view(["POST"])
def revise_price(request):
    s = ReviseInput(data=request.data)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    try:
        rev = services.revise_price(d["contract_item"], new_price=d["new_price"], confirmed_by=d["confirmed_by"],
                                    note=d["note"], date=d["date"], actor=_actor(request))
    except services.BillingError as e:
        return Response({"detail": str(e)}, status=400)
    return Response(PriceRevisionSerializer(rev).data, status=201)


@api_view(["GET"])
def profitability(request, contract_id):
    return Response(services.contract_profitability(Contract.objects.get(pk=contract_id)))


@api_view(["GET"])
def quote_vs_invoice(request, contract_id):
    return Response(services.quote_vs_invoice(Contract.objects.get(pk=contract_id)))


@api_view(["GET"])
def tax_summary(request):
    def d(k):
        v = request.query_params.get(k)
        return _date.fromisoformat(v) if v else None
    return Response(services.tax_summary(d("from"), d("to")))


@api_view(["GET", "POST"])
def share_scheme(request):
    if request.method == "POST":
        s = ShareInput(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            services.set_share_scheme(actor=_actor(request), **s.validated_data)
        except services.BillingError as e:
            return Response({"detail": str(e)}, status=400)
    sc = ShareScheme.objects.filter(is_active=True).prefetch_related("departments").first()
    if not sc:
        return Response({"scheme": None})
    return Response({"scheme": {"name": sc.name, "contractor_pct": str(sc.contractor_pct),
                                "departments": [{"name": x.name, "pct": str(x.pct)} for x in sc.departments.all()]}})
