"""
Custom JWT claims for staff/admin authentication.

Clinic staff accounts are plain `django.contrib.auth.User` rows with a
one-to-one `apps.common.models.StaffProfile` (created via Django admin, or
`manage.py shell` for bootstrapping the first admin). We embed the staff
role as a `role` claim on the access token so `HasScopedRole` can enforce
RBAC without a DB hit on every request.
"""

from __future__ import annotations

from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView


class RoleClaimTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        profile = getattr(user, "staff_profile", None)
        token["role"] = profile.role if profile else "staff"
        token["full_name"] = user.get_full_name() or user.get_username()
        return token


class RoleClaimTokenObtainPairView(TokenObtainPairView):
    serializer_class = RoleClaimTokenObtainPairSerializer
