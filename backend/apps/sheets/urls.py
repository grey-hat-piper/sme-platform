from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("price-sheets", views.SheetViewSet, basename="price-sheet")
urlpatterns = router.urls
