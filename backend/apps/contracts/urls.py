from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("customers", views.CustomerViewSet, basename="customer")
router.register("contracts", views.ContractViewSet, basename="contract")
router.register("contract-items", views.ContractItemViewSet, basename="contract-item")
router.register("documents", views.DocumentViewSet, basename="document")

urlpatterns = [path("", include(router.urls))]
