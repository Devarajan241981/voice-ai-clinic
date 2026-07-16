"""Business logic for call lifecycle, dropped-call detection, and callbacks."""

from __future__ import annotations

import datetime as dt

import structlog
from django.db import transaction
from django.utils import timezone

from apps.call_sessions.models import (
    CallbackRequest,
    CallbackStatus,
    CallDirection,
    CallSession,
    CallStatus,
)
from apps.call_sessions.state_store import get_state_store, restore_from_db

logger = structlog.get_logger(__name__)

_DROPPED_CALL_RESUME_WINDOW_MINUTES = 30


def start_call_session(
    *,
    retell_call_id: str,
    from_number: str,
    to_number: str,
    branch=None,
    agent_id: str = "",
    direction: str = CallDirection.INBOUND,
) -> CallSession:
    """
    `get_or_create` on `retell_call_id` makes this safe against Retell
    redelivering a `call_started` webhook — a duplicate delivery returns
    the same row instead of creating a phantom second call.
    """
    call_session, created = CallSession.objects.get_or_create(
        retell_call_id=retell_call_id,
        defaults={
            "from_number": from_number,
            "to_number": to_number,
            "branch": branch,
            "retell_agent_id": agent_id,
            "direction": direction,
            "status": CallStatus.IN_PROGRESS,
            "started_at": timezone.now(),
        },
    )
    if created:
        logger.info(
            "call_session_started", call_session_id=str(call_session.id), from_number=from_number
        )
    return call_session


def find_resumable_dropped_call(from_number: str) -> CallSession | None:
    """
    Used by `resume_call`: if this phone number had a call that dropped in
    the last 30 minutes and was never followed up, treat this new inbound
    call as a continuation rather than starting cold.
    """
    cutoff = timezone.now() - dt.timedelta(minutes=_DROPPED_CALL_RESUME_WINDOW_MINUTES)
    return (
        CallSession.objects.filter(
            from_number=from_number,
            was_dropped=True,
            ended_at__gte=cutoff,
            resumed_by__isnull=True,
        )
        .order_by("-ended_at")
        .first()
    )


def link_resumed_call(*, new_call_session: CallSession, dropped_call_session: CallSession) -> dict:
    """Links the new call to the dropped one and rehydrates its conversation state."""
    new_call_session.resumed_from = dropped_call_session
    new_call_session.patient_id = new_call_session.patient_id or dropped_call_session.patient_id
    new_call_session.branch_id = new_call_session.branch_id or dropped_call_session.branch_id
    new_call_session.save(update_fields=["resumed_from", "patient", "branch"])

    restored_state = restore_from_db(str(dropped_call_session.id))
    if restored_state:
        get_state_store().set(str(new_call_session.id), restored_state)
    logger.info(
        "call_resumed",
        new_call_session_id=str(new_call_session.id),
        dropped_call_session_id=str(dropped_call_session.id),
    )
    return restored_state


def end_call_session(
    *,
    call_session: CallSession,
    status: str,
    disconnection_reason: str = "",
    transcript: list | None = None,
    outcome: str = "",
    recording_url: str = "",
) -> CallSession:
    now = timezone.now()
    call_session.status = status
    call_session.ended_at = now
    call_session.disconnection_reason = disconnection_reason
    call_session.was_dropped = status == CallStatus.DROPPED
    if transcript is not None:
        call_session.transcript = transcript
    if outcome:
        call_session.outcome = outcome
    if recording_url:
        call_session.recording_url = recording_url
    if call_session.started_at:
        call_session.duration_seconds = int((now - call_session.started_at).total_seconds())

    call_session.save(
        update_fields=[
            "status",
            "ended_at",
            "disconnection_reason",
            "was_dropped",
            "transcript",
            "outcome",
            "recording_url",
            "duration_seconds",
        ]
    )
    logger.info(
        "call_session_ended", call_session_id=str(call_session.id), status=status, outcome=outcome
    )
    return call_session


def log_callback(
    *,
    phone_number: str,
    reason: str,
    patient=None,
    branch=None,
    notes: str = "",
    preferred_window_start: dt.datetime | None = None,
    preferred_window_end: dt.datetime | None = None,
    originating_call_session: CallSession | None = None,
) -> CallbackRequest:
    with transaction.atomic():
        callback = CallbackRequest.objects.create(
            patient=patient,
            phone_number=phone_number,
            branch=branch,
            reason=reason,
            notes=notes,
            preferred_window_start=preferred_window_start,
            preferred_window_end=preferred_window_end,
            originating_call_session=originating_call_session,
            status=CallbackStatus.PENDING,
        )
    logger.info("callback_logged", callback_id=str(callback.id), reason=reason)
    return callback
