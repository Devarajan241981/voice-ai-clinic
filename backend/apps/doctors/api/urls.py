from rest_framework.routers import DefaultRouter

from apps.doctors.api.views import DoctorAvailabilityViewSet, DoctorViewSet

router = DefaultRouter()
router.register("availability", DoctorAvailabilityViewSet, basename="doctor-availability")
router.register("", DoctorViewSet, basename="doctor")

urlpatterns = router.urls
