"""
English: a call dropped mid-booking; the patient calls back within the
resume window and the agent picks up where they left off instead of
starting cold.
"""

from __future__ import annotations

import datetime as dt

from django.utils import timezone

from eval.harness.fixtures import make_clinic_context
from eval.harness.scenario import Scenario, Turn
from tests.factories import CallSessionFactory


def _setup(call_session):
    context = make_clinic_context(call_session)
    phone_number = "+919877777777"

    from apps.call_sessions.models import CallStatus
    from apps.call_sessions.state_store import checkpoint_to_db

    dropped_call = CallSessionFactory(
        from_number=phone_number,
        status=CallStatus.DROPPED,
        was_dropped=True,
        ended_at=timezone.now() - dt.timedelta(minutes=4),
    )
    checkpoint_to_db(
        str(dropped_call.id),
        {
            "intent": "book_appointment",
            "doctor_id": context["doctor_id"],
            "branch_id": context["branch_id"],
            "stage": "awaiting_time_preference",
        },
        last_tool_called="find_slots",
    )

    call_session.from_number = phone_number
    call_session.save(update_fields=["from_number"])
    context["phone_number"] = phone_number
    context["dropped_call_id"] = str(dropped_call.id)
    return context


SCENARIO = Scenario(
    id="cb_dropped_call_resume",
    name="Dropped call is resumed on callback",
    language="callback",
    description="A call dropped mid-booking 4 minutes ago; the same number calls back and resumes.",
    setup=_setup,
    tags=["dropped_call", "resume_call"],
    turns=[
        Turn(
            speaker="agent",
            text="Thank you for calling Apollo Hospitals. How can I help you today?",
        ),
        Turn(
            speaker="agent",
            text="Checking if we were speaking recently.",
            tool_name="resume_call",
            tool_args={"phone_number": "$context.phone_number"},
        ),
        Turn(
            speaker="agent",
            text="Welcome back — looks like we got cut off while booking. Shall we continue?",
        ),
        Turn(speaker="patient", text="Yes, let's continue please."),
    ],
)
