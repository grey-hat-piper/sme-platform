from rest_framework import serializers

from apps.contracts.models import Contract, ContractItem, Customer
from apps.finance.models import FinancialAccount

from . import services
from .models import (
    CustomerPayment, Expense, ExpenseCategory, Invoice, InvoiceItem, PaymentAllocation, PriceRevision, TaxPayment, TaxRule,
)

M = dict(max_digits=14, decimal_places=2)


class ReasonInput(serializers.Serializer):
    reason = serializers.CharField()


class TaxRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxRule
        fields = ["id", "kind", "name", "rate", "base", "prices_include_tax", "is_active", "effective_from", "source_note"]
        read_only_fields = ["is_active"]


class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = ["id", "contract_item", "description", "quantity", "unit_price", "amount"]


class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True, read_only=True)
    contract_reference = serializers.CharField(source="contract.reference", read_only=True)
    customer_name = serializers.CharField(source="contract.customer.name", read_only=True)
    paid = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    vat_adjusted = serializers.BooleanField(read_only=True)

    class Meta:
        model = Invoice
        fields = ["id", "reference", "contract", "contract_reference", "customer_name", "customer_invoice_ref", "date",
                  "due_date", "payment_terms", "status", "vat_rate", "original_vat", "vat_amount", "vat_adjusted",
                  "vat_adjust_reason", "withholding_rate", "withholding_expected", "subtotal", "total", "paid",
                  "outstanding", "payment_status", "excess_reason", "void_reason", "items"]

    def get_paid(self, o): return str(services.invoice_paid(o))
    def get_outstanding(self, o): return str(services.invoice_outstanding(o))
    def get_payment_status(self, o): return services.invoice_status(o)


class InvoiceLineInput(serializers.Serializer):
    contract_item = serializers.PrimaryKeyRelatedField(queryset=ContractItem.objects.all(), required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=0)
    unit_price = serializers.DecimalField(required=False, allow_null=True, **M)


class InvoiceCreateInput(serializers.Serializer):
    contract = serializers.PrimaryKeyRelatedField(queryset=Contract.objects.all())
    date = serializers.DateField()
    due_date = serializers.DateField(required=False, allow_null=True)
    payment_terms = serializers.CharField(required=False, allow_blank=True, default="")
    customer_invoice_ref = serializers.CharField(required=False, allow_blank=True, default="")
    apply_vat = serializers.BooleanField(required=False, default=True)
    apply_withholding = serializers.BooleanField(required=False, default=True)
    authorise_excess = serializers.BooleanField(required=False, default=False)
    excess_reason = serializers.CharField(required=False, allow_blank=True, default="")
    items = InvoiceLineInput(many=True)


class AdjustTaxInput(serializers.Serializer):
    new_vat = serializers.DecimalField(**M, min_value=0)
    reason = serializers.CharField()


class AllocationInput(serializers.Serializer):
    invoice = serializers.PrimaryKeyRelatedField(queryset=Invoice.objects.all())
    amount = serializers.DecimalField(**M, min_value=0)


class AllocationSerializer(serializers.ModelSerializer):
    invoice_reference = serializers.CharField(source="invoice.reference", read_only=True)

    class Meta:
        model = PaymentAllocation
        fields = ["id", "invoice", "invoice_reference", "amount", "created_at"]


class CustomerPaymentSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    allocations = AllocationSerializer(many=True, read_only=True)
    credited = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    unallocated = serializers.SerializerMethodField()

    class Meta:
        model = CustomerPayment
        fields = ["id", "reference", "customer", "customer_name", "contract", "date", "cash_amount", "withholding_amount",
                  "credited", "unallocated", "account", "method", "transaction_reference", "notes", "voided", "void_reason",
                  "allocations"]

    def get_unallocated(self, o): return str(services.payment_unallocated(o))


class CustomerPaymentInput(serializers.Serializer):
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    contract = serializers.PrimaryKeyRelatedField(queryset=Contract.objects.all(), required=False, allow_null=True)
    date = serializers.DateField()
    cash_amount = serializers.DecimalField(required=False, default=0, **M)
    withholding_amount = serializers.DecimalField(required=False, default=0, **M)
    account = serializers.PrimaryKeyRelatedField(queryset=FinancialAccount.objects.all(), required=False, allow_null=True)
    method = serializers.CharField(required=False, default="bank_transfer")
    transaction_reference = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    allocations = AllocationInput(many=True, required=False, default=list)
    idempotency_key = serializers.CharField(required=False, allow_null=True, default=None)


class ExpenseSerializer(serializers.ModelSerializer):
    contract_reference = serializers.CharField(source="contract.reference", read_only=True, default=None)

    class Meta:
        model = Expense
        fields = ["id", "reference", "date", "category", "description", "amount", "contract", "contract_reference", "account",
                  "tax_treatment", "notes", "voided", "void_reason"]


class ExpenseInput(serializers.Serializer):
    date = serializers.DateField()
    category = serializers.ChoiceField(choices=ExpenseCategory.choices)
    description = serializers.CharField()
    amount = serializers.DecimalField(**M, min_value=0)
    account = serializers.PrimaryKeyRelatedField(queryset=FinancialAccount.objects.all())
    contract = serializers.PrimaryKeyRelatedField(queryset=Contract.objects.all(), required=False, allow_null=True)
    tax_treatment = serializers.ChoiceField(choices=["none", "vat_inclusive"], required=False, default="none")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    confirm_duplicate = serializers.BooleanField(required=False, default=False)
    idempotency_key = serializers.CharField(required=False, allow_null=True, default=None)


class TaxPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxPayment
        fields = ["id", "date", "tax_kind", "amount", "account", "reference", "notes", "voided", "void_reason"]
        read_only_fields = ["voided", "void_reason"]


class TaxPaymentInput(serializers.Serializer):
    date = serializers.DateField()
    amount = serializers.DecimalField(**M, min_value=0)
    account = serializers.PrimaryKeyRelatedField(queryset=FinancialAccount.objects.all())
    tax_kind = serializers.CharField(required=False, default="vat_sales")
    reference = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class PriceRevisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PriceRevision
        fields = ["id", "contract_item", "previous_price", "new_price", "confirmed_by", "date", "note"]


class ReviseInput(serializers.Serializer):
    contract_item = serializers.PrimaryKeyRelatedField(queryset=ContractItem.objects.all())
    new_price = serializers.DecimalField(**M, min_value=0)
    confirmed_by = serializers.CharField(required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default="")
    date = serializers.DateField(required=False, allow_null=True, default=None)


class ShareInput(serializers.Serializer):
    name = serializers.CharField(required=False, default="Default")
    contractor_pct = serializers.DecimalField(max_digits=6, decimal_places=3, min_value=0, max_value=100)
    departments = serializers.ListField(child=serializers.DictField(), required=False, default=list)
