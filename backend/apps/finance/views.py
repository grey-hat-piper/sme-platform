from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core.models import AuditLog

from . import services
from .models import FinancialAccount, FinancialTransaction, FundingContribution, Loan, OpeningItem, TransactionCategory
from .serializers import *  # noqa: F401,F403


def _actor(request):
    return str(request.user)


class BusinessRuleMixin:
    """Translate service-layer FinanceError into HTTP 400."""

    def handle_exception(self, exc):
        if isinstance(exc, services.FinanceError):
            exc = ValidationError({"detail": str(exc)})
        return super().handle_exception(exc)


class AccountViewSet(BusinessRuleMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                     mixins.UpdateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = FinancialAccount.objects.all().order_by("name")
    serializer_class = AccountSerializer  # no DELETE: deactivate via is_active instead

    @action(detail=True, methods=["get"])
    def statement(self, request, pk=None):
        account = self.get_object()
        opening, rows, closing = services.account_statement(
            account, request.query_params.get("date_from") or None, request.query_params.get("date_to") or None)
        return Response({
            "account": account.name, "currency": account.currency,
            "opening_balance": str(opening), "closing_balance": str(closing),
            "entries": [dict(TransactionSerializer(t).data, running_balance=str(b)) for t, b in rows],
        })


class CategoryViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = CategorySerializer
    pagination_class = None

    def get_queryset(self):
        services.ensure_system_categories()
        return TransactionCategory.objects.order_by("name")


class TransactionViewSet(BusinessRuleMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Cash book. Read-only list; writes go through explicit service-backed actions."""
    serializer_class = TransactionSerializer

    def get_queryset(self):
        qs = FinancialTransaction.objects.select_related("account", "category")
        p = self.request.query_params
        for param, lookup in [("account", "account_id"), ("category", "category__code"), ("status", "status"),
                              ("date_from", "date__gte"), ("date_to", "date__lte"), ("source", "source")]:
            if p.get(param):
                qs = qs.filter(**{lookup: p[param]})
        return qs

    def create(self, request):
        s = ManualTransactionInput(data=request.data)
        s.is_valid(raise_exception=True)
        txn = services.post_transaction(actor=_actor(request), **s.validated_data)
        return Response(TransactionSerializer(txn).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"])
    def transfer(self, request):
        s = TransferInput(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        out, inn = services.transfer(from_account=d["from_account"], to_account=d["to_account"], amount=d["amount"],
                                     date=d["date"], description=d["description"],
                                     idempotency_key=d["idempotency_key"], actor=_actor(request))
        return Response([TransactionSerializer(out).data, TransactionSerializer(inn).data], status=201)

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = VoidInput(data=request.data)
        s.is_valid(raise_exception=True)
        revs = services.void_transaction(self.get_object(), reason=s.validated_data["reason"], actor=_actor(request))
        return Response(TransactionSerializer(revs, many=True).data)

    @action(detail=False, methods=["post"])
    def withdrawal(self, request):
        s = WithdrawalInput(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        txn = services.owner_withdrawal(account=d["account"], amount=d["amount"], date=d["date"],
                                        actor=_actor(request), description=d["description"] or "Owner withdrawal")
        return Response(TransactionSerializer(txn).data, status=201)


class LoanViewSet(BusinessRuleMixin, mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                  viewsets.GenericViewSet):
    queryset = Loan.objects.order_by("-date_received")
    serializer_class = LoanSerializer

    def create(self, request):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        loan = services.create_loan(actor=_actor(request), **s.validated_data)
        return Response(self.get_serializer(loan).data, status=201)

    @action(detail=True, methods=["post"])
    def repay(self, request, pk=None):
        s = RepaymentInput(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        txn = services.repay_loan(self.get_object(), account=d["account"], amount=d["amount"], date=d["date"],
                                  actor=_actor(request), description=d["description"])
        return Response(TransactionSerializer(txn).data, status=201)


class FundingViewSet(BusinessRuleMixin, mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                     viewsets.GenericViewSet):
    queryset = FundingContribution.objects.order_by("-date")
    serializer_class = FundingSerializer

    def create(self, request):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        f = services.record_funding(actor=_actor(request), **s.validated_data)
        return Response(self.get_serializer(f).data, status=201)

    @action(detail=True, methods=["post"])
    def repay(self, request, pk=None):
        s = RepaymentInput(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        txn = services.repay_owner_advance(self.get_object(), account=d["account"], amount=d["amount"],
                                           date=d["date"], actor=_actor(request))
        return Response(TransactionSerializer(txn).data, status=201)


class OpeningItemViewSet(BusinessRuleMixin, viewsets.ModelViewSet):
    queryset = OpeningItem.objects.order_by("kind", "id")
    serializer_class = OpeningItemSerializer

    def perform_create(self, serializer):
        services.require_opening_unlocked()
        serializer.save()

    def perform_update(self, serializer):
        services.require_opening_unlocked()
        serializer.save()

    def perform_destroy(self, instance):
        services.require_opening_unlocked()
        instance.delete()


@api_view(["GET", "POST"])
def opening_position(request):
    pos = services.get_opening_position()
    if request.method == "POST":
        s = ApproveOpeningInput(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            pos = services.approve_opening_position(as_of_date=s.validated_data["as_of_date"], actor=_actor(request))
        except services.FinanceError as e:
            raise ValidationError({"detail": str(e)})
    return Response({"approved": pos.approved, "as_of_date": pos.as_of_date, "approved_at": pos.approved_at,
                     "approved_by": pos.approved_by})


@api_view(["GET"])
def financial_position(request):
    return Response(services.financial_position(request.query_params.get("as_of") or None))


class AuditLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        qs = AuditLog.objects.all()
        p = self.request.query_params
        if p.get("entity_type"):
            qs = qs.filter(entity_type=p["entity_type"])
        if p.get("entity_id"):
            qs = qs.filter(entity_id=p["entity_id"])
        return qs
