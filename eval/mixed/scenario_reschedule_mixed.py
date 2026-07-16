"""Mixed: a code-switched reschedule conversation."""

from __future__ import annotations

import datetime as dt

from django.utils import timezone

from eval.harness.fixtures import make_clinic_context
from eval.harness.scenario import Scenario, Turn
from tests.factories import PatientFactory


def _setup(call_session):
    context = make_clinic_context(call_session)
    patient = PatientFactory(phone_number="+919855555555")
    call_session.from_number = patient.phone_number
    call_session.save(update_fields=["from_number"])

    from apps.appointments.services.booking_service import book_appointment
    from apps.branches.models import Branch
    from apps.doctors.models import Doctor

    start = timezone.now() + dt.timedelta(days=2)
    appointment = book_appointment(
        patient=patient,
        doctor=Doctor.objects.get(pk=context["doctor_id"]),
        branch=Branch.objects.get(pk=context["branch_id"]),
        start_time=start,
        end_time=start + dt.timedelta(minutes=15),
    )
    context["appointment_id"] = str(appointment.id)
    context["patient_phone"] = patient.phone_number
    return context


SCENARIO = Scenario(
    id="mixed_reschedule",
    name="Code-switched reschedule conversation (Mixed)",
    language="mixed",
    description="Patient asks to move an appointment, mixing Hindi and English throughout.",
    setup=_setup,
    tags=["reschedule", "code_switching"],
    turns=[
        Turn(speaker="patient", text="Hi, mera appointment hai is week — reschedule karna hai."),
        Turn(
            speaker="agent",
            text="Sure, let me pull that up.",
            tool_name="search_patient",
            tool_args={"phone_number": "$context.patient_phone"},
        ),
        Turn(speaker="patient", text="Next week ke liye kar dijiye, koi bhi din."),
        Turn(
            speaker="agent",
            text="Checking new slots for you.",
            tool_name="find_slots",
            tool_args={"time_phrase": "next week", "doctor_id": "$context.doctor_id"},
        ),
        Turn(speaker="agent", text="Monday 9am available hai — isko book kar doon?"),
        Turn(speaker="patient", text="Haan, that works."),
        Turn(
            speaker="agent",
            text="Rescheduling now.",
            tool_name="reschedule_appointment",
            tool_args={"appointment_id": "$context.appointment_id"},
            bind_from_previous={"new_start_time": "find_slots.data.slots.0.start_time"},
        ),
        Turn(speaker="agent", text="Done — aapki nayi appointment Monday 9am ko hai."),
    ],
)
