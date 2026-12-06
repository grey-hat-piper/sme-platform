from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("master/suppliers", views.SupplierViewSet, basename="master-supplier")
router.register("master/products", views.ProductViewSet, basename="master-product")
router.register("master/stores", views.StoreViewSet, basename="master-store")
router.register("master/customers", views.CustomerViewSet, basename="master-customer")
router.register("cash-accounts", views.AccountViewSet, basename="cash-account")
router.register("cash-transactions", views.TransactionViewSet, basename="cash-transaction")
router.register("cash-loans", views.LoanViewSet, basename="cash-loan")
router.register("supply-contracts", views.ContractViewSet, basename="supply-contract")
router.register("price-sheets", views.SheetViewSet, basename="price-sheet")
from django.urls import path  # noqa: E402

urlpatterns = router.urls + [
    path("dashboard/", views.dashboard),
    path("accounts-summary/", views.accounts_summary),
    path("market-prices/", views.market_prices),
    path("market-prices/<int:product_id>/", views.set_market_prices),
    path("directory/items/", views.items_directory),
]
