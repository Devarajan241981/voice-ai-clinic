from rest_framework.routers import DefaultRouter

from apps.pms.api.views import PMSSyncViewSet

router = DefaultRouter()
router.register("sync", PMSSyncViewSet, basename="pms-sync")

urlpatterns = router.urls
