"""
English: two patients both try to book the same doctor at the same exact
time. The second attempt must be rejected with SLOT_UNAVAILABLE and the
agent must recover gracefully by finding a fresh slot — proving the
double-booking guarantee end to end through the exact tool-call path
production uses, not just at the model layer (see
`apps.appointments.tests.test_booking_service` for the lower-level unit
tests of the same guarantee).
"""

from __future__ import annotations

import datetime as dt

from django.utils import timezone

from eval.harness.fixtures import make_clinic_context
from eval.harness.scenario import Scenario, Turn
from tests.factories import PatientFactory


def _setup(call_session):
    context = make_clinic_context(call_session)

    caller = PatientFactory()
    context["patient_id"] = str(caller.id)

    # Pin a concrete, already-taken slot: next Monday 09:00 local.
    from apps.branches.models import Branch
    from apps.doctors.models import Doctor, Weekday

    today = timezone.localdate()
    days_ahead = (Weekday.MONDAY - today.weekday()) % 7 or 7
    monday = today + dt.timedelta(days=days_ahead)
    tzinfo = timezone.get_current_timezone()
    taken_start = dt.datetime.combine(monday, dt.time(9, 0), tzinfo=tzinfo)
    context["taken_start_iso"] = taken_start.isoformat()
    context["taken_end_iso"] = (taken_start + dt.timedelta(minutes=15)).isoformat()

    other_patient_who_already_booked = PatientFactory()
    from apps.appointments.services.booking_service import book_appointment

    book_appointment(
        patient=other_patient_who_already_booked,
        doctor=Doctor.objects.get(pk=context["doctor_id"]),
        branch=Branch.objects.get(pk=context["branch_id"]),
        start_time=taken_start,
        end_time=taken_start + dt.timedelta(minutes=15),
    )
    return context


SCENARIO = Scenario(
    id="en_double_booking_conflict",
    name="Double-booking is rejected and recovered from (English)",
    language="english",
    description="Two patients want the exact same slot; the second must be rejected and recovered.",
    setup=_setup,
    tags=["conflict", "double_booking"],
    turns=[
        Turn(speaker="patient", text="I'd like to book with this doctor on Monday at 9am."),
        Turn(
            speaker="agent",
            text="Let me try booking that for you.",
            tool_name="book_appointment",
            tool_args={
                "patient_id": "$context.patient_id",
                "doctor_id": "$context.doctor_id",
                "branch_id": "$context.branch_id",
                "start_time": "$context.taken_start_iso",
                "end_time": "$context.taken_end_iso",
            },
            expect_success=False,
        ),
        Turn(speaker="agent", text="Ah, that slot was just taken — let me find you the next one."),
        Turn(
            speaker="agent",
            text="Checking alternatives.",
            tool_name="find_slots",
            tool_args={"time_phrase": "next week", "doctor_id": "$context.doctor_id"},
        ),
        Turn(speaker="agent", text="I have a slot right after, at 9:15 — would that work?"),
        Turn(speaker="patient", text="Yes, that's fine."),
    ],
)
