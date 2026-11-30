from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response
from rest_framework.exceptions import NotFound

from apps.contracts.models import Contract
from apps.finance.views import BusinessRuleMixin, _actor

from . import services
from .models import Delivery, GoodsReceipt, PriceRequirement, Procurement, Supplier, SupplierPayment, SupplierQuotation
from .serializers import *  # noqa: F401,F403


class SupplierViewSet(BusinessRuleMixin, mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                      mixins.UpdateModelMixin, viewsets.GenericViewSet):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer  # no DELETE: deactivate instead


class RequirementViewSet(BusinessRuleMixin, mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                         mixins.UpdateModelMixin, viewsets.GenericViewSet):
    queryset = PriceRequirement.objects.all()
    serializer_class = RequirementSerializer

    @action(detail=True, methods=["get", "post"])
    def quotations(self, request, pk=None):
        req = self.get_object()
        if request.method == "GET":
            return Response(QuotationSerializer(req.quotations.select_related("supplier"), many=True).data)
        s = QuotationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        q = s.save(requirement=req)
        return Response(QuotationSerializer(q).data, status=201)

    @action(detail=True, methods=["get"])
    def comparison(self, request, pk=None):
        return Response(services.compare_quotations(self.get_object()))

    @action(detail=True, methods=["post"], url_path="select-supplier")
    def select_supplier(self, request, pk=None):
        s = SelectInput(data=request.data)
        s.is_valid(raise_exception=True)
        req = services.select_supplier(self.get_object(), s.validated_data["quotation"],
                                       reason=s.validated_data["reason"], actor=_actor(request))
        return Response(services.compare_quotations(req))


class QuotationViewSet(BusinessRuleMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                       mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Quotations are research data (not financial postings), so correcting or removing one is allowed."""
    queryset = SupplierQuotation.objects.select_related("supplier", "requirement")
    serializer_class = QuotationSerializer

    def perform_destroy(self, instance):
        if instance.requirement.preferred_quotation_id == instance.pk:
            raise services.ProcurementError("This is the selected quotation; select another supplier first.")
        instance.delete()


class ProcurementViewSet(BusinessRuleMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ProcurementSerializer

    def get_queryset(self):
        qs = Procurement.objects.select_related("supplier", "contract").prefetch_related("items__contract_item")
        p = self.request.query_params
        for param, lookup in [("contract", "contract_id"), ("supplier", "supplier_id"), ("status", "status")]:
            if p.get(param):
                qs = qs.filter(**{lookup: p[param]})
        return qs

    def create(self, request):
        s = ProcurementCreateInput(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        po = services.create_procurement(actor=_actor(request), **d)
        return Response(ProcurementSerializer(po).data, status=201)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        s = ReasonInput(data=request.data)
        s.is_valid(raise_exception=True)
        po = services.cancel_procurement(self.get_object(), reason=s.validated_data["reason"], actor=_actor(request))
        return Response(ProcurementSerializer(po).data)

    @action(detail=True, methods=["get", "post"])
    def receipts(self, request, pk=None):
        po = self.get_object()
        if request.method == "GET":
            return Response(ReceiptSerializer(po.receipts.all(), many=True).data)
        s = ReceiptInput(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        r = services.receive_goods(po, date=d["date"], items=d["items"], received_by=d["received_by"],
                                   notes=d["notes"], actor=_actor(request))
        return Response(ReceiptSerializer(r).data, status=201)

    @action(detail=True, methods=["get", "post"])
    def payments(self, request, pk=None):
        po = self.get_object()
        if request.method == "GET":
            return Response(PaymentSerializer(po.payments.select_related("transaction", "procurement__supplier"), many=True).data)
        s = PaymentInput(data=request.data)
        s.is_valid(raise_exception=True)
        p = services.pay_supplier(po, actor=_actor(request), **s.validated_data)
        return Response(PaymentSerializer(p).data, status=201)


class ReceiptViewSet(BusinessRuleMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = GoodsReceipt.objects.all()
    serializer_class = ReceiptSerializer

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = ReasonInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(ReceiptSerializer(services.void_receipt(self.get_object(), reason=s.validated_data["reason"],
                                                                actor=_actor(request))).data)


class SupplierPaymentViewSet(BusinessRuleMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = SupplierPayment.objects.select_related("transaction", "procurement__supplier")
    serializer_class = PaymentSerializer

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = ReasonInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(PaymentSerializer(services.void_payment(self.get_object(), reason=s.validated_data["reason"],
                                                                actor=_actor(request))).data)


class DeliveryViewSet(BusinessRuleMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = DeliverySerializer

    def get_queryset(self):
        qs = Delivery.objects.select_related("contract").prefetch_related("items__contract_item")
        if self.request.query_params.get("contract"):
            qs = qs.filter(contract_id=self.request.query_params["contract"])
        return qs

    def create(self, request):
        s = DeliveryInput(data=request.data)
        s.is_valid(raise_exception=True)
        d = services.create_delivery(actor=_actor(request), **s.validated_data)
        return Response(DeliverySerializer(d).data, status=201)

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = ReasonInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(DeliverySerializer(services.void_delivery(self.get_object(), reason=s.validated_data["reason"],
                                                                  actor=_actor(request))).data)

    @action(detail=True, methods=["get"])
    def note(self, request, pk=None):
        return Response(services.delivery_note(self.get_object()))


@api_view(["GET"])
def contract_progress(request, contract_id):
    try:
        contract = Contract.objects.get(pk=contract_id)
    except Contract.DoesNotExist:
        raise NotFound("Contract not found.")
    return Response(services.contract_progress(contract))


@api_view(["GET"])
def supplier_balances(request):
    return Response(services.supplier_balances())
