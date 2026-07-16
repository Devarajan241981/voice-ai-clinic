"""English: no suitable slot exists, so the agent logs a callback instead of
leaving the patient stuck."""

from __future__ import annotations

from eval.harness.fixtures import make_clinic_context
from eval.harness.scenario import Scenario, Turn


def _setup(call_session):
    context = make_clinic_context(call_session)
    call_session.from_number = "+919866666666"
    call_session.save(update_fields=["from_number"])
    context["phone_number"] = call_session.from_number
    return context


SCENARIO = Scenario(
    id="cb_no_slots_callback",
    name="No suitable slot — callback logged",
    language="callback",
    description="Patient wants a very specific, unavailable time; agent offers a callback instead.",
    setup=_setup,
    tags=["callback"],
    turns=[
        Turn(
            speaker="patient",
            text="I need to see the doctor today at exactly 6pm, nothing else works for me.",
        ),
        Turn(
            speaker="agent",
            text="Let me check that specific time.",
            tool_name="find_slots",
            tool_args={"time_phrase": "today around 6pm", "doctor_id": "$context.doctor_id"},
        ),
        Turn(
            speaker="agent",
            text="Nothing at exactly that time — would you like a callback if a slot opens up?",
        ),
        Turn(speaker="patient", text="Yes, please call me back if a slot opens."),
        Turn(
            speaker="agent",
            text="I've logged that for you.",
            tool_name="log_callback",
            tool_args={
                "reason": "no_slots_available",
                "phone_number": "$context.phone_number",
                "notes": "Patient wants 6pm today specifically; nothing else works for them.",
            },
        ),
        Turn(speaker="agent", text="You'll hear from us as soon as a matching slot opens up."),
    ],
)
