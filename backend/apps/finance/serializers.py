from decimal import Decimal
from rest_framework import serializers

from apps.core.models import AuditLog

from . import services
from .models import (
    FinancialAccount, FinancialTransaction, FundingContribution, Loan, OpeningItem, TransactionCategory,
)


class AccountSerializer(serializers.ModelSerializer):
    current_balance = serializers.SerializerMethodField()

    class Meta:
        model = FinancialAccount
        fields = ["id", "name", "account_type", "currency", "opening_balance", "current_balance", "is_active"]

    def get_current_balance(self, obj):
        return str(services.account_balance(obj))

    def validate(self, attrs):
        if self.instance and "opening_balance" in attrs and attrs["opening_balance"] != self.instance.opening_balance:
            try:
                services.require_opening_unlocked()
            except services.FinanceError as e:
                raise serializers.ValidationError({"opening_balance": str(e)})
        return attrs

    def validate_opening_balance(self, v):
        return services.money(v)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TransactionCategory
        fields = ["id", "code", "name", "kind", "is_system"]


class TransactionSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source="account.name", read_only=True)
    category_code = serializers.CharField(source="category.code", read_only=True)
    reversed_by_reference = serializers.SerializerMethodField()

    class Meta:
        model = FinancialTransaction
        fields = ["id", "reference", "date", "account", "account_name", "direction", "amount", "category",
                  "category_code", "description", "status", "source", "reversal_of", "reversed_by_reference",
                  "transfer_group", "loan", "funding", "contract_reference", "document_path", "created_at"]
        read_only_fields = fields

    def get_reversed_by_reference(self, obj):
        r = getattr(obj, "reversed_by", None)
        return r.reference if r else None


class ManualTransactionInput(serializers.Serializer):
    """Manual cash-book entry. Financing/transfer categories have dedicated endpoints."""
    account = serializers.PrimaryKeyRelatedField(queryset=FinancialAccount.objects.all())
    direction = serializers.ChoiceField(choices=["in", "out"])
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    category_code = serializers.ChoiceField(choices=["customer_receipt", "supplier_payment", "expense", "adjustment"])
    date = serializers.DateField()
    description = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")
    contract_reference = serializers.CharField(max_length=60, allow_blank=True, required=False, default="")
    idempotency_key = serializers.CharField(max_length=80, required=False, allow_null=True, default=None)


class TransferInput(serializers.Serializer):
    from_account = serializers.PrimaryKeyRelatedField(queryset=FinancialAccount.objects.all())
    to_account = serializers.PrimaryKeyRelatedField(queryset=FinancialAccount.objects.all())
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    date = serializers.DateField()
    description = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")
    idempotency_key = serializers.CharField(max_length=80, required=False, allow_null=True, default=None)


class VoidInput(serializers.Serializer):
    reason = serializers.CharField(min_length=3)


class LoanSerializer(serializers.ModelSerializer):
    repaid = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()

    class Meta:
        model = Loan
        fields = ["id", "lender", "loan_type", "principal", "interest_and_charges", "date_received", "due_date",
                  "receiving_account", "repayment_terms", "contract_reference", "status", "notes",
                  "document_path", "repaid", "outstanding"]
        read_only_fields = ["status", "repaid", "outstanding"]

    def get_repaid(self, o):
        return str(services.loan_repaid(o))

    def get_outstanding(self, o):
        return str(services.loan_outstanding(o))


class RepaymentInput(serializers.Serializer):
    account = serializers.PrimaryKeyRelatedField(queryset=FinancialAccount.objects.all())
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    date = serializers.DateField()
    description = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")


class FundingSerializer(serializers.ModelSerializer):
    amount_remaining = serializers.SerializerMethodField()
    repaid = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()

    class Meta:
        model = FundingContribution
        fields = ["id", "source", "amount", "amount_used", "amount_remaining", "date", "account",
                  "contract_reference", "repayment_terms", "notes", "document_path", "repaid", "outstanding"]
        read_only_fields = ["amount_used", "amount_remaining", "repaid", "outstanding"]

    def get_amount_remaining(self, o):
        return str(o.amount_remaining)

    def get_repaid(self, o):
        return str(services.advance_repaid(o))

    def get_outstanding(self, o):
        return str(services.advance_outstanding(o))


class WithdrawalInput(RepaymentInput):
    pass


class OpeningItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OpeningItem
        fields = ["id", "kind", "party", "description", "amount", "contract_reference"]


class ApproveOpeningInput(serializers.Serializer):
    as_of_date = serializers.DateField()


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "at", "actor", "action", "entity_type", "entity_id", "before", "after", "reason"]
