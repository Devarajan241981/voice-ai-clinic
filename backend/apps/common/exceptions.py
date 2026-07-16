"""
Domain exceptions and the DRF exception handler that translates them into a
consistent JSON error envelope:

    {"error": {"code": "DOUBLE_BOOKING", "message": "...", "details": {...}}}

Controllers/serializers never build error responses by hand — they raise one
of these, and the handler below does the rest. This keeps error shaping out
of the view layer entirely.
"""

from __future__ import annotations

import structlog
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = structlog.get_logger(__name__)


class DomainError(Exception):
    """Base class for all business-rule violations raised by the services layer."""

    code = "DOMAIN_ERROR"
    http_status = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationFailed(DomainError):
    code = "VALIDATION_FAILED"
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY


class ResourceNotFound(DomainError):
    code = "NOT_FOUND"
    http_status = status.HTTP_404_NOT_FOUND


class ConflictError(DomainError):
    code = "CONFLICT"
    http_status = status.HTTP_409_CONFLICT


class DoubleBookingError(ConflictError):
    code = "DOUBLE_BOOKING"


class SlotUnavailableError(ConflictError):
    code = "SLOT_UNAVAILABLE"


class CancellationNotAllowedError(DomainError):
    code = "CANCELLATION_NOT_ALLOWED"
    http_status = status.HTTP_409_CONFLICT


class IdentityVerificationError(DomainError):
    code = "IDENTITY_VERIFICATION_FAILED"
    http_status = status.HTTP_403_FORBIDDEN


class ExternalServiceError(DomainError):
    """Raised when Retell, Cliniko, or another upstream fails after retries."""

    code = "EXTERNAL_SERVICE_ERROR"
    http_status = status.HTTP_502_BAD_GATEWAY


class IdempotencyConflictError(ConflictError):
    code = "IDEMPOTENCY_CONFLICT"


def api_exception_handler(exc: Exception, context: dict) -> Response | None:
    """Registered as REST_FRAMEWORK.EXCEPTION_HANDLER in settings/base.py."""

    if isinstance(exc, DomainError):
        logger.warning(
            "domain_error",
            code=exc.code,
            message=exc.message,
            details=exc.details,
            view=context.get("view").__class__.__name__ if context.get("view") else None,
        )
        return Response(
            {"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
            status=exc.http_status,
        )

    if isinstance(exc, DjangoValidationError):
        return Response(
            {
                "error": {
                    "code": "VALIDATION_FAILED",
                    "message": "Invalid input.",
                    "details": {"messages": exc.messages},
                }
            },
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if isinstance(exc, Http404):
        return Response(
            {"error": {"code": "NOT_FOUND", "message": str(exc) or "Not found.", "details": {}}},
            status=status.HTTP_404_NOT_FOUND,
        )

    if isinstance(exc, PermissionDenied):
        return Response(
            {
                "error": {
                    "code": "PERMISSION_DENIED",
                    "message": str(exc) or "Forbidden.",
                    "details": {},
                }
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    response = drf_exception_handler(exc, context)
    if response is not None:
        if isinstance(exc, APIException):
            code = getattr(exc, "default_code", "error").upper()
        else:
            code = "ERROR"
        response.data = {"error": {"code": code, "message": str(exc), "details": response.data}}
        return response

    # Unhandled exception: log with full context, return a generic 500 —
    # never leak internals to a caller (which may be an AI voice agent
    # relaying text straight to a patient).
    logger.exception("unhandled_exception", exc_info=exc)
    return Response(
        {
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred. Our team has been notified.",
                "details": {},
            }
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
