"""
Every tool function in `apps.voice.tools` is wrapped with `@log_tool_call`.

This is what makes "the AI never touches the database directly" an
enforceable, auditable fact rather than a design intention: every single
action the agent takes is timed, logged to `ToolExecutionLog` with its
full request/response payload, and given a uniform success/error envelope
— regardless of which of the twelve tools it is or what it does
internally.
"""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import Any, TypeVar

import structlog

from apps.audit.models import ToolExecutionLog, ToolExecutionStatus
from apps.common.exceptions import DomainError

logger = structlog.get_logger(__name__)

F = TypeVar("F", bound=Callable[..., dict])


def _serialize_for_log(value: Any) -> Any:
    """Best-effort JSON-safe snapshot of tool call args/results for the audit log."""
    if isinstance(value, dict):
        return {k: _serialize_for_log(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_serialize_for_log(v) for v in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "hex") and hasattr(value, "version"):  # UUID
        return str(value)
    return value


def log_tool_call(tool_name: str) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        @functools.wraps(func)
        def wrapper(
            *, call_session, idempotency_key: str = "", retell_invocation_id: str = "", **kwargs
        ) -> dict:
            started_at = time.perf_counter()
            request_snapshot = _serialize_for_log(kwargs)
            status = ToolExecutionStatus.SUCCESS
            error_message = ""
            response: dict

            try:
                response = func(call_session=call_session, **kwargs)
            except DomainError as exc:
                status = ToolExecutionStatus.VALIDATION_ERROR
                error_message = exc.message
                response = {"success": False, "error": {"code": exc.code, "message": exc.message}}
            except Exception as exc:
                status = ToolExecutionStatus.ERROR
                error_message = str(exc)
                logger.exception("tool_call_unhandled_exception", tool_name=tool_name)
                response = {
                    "success": False,
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "Something went wrong. Please try again.",
                    },
                }
            finally:
                latency_ms = int((time.perf_counter() - started_at) * 1000)

            ToolExecutionLog.objects.create(
                call_session=call_session,
                tool_name=tool_name,
                retell_invocation_id=retell_invocation_id,
                request_payload=request_snapshot,
                response_payload=_serialize_for_log(response),
                status=status,
                error_message=error_message,
                latency_ms=latency_ms,
                idempotency_key=idempotency_key,
            )
            logger.info(
                "tool_call_completed",
                tool_name=tool_name,
                status=status,
                latency_ms=latency_ms,
                call_session_id=str(call_session.id),
            )
            return response

        return wrapper  # type: ignore[return-value]

    return decorator
