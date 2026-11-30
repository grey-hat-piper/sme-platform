from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("price-requirements", views.RequirementViewSet, basename="price-requirement")
router.register("quotations", views.QuotationViewSet, basename="quotation")
router.register("procurements", views.ProcurementViewSet, basename="procurement")
router.register("goods-receipts", views.ReceiptViewSet, basename="goods-receipt")
router.register("supplier-payments", views.SupplierPaymentViewSet, basename="supplier-payment")
router.register("deliveries", views.DeliveryViewSet, basename="delivery")

urlpatterns = [
    path("", include(router.urls)),
    path("contracts/<int:contract_id>/progress/", views.contract_progress),
    path("supplier-balances/", views.supplier_balances),
]
