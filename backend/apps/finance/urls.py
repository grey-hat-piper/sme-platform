from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("accounts", views.AccountViewSet, basename="account")
router.register("categories", views.CategoryViewSet, basename="category")
router.register("transactions", views.TransactionViewSet, basename="transaction")
router.register("loans", views.LoanViewSet, basename="loan")
router.register("funding", views.FundingViewSet, basename="funding")
router.register("opening-items", views.OpeningItemViewSet, basename="opening-item")
router.register("audit-log", views.AuditLogViewSet, basename="audit-log")

urlpatterns = [
    path("", include(router.urls)),
    path("opening-position/", views.opening_position),
    path("financial-position/", views.financial_position),
]
