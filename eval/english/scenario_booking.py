"""English: new patient calls, registers, and books an appointment."""

from __future__ import annotations

from eval.harness.fixtures import make_clinic_context
from eval.harness.scenario import Scenario, Turn


def _setup(call_session):
    context = make_clinic_context(call_session)
    call_session.from_number = "+919811111111"
    call_session.save(update_fields=["from_number"])
    context["phone_number"] = call_session.from_number
    return context


SCENARIO = Scenario(
    id="en_new_patient_booking",
    name="New patient books an appointment (English)",
    language="english",
    description="A first-time caller registers and books the earliest available slot next week.",
    setup=_setup,
    tags=["booking", "new_patient"],
    turns=[
        Turn(
            speaker="agent",
            text="Thank you for calling Apollo Hospitals. How can I help you today?",
        ),
        Turn(speaker="patient", text="Hi, I'd like to book an appointment please."),
        Turn(
            speaker="agent",
            text="Sure — could I get your phone number to check our records?",
            tool_name="search_patient",
            tool_args={"phone_number": "$context.phone_number"},
        ),
        Turn(speaker="agent", text="I don't see you in our system yet — could I get your name?"),
        Turn(
            speaker="agent",
            text="Thanks, Priya. Let me get you registered.",
            tool_name="create_patient",
            tool_args={
                "phone_number": "$context.phone_number",
                "first_name": "Priya",
                "last_name": "Sharma",
            },
        ),
        Turn(speaker="patient", text="I'd like to see a doctor sometime next week."),
        Turn(
            speaker="agent",
            text="Let me check availability for you.",
            tool_name="find_slots",
            tool_args={"time_phrase": "next week", "doctor_id": "$context.doctor_id"},
        ),
        Turn(speaker="agent", text="I have Monday at 9am — shall I book that?"),
        Turn(speaker="patient", text="Yes, please."),
        Turn(
            speaker="agent",
            text="Booking that now.",
            tool_name="book_appointment",
            tool_args={
                "doctor_id": "$context.doctor_id",
                "branch_id": "$context.branch_id",
                "reason_for_visit": "General checkup",
            },
            bind_from_previous={
                "patient_id": "create_patient.data.patient.patient_id",
                "start_time": "find_slots.data.slots.0.start_time",
                "end_time": "find_slots.data.slots.0.end_time",
            },
        ),
        Turn(speaker="agent", text="You're all set for Monday at 9am. Anything else?"),
        Turn(speaker="patient", text="No, that's all, thank you."),
    ],
)
