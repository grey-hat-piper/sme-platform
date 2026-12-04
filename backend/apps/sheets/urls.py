from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("price-sheets", views.SheetViewSet, basename="price-sheet")
from django.urls import path  # noqa: E402

urlpatterns = router.urls + [
    path("directory/suppliers/", views.suppliers_directory),
    path("directory/items/", views.items_directory),
]
