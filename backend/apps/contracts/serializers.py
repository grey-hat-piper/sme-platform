from rest_framework import serializers

from apps.finance.models import FundingContribution, Loan

from . import services
from .models import Contract, ContractFundingAllocation, ContractItem, Customer, Document


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "category", "contact_person", "phone", "email", "address", "tax_id",
                  "gifmis_reference", "payment_terms", "notes", "is_active"]


class ContractItemSerializer(serializers.ModelSerializer):
    total_selling = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    estimated_total_cost = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta:
        model = ContractItem
        fields = ["id", "contract", "line_no", "description", "specifications", "brand", "quantity_required",
                  "unit", "estimated_unit_cost", "unit_selling_price", "total_selling", "estimated_total_cost"]
        read_only_fields = ["contract", "line_no"]


class ContractSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    category = serializers.CharField(read_only=True)
    reference = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Contract
        fields = ["id", "reference", "customer_reference", "customer", "customer_name", "category", "title",
                  "description", "contract_date", "expected_completion_date", "contract_value", "currency", "status"]
        read_only_fields = ["status"]

    def validate_reference(self, value):
        qs = Contract.objects.filter(reference=value) if value else Contract.objects.none()
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
            if value and value != self.instance.reference:
                raise serializers.ValidationError("A contract reference cannot be changed once created.")
        if qs.exists():
            raise serializers.ValidationError("A contract with this reference already exists.")
        return value


class StatusInput(serializers.Serializer):
    status = serializers.ChoiceField(choices=["active", "completed", "cancelled"])
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class AllocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContractFundingAllocation
        fields = ["id", "contract", "funding", "loan", "amount", "date", "notes", "released", "released_reason"]
        read_only_fields = ["contract", "released", "released_reason"]
        extra_kwargs = {"funding": {"required": False, "allow_null": True}, "loan": {"required": False, "allow_null": True}}


class ReleaseInput(serializers.Serializer):
    reason = serializers.CharField(min_length=3)


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "doc_type", "title", "storage_path", "original_filename", "content_type", "size_bytes",
                  "contract", "customer", "notes", "created_at"]
        read_only_fields = fields


class UploadRequestInput(serializers.Serializer):
    filename = serializers.CharField(max_length=255)
    content_type = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    size_bytes = serializers.IntegerField(min_value=1)
    doc_type = serializers.ChoiceField(choices=[c[0] for c in Document._meta.get_field("doc_type").choices])
    title = serializers.CharField(max_length=200)
    contract = serializers.PrimaryKeyRelatedField(queryset=Contract.objects.all(), required=False, allow_null=True)
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all(), required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
