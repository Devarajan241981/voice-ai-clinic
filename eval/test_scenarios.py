"""
Pytest automation for the conversation scenarios — makes `pytest eval/`
a CI-runnable regression check, separate from `run_eval.py` which
produces the full CSV/markdown/chart report artifacts.
"""

from __future__ import annotations

import pytest

from eval.harness.simulator import run_scenario
from eval.scenarios import ALL_SCENARIOS

pytestmark = pytest.mark.django_db


@pytest.mark.eval
@pytest.mark.parametrize("scenario", ALL_SCENARIOS, ids=[s.id for s in ALL_SCENARIOS])
def test_scenario_completes_as_expected(scenario):
    result = run_scenario(scenario, seed=42)

    failures = [
        (t.tool_name, t.tool_response)
        for t in result.turn_results
        if t.tool_name and not t.succeeded
    ]
    assert result.success, f"Scenario '{scenario.id}' had an unexpected tool failure: {failures}"
    assert result.turns_to_completion == len(scenario.turns)


@pytest.mark.eval
def test_double_booking_scenario_actually_rejected_the_conflict():
    from eval.english.scenario_double_booking_conflict import SCENARIO

    result = run_scenario(SCENARIO, seed=1)
    conflicting_turn = next(t for t in result.turn_results if t.tool_name == "book_appointment")
    assert conflicting_turn.tool_response["success"] is False
    assert conflicting_turn.tool_response["error"]["code"] == "SLOT_UNAVAILABLE"


@pytest.mark.eval
def test_dropped_call_scenario_actually_resumed():
    from eval.callbacks.scenario_dropped_call_resume import SCENARIO

    result = run_scenario(SCENARIO, seed=2)
    resume_turn = next(t for t in result.turn_results if t.tool_name == "resume_call")
    assert resume_turn.tool_response["data"]["resumed"] is True


@pytest.mark.eval
def test_cross_branch_scenario_actually_booked_at_other_branch():
    from eval.english.scenario_cross_branch import SCENARIO

    result = run_scenario(SCENARIO, seed=3)
    assert result.booked

    find_slots_calls = [t for t in result.turn_results if t.tool_name == "find_slots"]
    assert len(find_slots_calls) == 2, "expected a home-branch lookup followed by a fallback lookup"
    assert find_slots_calls[0].tool_response["data"]["slots"] == []
    assert len(find_slots_calls[1].tool_response["data"]["slots"]) > 0

    booking_turn = next(t for t in result.turn_results if t.tool_name == "book_appointment")
    booked_branch_id = booking_turn.tool_response["data"]["branch_id"]
    assert booked_branch_id == find_slots_calls[1].tool_response["data"]["slots"][0]["branch_id"]
