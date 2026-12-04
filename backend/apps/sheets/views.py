from django.http import HttpResponse
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from . import services
from .models import PriceSheet, SheetItem

M = dict(max_digits=14, decimal_places=2, required=False, allow_null=True)


class ItemSerializer(serializers.ModelSerializer):
    buying_price = serializers.DecimalField(**M)
    director_price = serializers.DecimalField(**M)
    selling_price = serializers.DecimalField(**M)
    bulk_buying_override = serializers.DecimalField(**M)
    store_prices = serializers.ListField(child=serializers.CharField(allow_null=True, allow_blank=True), required=False)

    class Meta:
        model = SheetItem
        fields = ["item", "quantity", "unit", "store_prices", "supplier", "phone", "buying_price", "bulk_buying_override", "director_price", "selling_price"]


class SheetSerializer(serializers.ModelSerializer):
    items = ItemSerializer(many=True, required=False)
    computed_items = serializers.SerializerMethodField()
    totals = serializers.SerializerMethodField()

    class Meta:
        model = PriceSheet
        fields = ["id", "title", "customer", "date", "store_labels", "transport", "vat_rate", "withholding_rate", "notes",
                  "items", "computed_items", "totals", "updated_at"]

    def get_computed_items(self, o): return [services.item_row(i) for i in o.items.all()]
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

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser], url_path="import")
    def import_file(self, request):
        f = request.FILES.get("file")
        if not f:
            return Response({"detail": "Choose an .xlsx file."}, status=400)
        try:
            return Response(SheetSerializer(services.import_xlsx(f)).data, status=201)
        except Exception as e:  # unreadable or unexpected layout
            return Response({"detail": f"Could not read this file: {e}"}, status=400)
