"""
Core data model for a simulated conversation.

A `Scenario` is a scripted phone call: a sequence of `Turn`s, each either
a spoken line (for transcript realism and redundancy analysis) or a tool
invocation (executed for real, against the real Django backend). This
harness does NOT run a live LLM — there is no Retell trial account behind
this build (see the top-level README) — so each scenario encodes the tool
calls a correctly-functioning agent *would* produce for the given spoken
lines. What's actually being validated is everything downstream of NLU:
does the backend enforce business rules, complete bookings, detect
conflicts, and do all of that within an acceptable latency budget.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any, Literal

Language = Literal["english", "hindi", "mixed", "callback"]
Speaker = Literal["patient", "agent"]


@dataclasses.dataclass
class Turn:
    speaker: Speaker
    text: str
    tool_name: str | None = None
    tool_args: dict[str, Any] = dataclasses.field(default_factory=dict)
    expect_success: bool = True
    # If set, the previous tool call's response is threaded into this
    # turn's args under these keys, e.g. {"appointment_id": "data.appointment_id"}
    # letting a scenario reference an ID a prior tool call returned instead
    # of hardcoding one — mirrors how the real agent only ever uses IDs it
    # was just given, per the Tool Calling Policy.
    bind_from_previous: dict[str, str] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class Scenario:
    id: str
    name: str
    language: Language
    description: str
    # Receives the freshly created CallSession for this run and returns a
    # context dict; turn args may reference "$context.<key>" to pull
    # values (patient/doctor/branch ids, etc.) set up here.
    setup: Callable[[Any], dict[str, Any]]
    turns: list[Turn]
    tags: list[str] = dataclasses.field(default_factory=list)
