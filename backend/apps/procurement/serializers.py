from decimal import Decimal
from rest_framework import serializers

from apps.contracts.models import Contract, ContractItem
from apps.finance.models import FinancialAccount

from . import services
from .models import (
    Delivery, GoodsReceipt, PriceRequirement, Procurement, ProcurementItem, Supplier, SupplierPayment,
    SupplierQuotation,
)


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "contact_person", "phone", "email", "location", "notes", "is_active"]


class QuotationSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    total_cost = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta:
        model = SupplierQuotation
        fields = ["id", "requirement", "supplier", "supplier_name", "brand", "specifications", "quoted_unit_price",
                  "quotation_date", "valid_until", "transport_cost", "additional_charges", "total_cost", "notes", "document"]
        read_only_fields = ["requirement"]


class RequirementSerializer(serializers.ModelSerializer):
    quotation_count = serializers.IntegerField(source="quotations.count", read_only=True)

    class Meta:
        model = PriceRequirement
        fields = ["id", "product_name", "specifications", "brand", "quantity", "unit", "contract_item",
                  "preferred_quotation", "selection_reason", "quotation_count", "created_at"]
        read_only_fields = ["preferred_quotation", "selection_reason"]


class SelectInput(serializers.Serializer):
    quotation = serializers.PrimaryKeyRelatedField(queryset=SupplierQuotation.objects.all())
    reason = serializers.CharField(min_length=3)


class POItemInput(serializers.Serializer):
    contract_item = serializers.PrimaryKeyRelatedField(queryset=ContractItem.objects.all())
    quantity_ordered = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    agreed_unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)


class ProcurementCreateInput(serializers.Serializer):
    contract = serializers.PrimaryKeyRelatedField(queryset=Contract.objects.all())
    supplier = serializers.PrimaryKeyRelatedField(queryset=Supplier.objects.all())
    quotation = serializers.PrimaryKeyRelatedField(queryset=SupplierQuotation.objects.all(), required=False, allow_null=True)
    purchase_date = serializers.DateField()
    expected_delivery_date = serializers.DateField(required=False, allow_null=True)
    payment_due_date = serializers.DateField(required=False, allow_null=True)
    additional_charges = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0, required=False, default=0)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = POItemInput(many=True)
    authorise_excess = serializers.BooleanField(required=False, default=False)
    excess_reason = serializers.CharField(required=False, allow_blank=True, default="")


class ProcurementItemSerializer(serializers.ModelSerializer):
    description = serializers.CharField(source="contract_item.description", read_only=True)
    line_total = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    quantity_received = serializers.SerializerMethodField()

    class Meta:
        model = ProcurementItem
        fields = ["id", "contract_item", "description", "quantity_ordered", "agreed_unit_price", "line_total", "quantity_received"]

    def get_quantity_received(self, o):
        return str(services.received_qty(o))


class ProcurementSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    contract_reference = serializers.CharField(source="contract.reference", read_only=True)
    items = ProcurementItemSerializer(many=True, read_only=True)
    summary = serializers.SerializerMethodField()

    class Meta:
        model = Procurement
        fields = ["id", "reference", "contract", "contract_reference", "supplier", "supplier_name", "quotation",
                  "purchase_date", "expected_delivery_date", "payment_due_date", "additional_charges", "status",
                  "cancel_reason", "notes", "items", "summary"]

    def get_summary(self, o):
        return services.po_summary(o)


class ReasonInput(serializers.Serializer):
    reason = serializers.CharField(min_length=3)


class ReceiptItemInput(serializers.Serializer):
    procurement_item = serializers.PrimaryKeyRelatedField(queryset=ProcurementItem.objects.all())
    quantity_received = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))


class ReceiptInput(serializers.Serializer):
    date = serializers.DateField()
    received_by = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = ReceiptItemInput(many=True)


class ReceiptSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()

    class Meta:
        model = GoodsReceipt
        fields = ["id", "procurement", "date", "received_by", "notes", "voided", "void_reason", "items"]

    def get_items(self, o):
        return [dict(procurement_item=i.procurement_item_id, quantity_received=str(i.quantity_received)) for i in o.items.all()]


class PaymentInput(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    date = serializers.DateField()
    account = serializers.PrimaryKeyRelatedField(queryset=FinancialAccount.objects.all())
    kind = serializers.ChoiceField(choices=["deposit", "part", "final"], required=False, default="part")
    method = serializers.ChoiceField(choices=["bank_transfer", "cash", "mobile_money", "cheque", "other"],
                                     required=False, default="bank_transfer")
    transaction_reference = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    idempotency_key = serializers.CharField(required=False, allow_null=True, default=None, max_length=80)


class PaymentSerializer(serializers.ModelSerializer):
    procurement_reference = serializers.CharField(source="procurement.reference", read_only=True)
    supplier_name = serializers.CharField(source="procurement.supplier.name", read_only=True)
    cash_book_reference = serializers.CharField(source="transaction.reference", read_only=True)

    class Meta:
        model = SupplierPayment
        fields = ["id", "procurement", "procurement_reference", "supplier_name", "amount", "date", "kind", "method",
                  "account", "transaction_reference", "cash_book_reference", "notes", "voided", "void_reason"]


class DeliveryItemInput(serializers.Serializer):
    contract_item = serializers.PrimaryKeyRelatedField(queryset=ContractItem.objects.all())
    quantity_delivered = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))


class DeliveryInput(serializers.Serializer):
    contract = serializers.PrimaryKeyRelatedField(queryset=Contract.objects.all())
    date = serializers.DateField()
    destination = serializers.CharField(required=False, allow_blank=True, default="")
    recipient = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = DeliveryItemInput(many=True)
    authorise_excess = serializers.BooleanField(required=False, default=False)
    excess_reason = serializers.CharField(required=False, allow_blank=True, default="")


class DeliverySerializer(serializers.ModelSerializer):
    contract_reference = serializers.CharField(source="contract.reference", read_only=True)
    items = serializers.SerializerMethodField()

    class Meta:
        model = Delivery
        fields = ["id", "reference", "contract", "contract_reference", "date", "destination", "recipient", "notes",
                  "status", "void_reason", "excess_authorised", "excess_reason", "items"]

    def get_items(self, o):
        return [dict(contract_item=i.contract_item_id, description=i.contract_item.description,
                     quantity_delivered=str(i.quantity_delivered)) for i in o.items.select_related("contract_item")]
