"""
Hindi: new patient books an appointment. The transcript lines are in
Hindi/Hinglish for reporting realism — the underlying tool calls are
identical to the English booking flow, because the backend's business
logic is language-invariant by design (see the Language Policy: language
handling is entirely the LLM's responsibility, not the backend's).
"""

from __future__ import annotations

from eval.harness.fixtures import make_clinic_context
from eval.harness.scenario import Scenario, Turn


def _setup(call_session):
    context = make_clinic_context(call_session, department_languages=["en", "hi"])
    call_session.from_number = "+919822222222"
    call_session.save(update_fields=["from_number"])
    context["phone_number"] = call_session.from_number
    return context


SCENARIO = Scenario(
    id="hi_new_patient_booking",
    name="Naya patient appointment book karta hai (Hindi)",
    language="hindi",
    description="Ek naya caller register hokar agle hafte ke liye appointment book karta hai.",
    setup=_setup,
    tags=["booking", "new_patient"],
    turns=[
        Turn(
            speaker="agent",
            text="Apollo Hospitals mein aapka swagat hai. Main aapki kya madad kar sakti hoon?",
        ),
        Turn(speaker="patient", text="Namaste, mujhe ek appointment book karni hai."),
        Turn(
            speaker="agent",
            text="Zaroor, kya main aapka phone number le sakti hoon?",
            tool_name="search_patient",
            tool_args={"phone_number": "$context.phone_number"},
        ),
        Turn(
            speaker="agent", text="Aap hamare system mein nahi hain — aapka naam bata sakte hain?"
        ),
        Turn(
            speaker="agent",
            text="Dhanyavaad, main aapko register kar rahi hoon.",
            tool_name="create_patient",
            tool_args={
                "phone_number": "$context.phone_number",
                "first_name": "Anjali",
                "last_name": "Verma",
            },
        ),
        Turn(speaker="patient", text="Mujhe agle hafte doctor se milna hai."),
        Turn(
            speaker="agent",
            text="Main availability check kar rahi hoon.",
            tool_name="find_slots",
            tool_args={"time_phrase": "next week", "doctor_id": "$context.doctor_id"},
        ),
        Turn(speaker="agent", text="Somvaar subah 9 baje slot hai — kya main book kar doon?"),
        Turn(speaker="patient", text="Haan ji, book kar dijiye."),
        Turn(
            speaker="agent",
            text="Theek hai, book kar rahi hoon.",
            tool_name="book_appointment",
            tool_args={"doctor_id": "$context.doctor_id", "branch_id": "$context.branch_id"},
            bind_from_previous={
                "patient_id": "create_patient.data.patient.patient_id",
                "start_time": "find_slots.data.slots.0.start_time",
                "end_time": "find_slots.data.slots.0.end_time",
            },
        ),
        Turn(speaker="agent", text="Aapki appointment Somvaar subah 9 baje confirm ho gayi hai."),
    ],
)
