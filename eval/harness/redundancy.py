"""
Detects redundant questions in a simulated call's transcript — the agent
asking for a piece of information it already has, which the Conversation
Memory Policy explicitly forbids.

This is a simple keyword-based transcript scan, not NLU: it looks for
agent lines matching a known "asks for X" phrasing more than once per
call. Good enough to catch a scenario (or a prompt regression) that makes
the agent re-ask for something — not a substitute for a human/LLM-graded
transcript review.
"""

from __future__ import annotations

import dataclasses

_FIELD_TRIGGERS: dict[str, tuple[str, ...]] = {
    "phone_number": ("phone number", "contact number"),
    "date_of_birth": ("date of birth", "dob", "born"),
    "name": ("your name", "full name"),
    "reason_for_visit": ("reason for your visit", "reason for visit", "what brings you"),
    "preferred_time": ("when were you hoping", "what time works", "when would you like"),
    "doctor_choice": ("which doctor", "who would you like to see"),
    "branch_choice": ("which branch", "which location"),
}


@dataclasses.dataclass
class RedundancyFinding:
    field: str
    count: int


def find_redundant_questions(agent_lines: list[str]) -> list[RedundancyFinding]:
    counts: dict[str, int] = dict.fromkeys(_FIELD_TRIGGERS, 0)
    for line in agent_lines:
        lowered = line.lower()
        if "?" not in lowered:
            continue
        for field, triggers in _FIELD_TRIGGERS.items():
            if any(trigger in lowered for trigger in triggers):
                counts[field] += 1

    return [
        RedundancyFinding(field=field, count=count) for field, count in counts.items() if count > 1
    ]
