from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("tax-rules", views.TaxRuleViewSet, basename="tax-rule")
router.register("invoices", views.InvoiceViewSet, basename="invoice")
router.register("customer-payments", views.CustomerPaymentViewSet, basename="customer-payment")
router.register("expenses", views.ExpenseViewSet, basename="expense")
router.register("tax-payments", views.TaxPaymentViewSet, basename="tax-payment")

urlpatterns = [
    path("", include(router.urls)),
    path("price-revisions/", views.revise_price),
    path("contracts/<int:contract_id>/profitability/", views.profitability),
    path("contracts/<int:contract_id>/quote-vs-invoice/", views.quote_vs_invoice),
    path("tax-summary/", views.tax_summary),
    path("share-scheme/", views.share_scheme),
]
