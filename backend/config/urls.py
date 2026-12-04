from django.urls import include, path

urlpatterns = [
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.finance.urls")),
    path("api/", include("apps.contracts.urls")),
    path("api/", include("apps.procurement.urls")),
    path("api/", include("apps.billing.urls")),
    path("api/", include("apps.sheets.urls")),
]
