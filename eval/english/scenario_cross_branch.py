"""
English: the patient's home branch has no availability at all for this
doctor, but the same doctor practices at the clinic's other branch. The
agent must offer the cross-branch slot explicitly rather than reporting
no availability anywhere.
"""

from __future__ import annotations

import datetime as dt

from apps.doctors.models import AvailabilityType, Weekday
from eval.harness.scenario import Scenario, Turn
from tests.factories import BranchFactory, DoctorAvailabilityFactory, DoctorFactory, PatientFactory


def _setup(call_session):
    home_branch = BranchFactory()
    other_branch = BranchFactory()
    doctor = DoctorFactory()
    patient = PatientFactory()

    # Doctor only practices at the OTHER branch — home branch genuinely
    # has zero DoctorAvailability rows for them.
    DoctorAvailabilityFactory(
        doctor=doctor,
        branch=other_branch,
        availability_type=AvailabilityType.RECURRING,
        weekday=Weekday.WEDNESDAY,
        start_time=dt.time(10, 0),
        end_time=dt.time(14, 0),
    )

    call_session.branch = home_branch
    call_session.save(update_fields=["branch"])

    return {
        "patient_id": str(patient.id),
        "doctor_id": str(doctor.id),
        "branch_slug": home_branch.slug,
        "other_branch_id": str(other_branch.id),
        "other_branch_slug": other_branch.slug,
    }


SCENARIO = Scenario(
    id="en_cross_branch_scheduling",
    name="Cross-branch scheduling when the home branch has no slots (English)",
    language="english",
    description="Doctor has no availability at the home branch at all, but does at the other one.",
    setup=_setup,
    tags=["cross_branch", "booking"],
    turns=[
        Turn(speaker="patient", text="I'd like an appointment with this doctor, any weekday."),
        Turn(
            speaker="agent",
            text="Let me check this branch first.",
            tool_name="find_slots",
            tool_args={
                "time_phrase": "any weekday",
                "doctor_id": "$context.doctor_id",
                "branch_slug": "$context.branch_slug",
            },
        ),
        Turn(
            speaker="agent",
            text="Nothing here — let me check our other branch.",
            tool_name="find_slots",
            tool_args={
                "time_phrase": "any weekday",
                "doctor_id": "$context.doctor_id",
                "branch_slug": "$context.other_branch_slug",
            },
        ),
        Turn(
            speaker="agent",
            text="They have availability Wednesday at 10am at our other branch — would that work?",
        ),
        Turn(speaker="patient", text="Sure, that works for me."),
        Turn(
            speaker="agent",
            text="Booking that now.",
            tool_name="book_appointment",
            tool_args={
                "patient_id": "$context.patient_id",
                "doctor_id": "$context.doctor_id",
                "branch_id": "$context.other_branch_id",
            },
            bind_from_previous={
                "start_time": "find_slots.data.slots.0.start_time",
                "end_time": "find_slots.data.slots.0.end_time",
            },
        ),
        Turn(speaker="agent", text="You're all set for Wednesday at 10am at our other branch."),
    ],
)
