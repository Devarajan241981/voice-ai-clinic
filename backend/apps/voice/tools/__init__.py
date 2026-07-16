"""
The only interface the voice AI has to this system's data. Every function
here is logged (via `@log_tool_call`), timed, and idempotent where the
operation demands it (booking, patient creation). Retell's function-calling
mechanism invokes these by name through `apps.voice.api.views` — nothing
else in this codebase should ever call into `apps.*.services` on the AI's
behalf, and this module's tools should never be called directly except
through that one dispatch path.
"""

from apps.voice.tools.appointments import (
    book_appointment,
    cancel_appointment,
    find_slots,
    reschedule_appointment,
)
from apps.voice.tools.calls import log_callback, resume_call
from apps.voice.tools.directory import search_branch, search_doctor
from apps.voice.tools.patients import create_patient, get_previous_visit, search_patient
from apps.voice.tools.pms import sync_to_pms

TOOL_REGISTRY = {
    "search_patient": search_patient,
    "create_patient": create_patient,
    "find_slots": find_slots,
    "book_appointment": book_appointment,
    "cancel_appointment": cancel_appointment,
    "reschedule_appointment": reschedule_appointment,
    "search_branch": search_branch,
    "search_doctor": search_doctor,
    "get_previous_visit": get_previous_visit,
    "log_callback": log_callback,
    "resume_call": resume_call,
    "sync_to_pms": sync_to_pms,
}

__all__ = [*TOOL_REGISTRY.keys(), "TOOL_REGISTRY"]
