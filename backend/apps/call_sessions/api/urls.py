from rest_framework.routers import DefaultRouter

from apps.call_sessions.api.views import CallbackRequestViewSet, CallSessionViewSet

router = DefaultRouter()
router.register("callbacks", CallbackRequestViewSet, basename="callback-request")
router.register("", CallSessionViewSet, basename="call-session")

urlpatterns = router.urls
