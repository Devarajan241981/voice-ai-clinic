from __future__ import annotations

import datetime as dt

from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.appointments.services.booking_service import book_appointment as _book_appointment
from apps.appointments.services.cancellation_service import (
    cancel_appointment as _cancel_appointment,
)
from apps.appointments.services.reschedule_service import (
    reschedule_appointment as _reschedule_appointment,
)
from apps.appointments.services.slot_finder import find_available_slots
from apps.branches.models import Branch
from apps.common.exceptions import ValidationFailed
from apps.doctors.models import Doctor
from apps.doctors.repositories import search_doctors
from apps.patients.models import Patient
from apps.voice.services.presenters import appointment_summary
from apps.voice.services.responses import ok
from apps.voice.services.time_parser import parse_time_expression
from apps.voice.services.tool_logging import log_tool_call


@log_tool_call("find_slots")
def find_slots(
    *,
    call_session,
    time_phrase: str,
    doctor_id: str | None = None,
    department_slug: str | None = None,
    branch_slug: str | None = None,
    max_results: int = 5,
) -> dict:
    """
    Finds bookable slots. Give either a specific `doctor_id`, or a
    `department_slug` (+ optional `branch_slug`) to search across every
    doctor in that department who's accepting new patients — the Earliest
    Slot Policy always returns candidates in chronological order first, so
    just read out the first few unless the patient asks for something more
    specific like a particular doctor or day.
    """
    parsed = parse_time_expression(time_phrase, reference_now=timezone.now())

    if doctor_id:
        candidate_doctors = [get_object_or_404(Doctor, pk=doctor_id)]
    elif department_slug:
        candidate_doctors = list(
            search_doctors(
                department_slug=department_slug,
                branch_slug=branch_slug,
                accepting_new_patients_only=True,
            )
        )
    else:
        raise ValidationFailed("Provide either doctor_id or department_slug to search for slots.")

    branch = get_object_or_404(Branch, slug=branch_slug) if branch_slug else call_session.branch
    if branch is None:
        raise ValidationFailed("A branch could not be determined for this search.")

    candidates: list[dict] = []
    for doctor in candidate_doctors:
        slots = find_available_slots(
            doctor=doctor,
            branch_id=branch.id,
            window_start=parsed.window_start,
            window_end=parsed.window_end,
            max_results=max_results * 2,
        )
        for slot in slots:
            if not parsed.allows_date(slot.start_time.date()):
                continue
            candidates.append(
                {
                    "doctor_id": str(doctor.id),
                    "doctor_name": doctor.full_name,
                    "branch_id": str(branch.id),
                    "branch_name": branch.name,
                    **slot.as_dict(),
                }
            )

    if parsed.preferred_time:
        candidates.sort(
            key=lambda c: abs(
                (dt.datetime.fromisoformat(c["start_time"]) - parsed.preferred_time).total_seconds()
            )
        )
    else:
        candidates.sort(key=lambda c: c["start_time"])

    return ok(
        {
            "slots": candidates[:max_results],
            "interpreted_time_range": {
                "start": parsed.window_start.isoformat(),
                "end": parsed.window_end.isoformat(),
            },
        }
    )


@log_tool_call("book_appointment")
def book_appointment(
    *,
    call_session,
    patient_id: str,
    doctor_id: str,
    branch_id: str,
    start_time: str,
    end_time: str | None = None,
    reason_for_visit: str = "",
    is_follow_up: bool = False,
    idempotency_key: str = "",
) -> dict:
    """
    Books a confirmed appointment. Always confirm date, time, doctor name,
    and branch back to the patient before calling this.
    """
    patient = get_object_or_404(Patient, pk=patient_id)
    doctor = get_object_or_404(Doctor, pk=doctor_id)
    branch = get_object_or_404(Branch, pk=branch_id)

    parsed_start = dt.datetime.fromisoformat(start_time)
    parsed_end = (
        dt.datetime.fromisoformat(end_time)
        if end_time
        else parsed_start + dt.timedelta(minutes=doctor.consultation_duration_minutes)
    )

    appointment = _book_appointment(
        patient=patient,
        doctor=doctor,
        branch=branch,
        start_time=parsed_start,
        end_time=parsed_end,
        reason_for_visit=reason_for_visit,
        is_follow_up=is_follow_up,
        call_session=call_session,
        idempotency_key=idempotency_key or None,
    )
    return ok(appointment_summary(appointment))


@log_tool_call("reschedule_appointment")
def reschedule_appointment(
    *,
    call_session,
    appointment_id: str,
    new_start_time: str,
    new_end_time: str | None = None,
    reason: str = "",
) -> dict:
    """
    Moves an existing appointment to a new time. The original slot is
    freed and a new appointment row is created.
    """
    appointment = get_object_or_404(Appointment, pk=appointment_id)
    parsed_start = dt.datetime.fromisoformat(new_start_time)
    duration = appointment.end_time - appointment.start_time
    parsed_end = (
        dt.datetime.fromisoformat(new_end_time) if new_end_time else parsed_start + duration
    )

    new_appointment = _reschedule_appointment(
        appointment=appointment,
        new_start_time=parsed_start,
        new_end_time=parsed_end,
        reason=reason,
        call_session=call_session,
    )
    return ok(appointment_summary(new_appointment))


@log_tool_call("cancel_appointment")
def cancel_appointment(
    *,
    call_session,
    appointment_id: str,
    reason: str = "",
    cancelled_by: str = "patient",
) -> dict:
    """Cancels an existing appointment, freeing the slot for other patients."""
    appointment = get_object_or_404(Appointment, pk=appointment_id)
    cancelled = _cancel_appointment(
        appointment=appointment,
        reason=reason,
        cancelled_by=cancelled_by,
        call_session=call_session,
    )
    return ok(appointment_summary(cancelled))


__all__ = ["find_slots", "book_appointment", "reschedule_appointment", "cancel_appointment"]
