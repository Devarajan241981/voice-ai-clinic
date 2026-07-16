from __future__ import annotations

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView


class HasScopedRole(BasePermission):
    """
    RBAC gate for staff-facing endpoints. Reads the `role` custom claim
    embedded in the JWT access token (see apps.common.tokens) and checks it
    against `view.allowed_roles`. Views that don't declare `allowed_roles`
    allow any authenticated user through.
    """

    def has_permission(self, request: Request, view: APIView) -> bool:
        allowed_roles = getattr(view, "allowed_roles", None)
        if not allowed_roles:
            return bool(request.user and request.user.is_authenticated)

        token_role = getattr(request.auth, "get", lambda *_: None)("role") if request.auth else None
        return bool(request.user and request.user.is_authenticated and token_role in allowed_roles)


class IsInternalServiceCall(BasePermission):
    """
    Used by endpoints that must only ever be called by our own webhook layer
    (never directly by an external client), gated on a shared internal
    secret header rather than a user JWT.
    """

    def has_permission(self, request: Request, view: APIView) -> bool:
        from django.conf import settings

        provided = request.headers.get("X-Internal-Service-Key", "")
        expected = getattr(settings, "INTERNAL_SERVICE_KEY", "")
        return bool(expected) and provided == expected
