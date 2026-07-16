"""
Webhook entry points Retell talks to. Nothing in this file contains
business logic — it authenticates the request (HMAC signature), resolves
or creates the `CallSession` the event belongs to, and dispatches to
`apps.voice.tools` or `apps.call_sessions.services`. Every actual decision
lives one layer down.

NOTE ON PAYLOAD SHAPES: parsing below is intentionally defensive (it
accepts a couple of plausible field-name variants for call/tool-call
identifiers) because Retell's exact JSON contract should be re-verified
against your dashboard's live function/webhook configuration before this
goes to production — see voice/retell/README.md and voice/webhooks/README.md.
"""

from __future__ import annotations

import structlog
from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.call_sessions import services as call_services
from apps.call_sessions.models import CallSession, CallStatus
from apps.voice.services.branch_routing import resolve_branch_for_dialed_number
from apps.voice.services.retell_signature import SIGNATURE_HEADER, verify_signature
from apps.voice.tools import TOOL_REGISTRY

logger = structlog.get_logger(__name__)

_ABNORMAL_DISCONNECTION_REASONS = {
    "dial_failed",
    "error",
    "no_valid_payment",
    "concurrency_limit_reached",
    "unknown",
}


class _SignedWebhookView(APIView):
    """Base class: verifies the Retell HMAC signature before `post()` runs."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "webhook"

    def initial(self, request: Request, *args, **kwargs) -> None:
        super().initial(request, *args, **kwargs)
        signature = request.headers.get(SIGNATURE_HEADER)
        if not verify_signature(
            payload=request.body,
            signature_header=signature,
            secret=settings.RETELL_WEBHOOK_SIGNING_SECRET,
        ):
            logger.warning("retell_webhook_signature_rejected", path=request.path)
            from rest_framework.exceptions import AuthenticationFailed

            raise AuthenticationFailed("Invalid webhook signature.")


class ToolCallWebhookView(_SignedWebhookView):
    """
    POST /api/v1/voice/webhooks/tools/<tool_name>/

    One URL per tool (see voice/tool_schemas/*.json — each schema's `url`
    field points here), so Retell's function-calling config maps directly
    onto `apps.voice.tools.TOOL_REGISTRY` with no name-translation layer.
    """

    def post(self, request: Request, tool_name: str) -> Response:
        tool_function = TOOL_REGISTRY.get(tool_name)
        if tool_function is None:
            return Response(
                {"success": False, "error": {"code": "UNKNOWN_TOOL", "message": tool_name}},
                status=status.HTTP_404_NOT_FOUND,
            )

        body = request.data or {}
        call_payload = body.get("call", {})
        call_id = call_payload.get("call_id") or body.get("call_id", "")
        args = body.get("args") or body.get("arguments") or {}
        invocation_id = body.get("tool_call_id") or body.get("invocation_id", "")

        call_session = call_services.start_call_session(
            retell_call_id=call_id,
            from_number=call_payload.get("from_number", ""),
            to_number=call_payload.get("to_number", ""),
            branch=resolve_branch_for_dialed_number(call_payload.get("to_number", "")),
            agent_id=call_payload.get("agent_id", ""),
        )

        idempotency_key = args.pop("idempotency_key", "") if isinstance(args, dict) else ""
        result = tool_function(
            call_session=call_session,
            idempotency_key=idempotency_key,
            retell_invocation_id=invocation_id,
            **args,
        )
        return Response(result)


class CallLifecycleWebhookView(_SignedWebhookView):
    """
    POST /api/v1/voice/webhooks/call-events/

    Handles Retell's `call_started` / `call_ended` / `call_analyzed`
    events — these keep `CallSession` in sync with reality even when a
    call never triggers a single tool call (e.g. it drops during the
    greeting).
    """

    def post(self, request: Request) -> Response:
        body = request.data or {}
        event = body.get("event", "")
        call_payload = body.get("call", {})
        call_id = call_payload.get("call_id", "")

        if not call_id:
            return Response({"error": "missing call_id"}, status=status.HTTP_400_BAD_REQUEST)

        if event == "call_started":
            call_services.start_call_session(
                retell_call_id=call_id,
                from_number=call_payload.get("from_number", ""),
                to_number=call_payload.get("to_number", ""),
                branch=resolve_branch_for_dialed_number(call_payload.get("to_number", "")),
                agent_id=call_payload.get("agent_id", ""),
            )
            return Response({"acknowledged": True})

        call_session = CallSession.objects.filter(retell_call_id=call_id).first()
        if call_session is None:
            logger.warning("retell_webhook_unknown_call", call_id=call_id, event=event)
            return Response({"acknowledged": True})

        if event == "call_ended":
            disconnection_reason = call_payload.get("disconnection_reason", "")
            is_dropped = disconnection_reason in _ABNORMAL_DISCONNECTION_REASONS
            call_services.end_call_session(
                call_session=call_session,
                status=CallStatus.DROPPED if is_dropped else CallStatus.COMPLETED,
                disconnection_reason=disconnection_reason,
                transcript=call_payload.get("transcript_object", []),
                recording_url=call_payload.get("recording_url", ""),
            )
        elif event == "call_analyzed":
            analysis = call_payload.get("call_analysis", {})
            call_session.outcome = analysis.get("custom_analysis_data", {}).get("outcome", "")
            call_session.detected_language = analysis.get("custom_analysis_data", {}).get(
                "detected_language", call_session.detected_language
            )
            call_session.save(update_fields=["outcome", "detected_language"])

        return Response({"acknowledged": True})
