"""
Mixed: a code-switched booking conversation — patient mixes Hindi and
English mid-sentence, which the Code-Switching Policy treats as entirely
normal. Same tool-call sequence as the English/Hindi booking scenarios;
only the transcript differs.
"""

from __future__ import annotations

from eval.harness.fixtures import make_clinic_context
from eval.harness.scenario import Scenario, Turn


def _setup(call_session):
    context = make_clinic_context(call_session, department_languages=["en", "hi"])
    call_session.from_number = "+919844444444"
    call_session.save(update_fields=["from_number"])
    context["phone_number"] = call_session.from_number
    return context


SCENARIO = Scenario(
    id="mixed_new_patient_booking",
    name="Code-switched booking conversation (Mixed)",
    language="mixed",
    description="Patient mixes Hindi/English throughout; backend handles it identically.",
    setup=_setup,
    tags=["booking", "new_patient", "code_switching"],
    turns=[
        Turn(
            speaker="agent",
            text="Thank you for calling Apollo Hospitals. How can I help you today?",
        ),
        Turn(
            speaker="patient",
            text="Hi, mujhe ek appointment book karni hai, cardiologist ke saath.",
        ),
        Turn(
            speaker="agent",
            text="Sure — aapka phone number confirm kar sakti hoon?",
            tool_name="search_patient",
            tool_args={"phone_number": "$context.phone_number"},
        ),
        Turn(speaker="agent", text="Aap naye patient lagte hain — your name please?"),
        Turn(
            speaker="agent",
            text="Thanks, registering you now.",
            tool_name="create_patient",
            tool_args={
                "phone_number": "$context.phone_number",
                "first_name": "Rohit",
                "last_name": "Nair",
            },
        ),
        Turn(speaker="patient", text="Next week koi bhi weekday chalega, morning mein."),
        Turn(
            speaker="agent",
            text="Checking availability for you.",
            tool_name="find_slots",
            tool_args={"time_phrase": "next week morning", "doctor_id": "$context.doctor_id"},
        ),
        Turn(speaker="agent", text="Monday 9 baje available hai — book kar doon?"),
        Turn(speaker="patient", text="Yes, please book it."),
        Turn(
            speaker="agent",
            text="Booking confirm kar rahi hoon.",
            tool_name="book_appointment",
            tool_args={"doctor_id": "$context.doctor_id", "branch_id": "$context.branch_id"},
            bind_from_previous={
                "patient_id": "create_patient.data.patient.patient_id",
                "start_time": "find_slots.data.slots.0.start_time",
                "end_time": "find_slots.data.slots.0.end_time",
            },
        ),
        Turn(
            speaker="agent", text="Aapki appointment Monday 9am confirm ho gayi hai. Anything else?"
        ),
        Turn(speaker="patient", text="Nahi, that's all. Thanks!"),
    ],
)
