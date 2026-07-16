from __future__ import annotations

import datetime as dt

from apps.appointments.repositories import most_recent_completed_for_patient
from apps.common.exceptions import ValidationFailed
from apps.patients import services as patient_services
from apps.voice.services.presenters import patient_summary
from apps.voice.services.responses import ok
from apps.voice.services.tool_logging import log_tool_call


def _parse_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationFailed(f"'{value}' is not a valid date (expected YYYY-MM-DD).") from exc


@log_tool_call("search_patient")
def search_patient(
    *,
    call_session,
    phone_number: str,
    first_name: str | None = None,
    date_of_birth: str | None = None,
) -> dict:
    """
    Looks up a caller by phone number. This is the FIRST tool call on
    almost every inbound call — Retell passes the caller's number
    automatically. If more than one patient shares that number (a shared
    household line), pass `first_name`/`date_of_birth` from whatever the
    caller has already told you to disambiguate, per the Identity
    Verification Policy.
    """
    result = patient_services.find_or_disambiguate(
        phone_number=phone_number,
        first_name=first_name,
        date_of_birth=_parse_date(date_of_birth),
    )

    if result.status == "matched":
        if not call_session.patient_id:
            call_session.patient = result.patient
            call_session.save(update_fields=["patient"])
        return ok({"status": "matched", "patient": patient_summary(result.patient)})

    if result.status == "ambiguous":
        return ok(
            {
                "status": "ambiguous",
                "candidates": [patient_summary(p) for p in result.candidates],
                "message": "More than one patient uses this number — ask for name and DOB.",
            }
        )

    return ok({"status": "not_found", "patient": None})


@log_tool_call("create_patient")
def create_patient(
    *,
    call_session,
    phone_number: str,
    first_name: str,
    last_name: str = "",
    date_of_birth: str | None = None,
    gender: str = "U",
    preferred_language: str = "en",
    email: str = "",
) -> dict:
    """Registers a new patient. Safe to call twice with the same details — no duplicate created."""
    patient, created = patient_services.create_patient(
        phone_number=phone_number,
        first_name=first_name,
        last_name=last_name,
        date_of_birth=_parse_date(date_of_birth),
        gender=gender,
        preferred_language=preferred_language,
        email=email,
        home_branch=call_session.branch,
    )
    if not call_session.patient_id:
        call_session.patient = patient
        call_session.save(update_fields=["patient"])
    return ok({"created": created, "patient": patient_summary(patient)})


@log_tool_call("get_previous_visit")
def get_previous_visit(*, call_session, patient_id: str) -> dict:
    """Returns the patient's most recent completed visit, if any — for follow-ups and context."""
    appointment = most_recent_completed_for_patient(patient_id)
    if not appointment:
        return ok({"has_previous_visit": False})
    return ok(
        {
            "has_previous_visit": True,
            "doctor_name": appointment.doctor.full_name,
            "department": appointment.doctor.department.name,
            "branch_name": appointment.branch.name,
            "visit_date": appointment.start_time.date().isoformat(),
            "reason_for_visit": appointment.reason_for_visit,
        }
    )


__all__ = ["search_patient", "create_patient", "get_previous_visit"]
