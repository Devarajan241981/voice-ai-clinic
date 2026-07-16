from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# Endpoints that already write their own fine-grained audit trail (tool
# calls -> ToolExecutionLog, PMS syncs -> PMSSync) or that are pure
# authentication plumbing with nothing meaningful to attribute yet.
_EXCLUDED_PATH_PREFIXES = ("/api/v1/voice/webhooks/", "/api/v1/auth/", "/admin/jsi18n/")


class AuditLogMiddleware:
    """
    Writes one `AuditLog` row for every mutating request against the
    staff-facing REST API (POST/PUT/PATCH/DELETE), capturing who made it,
    from where, and what it targeted. Read-only GETs are not audited — they
    carry no state change and would dominate the table for no compliance
    value.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if self._should_audit(request, response):
            self._write_audit_log(request, response)
        return response

    def _should_audit(self, request: HttpRequest, response: HttpResponse) -> bool:
        if request.method not in _MUTATING_METHODS:
            return False
        if any(request.path.startswith(prefix) for prefix in _EXCLUDED_PATH_PREFIXES):
            return False
        return 200 <= response.status_code < 300

    def _write_audit_log(self, request: HttpRequest, response: HttpResponse) -> None:
        # Deferred import: keeps this middleware importable before the ORM
        # is fully configured, and avoids a hard import cycle with models
        # that themselves get audited.
        from apps.audit.models import ActorType, AuditLog

        user = getattr(request, "user", None)
        actor_identifier = user.get_username() if user and user.is_authenticated else "anonymous"

        AuditLog.objects.create(
            actor_type=ActorType.STAFF if user and user.is_authenticated else ActorType.SYSTEM,
            actor_identifier=actor_identifier,
            action=f"{request.method.lower()} {request.path}",
            request_id=getattr(request, "request_id", ""),
            ip_address=self._client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
            metadata={"status_code": response.status_code},
        )

    @staticmethod
    def _client_ip(request: HttpRequest) -> str | None:
        forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR")
