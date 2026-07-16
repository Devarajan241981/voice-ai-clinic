from __future__ import annotations

import datetime as dt

from apps.call_sessions import services as call_services
from apps.call_sessions.models import CallbackReason
from apps.common.exceptions import ValidationFailed
from apps.voice.services.responses import ok
from apps.voice.services.tool_logging import log_tool_call


@log_tool_call("log_callback")
def log_callback(
    *,
    call_session,
    reason: str,
    phone_number: str = "",
    notes: str = "",
    preferred_window_start: str | None = None,
    preferred_window_end: str | None = None,
) -> dict:
    """
    Logs a request to call the patient back — for a dropped/incomplete
    booking, an explicit human escalation, or "call me back after 5". Use
    this whenever you cannot finish resolving the patient's request on this
    call, per the Callback Policy and Human Escalation Policy.
    """
    if reason not in CallbackReason.values:
        raise ValidationFailed(f"'{reason}' is not a recognized callback reason.")

    callback = call_services.log_callback(
        phone_number=phone_number or call_session.from_number,
        reason=reason,
        patient=call_session.patient,
        branch=call_session.branch,
        notes=notes,
        preferred_window_start=(
            dt.datetime.fromisoformat(preferred_window_start) if preferred_window_start else None
        ),
        preferred_window_end=(
            dt.datetime.fromisoformat(preferred_window_end) if preferred_window_end else None
        ),
        originating_call_session=call_session,
    )
    return ok({"callback_id": str(callback.id), "status": callback.status})


@log_tool_call("resume_call")
def resume_call(*, call_session, phone_number: str = "") -> dict:
    """
    Checks whether this caller has a recently dropped call that never
    finished, and if so, rehydrates that conversation's memory onto this
    call so the patient doesn't have to repeat themselves — per the Dropped
    Call Policy. Call this once, near the very start of the conversation.
    """
    dropped = call_services.find_resumable_dropped_call(phone_number or call_session.from_number)
    if not dropped:
        return ok({"resumed": False})

    restored_state = call_services.link_resumed_call(
        new_call_session=call_session, dropped_call_session=dropped
    )
    return ok(
        {
            "resumed": True,
            "previous_call_outcome": dropped.outcome,
            "restored_state": restored_state,
        }
    )


__all__ = ["log_callback", "resume_call"]
