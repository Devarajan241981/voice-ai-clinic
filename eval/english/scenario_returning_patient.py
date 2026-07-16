"""English: a returning patient books a follow-up with their usual doctor."""

from __future__ import annotations

from eval.harness.fixtures import make_returning_patient
from eval.harness.scenario import Scenario, Turn

SCENARIO = Scenario(
    id="en_returning_patient_followup",
    name="Returning patient books a follow-up (English)",
    language="english",
    description="A known patient calls back and is recognized immediately from their phone number.",
    setup=make_returning_patient,
    tags=["booking", "returning_patient"],
    turns=[
        Turn(
            speaker="agent",
            text="Thank you for calling Apollo Hospitals. How can I help you today?",
        ),
        Turn(speaker="patient", text="Hi, I need to see my doctor again for a follow-up."),
        Turn(
            speaker="agent",
            text="Let me pull up your details.",
            tool_name="search_patient",
            tool_args={"phone_number": "$context.patient_phone"},
        ),
        Turn(
            speaker="agent",
            text="Checking your last visit.",
            tool_name="get_previous_visit",
            tool_args={},
            bind_from_previous={"patient_id": "search_patient.data.patient.patient_id"},
        ),
        Turn(
            speaker="patient", text="Yes, I'd like to see the same doctor again, next week is fine."
        ),
        Turn(
            speaker="agent",
            text="Let me check their availability.",
            tool_name="find_slots",
            tool_args={"time_phrase": "next week", "doctor_id": "$context.doctor_id"},
        ),
        Turn(speaker="agent", text="Tuesday at 9am works — shall I book it?"),
        Turn(speaker="patient", text="Yes, go ahead."),
        Turn(
            speaker="agent",
            text="Booking now.",
            tool_name="book_appointment",
            tool_args={
                "doctor_id": "$context.doctor_id",
                "branch_id": "$context.branch_id",
                "is_follow_up": True,
            },
            bind_from_previous={
                "patient_id": "search_patient.data.patient.patient_id",
                "start_time": "find_slots.data.slots.0.start_time",
                "end_time": "find_slots.data.slots.0.end_time",
            },
        ),
        Turn(speaker="agent", text="You're confirmed for Tuesday at 9am. Anything else?"),
        Turn(speaker="patient", text="No, that's everything."),
    ],
)
