"""Hindi: a returning patient cancels an existing appointment."""

from __future__ import annotations

import datetime as dt

from django.utils import timezone

from eval.harness.fixtures import make_clinic_context
from eval.harness.scenario import Scenario, Turn
from tests.factories import PatientFactory


def _setup(call_session):
    context = make_clinic_context(call_session)
    patient = PatientFactory(phone_number="+919833333333")
    call_session.from_number = patient.phone_number
    call_session.save(update_fields=["from_number"])

    from apps.appointments.services.booking_service import book_appointment
    from apps.branches.models import Branch
    from apps.doctors.models import Doctor

    start = timezone.now() + dt.timedelta(days=3)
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
    id="hi_cancel_appointment",
    name="Patient apni appointment cancel karta hai (Hindi)",
    language="hindi",
    description="Ek registered patient apni appointment cancel karne ke liye call karta hai.",
    setup=_setup,
    tags=["cancellation"],
    turns=[
        Turn(speaker="patient", text="Namaste, mujhe apni appointment cancel karni hai."),
        Turn(
            speaker="agent",
            text="Zaroor, ek minute dijiye.",
            tool_name="search_patient",
            tool_args={"phone_number": "$context.patient_phone"},
        ),
        Turn(speaker="agent", text="Kya main is appointment ko cancel kar doon?"),
        Turn(speaker="patient", text="Haan, please cancel kar dijiye."),
        Turn(
            speaker="agent",
            text="Theek hai, cancel kar rahi hoon.",
            tool_name="cancel_appointment",
            tool_args={
                "appointment_id": "$context.appointment_id",
                "reason": "patient ka schedule badal gaya",
            },
        ),
        Turn(speaker="agent", text="Aapki appointment cancel ho gayi hai. Kuch aur chahiye?"),
        Turn(speaker="patient", text="Nahi, dhanyavaad."),
    ],
)
