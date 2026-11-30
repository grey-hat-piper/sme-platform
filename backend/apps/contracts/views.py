from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from apps.finance.views import BusinessRuleMixin, _actor

from . import services, storage
from .models import Contract, ContractFundingAllocation, ContractItem, Customer, Document
from .serializers import (
    AllocationSerializer, ContractItemSerializer, ContractSerializer, CustomerSerializer, DocumentSerializer,
    ReleaseInput, StatusInput, UploadRequestInput,
)


class CustomerViewSet(BusinessRuleMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                      mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = CustomerSerializer  # no DELETE: set is_active=false instead

    def get_queryset(self):
        qs = Customer.objects.all()
        p = self.request.query_params
        if p.get("category"):
            qs = qs.filter(category=p["category"])
        if p.get("q"):
            qs = qs.filter(name__icontains=p["q"])
        return qs


class ContractViewSet(BusinessRuleMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                      mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = ContractSerializer  # no DELETE: cancel with a reason instead

    def get_queryset(self):
        qs = Contract.objects.select_related("customer")
        p = self.request.query_params
        for param, lookup in [("status", "status"), ("customer", "customer_id"), ("category", "customer__category")]:
            if p.get(param):
                qs = qs.filter(**{lookup: p[param]})
        return qs

    def create(self, request):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        c = services.create_contract(actor=_actor(request), **s.validated_data)
        return Response(self.get_serializer(c).data, status=201)

    def perform_update(self, serializer):
        services.require_editable(serializer.instance)
        serializer.save()

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        s = StatusInput(data=request.data)
        s.is_valid(raise_exception=True)
        c = services.change_status(self.get_object(), s.validated_data["status"], actor=_actor(request),
                                   reason=s.validated_data["reason"])
        return Response(self.get_serializer(c).data)

    @action(detail=True, methods=["get", "post"])
    def items(self, request, pk=None):
        contract = self.get_object()
        if request.method == "GET":
            return Response(ContractItemSerializer(contract.items.all(), many=True).data)
        services.require_editable(contract)
        s = ContractItemSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        last = contract.items.order_by("-line_no").values_list("line_no", flat=True).first() or 0
        item = s.save(contract=contract, line_no=last + 1)
        return Response(ContractItemSerializer(item).data, status=201)

    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        return Response(services.contract_summary(self.get_object()))

    @action(detail=True, methods=["get"], url_path="funding-breakdown")
    def funding_breakdown(self, request, pk=None):
        return Response(services.funding_breakdown(self.get_object()))

    @action(detail=True, methods=["get", "post"], url_path="funding")
    def funding(self, request, pk=None):
        contract = self.get_object()
        if request.method == "GET":
            return Response(AllocationSerializer(contract.funding_allocations.all(), many=True).data)
        s = AllocationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        a = services.allocate_funding(contract, amount=d["amount"], date=d["date"], funding=d.get("funding"),
                                      loan=d.get("loan"), notes=d.get("notes", ""), actor=_actor(request))
        return Response(AllocationSerializer(a).data, status=201)

    @action(detail=True, methods=["post"], url_path=r"funding/(?P<alloc_id>\d+)/release")
    def release_funding(self, request, pk=None, alloc_id=None):
        contract = self.get_object()
        s = ReleaseInput(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            a = contract.funding_allocations.get(pk=alloc_id)
        except ContractFundingAllocation.DoesNotExist:
            raise NotFound("Allocation not found for this contract.")
        a = services.release_allocation(a, reason=s.validated_data["reason"], actor=_actor(request))
        return Response(AllocationSerializer(a).data)


class ContractItemViewSet(BusinessRuleMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                          mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Edit/remove a product line. Removing is blocked once procurement exists (Phase 3 adds that check)."""
    queryset = ContractItem.objects.select_related("contract")
    serializer_class = ContractItemSerializer

    def perform_update(self, serializer):
        services.require_editable(serializer.instance.contract)
        serializer.save()

    def perform_destroy(self, instance):
        services.require_editable(instance.contract)
        instance.delete()


class DocumentViewSet(BusinessRuleMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = DocumentSerializer

    def get_queryset(self):
        qs = Document.objects.all()
        p = self.request.query_params
        for param, lookup in [("contract", "contract_id"), ("customer", "customer_id"), ("doc_type", "doc_type")]:
            if p.get(param):
                qs = qs.filter(**{lookup: p[param]})
        return qs

    @action(detail=False, methods=["post"], url_path="request-upload")
    def request_upload(self, request):
        """Step 1: validate, register the document, return a one-time signed upload URL. Step 2 (browser): PUT the file there."""
        s = UploadRequestInput(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if d["size_bytes"] > storage.MAX_BYTES:
            raise ValidationError({"detail": f"File exceeds {storage.MAX_BYTES // (1024 * 1024)} MB limit."})
        try:
            prefix = f"contracts/{d['contract'].pk}" if d.get("contract") else (
                f"customers/{d['customer'].pk}" if d.get("customer") else "general")
            path = storage.build_path(prefix, d["filename"])
            upload_url = storage.signed_upload_url(path)
        except storage.StorageError as e:
            raise ValidationError({"detail": str(e)})
        doc = Document.objects.create(
            doc_type=d["doc_type"], title=d["title"], storage_path=path, original_filename=d["filename"],
            content_type=d["content_type"], size_bytes=d["size_bytes"], contract=d.get("contract"),
            customer=d.get("customer"), notes=d["notes"], uploaded_by=_actor(request))
        return Response({"document": DocumentSerializer(doc).data, "upload_url": upload_url}, status=201)

    @action(detail=True, methods=["get"], url_path="download-url")
    def download_url(self, request, pk=None):
        try:
            return Response({"url": storage.signed_download_url(self.get_object().storage_path), "expires_in": 300})
        except storage.StorageError as e:
            raise ValidationError({"detail": str(e)})
