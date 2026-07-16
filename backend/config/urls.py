from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView

from apps.common.tokens import RoleClaimTokenObtainPairView
from apps.common.views import HealthCheckView, ReadinessCheckView

api_v1_patterns = [
    path("auth/token/", RoleClaimTokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/token/verify/", TokenVerifyView.as_view(), name="token-verify"),
    path("branches/", include("apps.branches.api.urls")),
    path("doctors/", include("apps.doctors.api.urls")),
    path("patients/", include("apps.patients.api.urls")),
    path("appointments/", include("apps.appointments.api.urls")),
    path("call-sessions/", include("apps.call_sessions.api.urls")),
    path("voice/", include("apps.voice.api.urls")),
    path("pms/", include("apps.pms.api.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", HealthCheckView.as_view(), name="health-check"),
    path("readyz/", ReadinessCheckView.as_view(), name="readiness-check"),
    path("api/v1/", include(api_v1_patterns)),
]
