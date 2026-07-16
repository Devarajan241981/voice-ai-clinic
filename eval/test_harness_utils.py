"""
Unit tests for the eval harness's own utilities. Every scenario in this
project's registry is a well-formed conversation, so the full-scenario
report always shows zero redundant questions — that's a property of the
scripts, not proof the detector works. These tests exercise the detector
directly against both a clean and a deliberately repetitive transcript.
"""

from __future__ import annotations

import random

import pytest

from eval.harness.latency import sample_turn_latency
from eval.harness.redundancy import find_redundant_questions


@pytest.mark.eval
def test_redundancy_detector_is_silent_on_a_clean_transcript():
    lines = [
        "Could I get your phone number?",
        "And your name, please?",
        "What brings you in today?",
    ]
    assert find_redundant_questions(lines) == []


@pytest.mark.eval
def test_redundancy_detector_flags_a_repeated_question():
    lines = [
        "Could I get your phone number?",
        "Thanks — and what's the reason for your visit?",
        "Sorry, could I get your phone number again?",
    ]
    findings = find_redundant_questions(lines)
    assert len(findings) == 1
    assert findings[0].field == "phone_number"
    assert findings[0].count == 2


@pytest.mark.eval
def test_redundancy_detector_flags_multiple_independent_fields():
    lines = [
        "Could I get your phone number?",
        "Could I get your phone number?",
        "What's your date of birth?",
        "What's your date of birth?",
    ]
    findings = {f.field: f.count for f in find_redundant_questions(lines)}
    assert findings == {"phone_number": 2, "date_of_birth": 2}


@pytest.mark.eval
def test_latency_sampler_is_reproducible_for_a_fixed_seed():
    first = sample_turn_latency(tool_execution_ms=10, rng=random.Random(7))
    second = sample_turn_latency(tool_execution_ms=10, rng=random.Random(7))
    assert first == second


@pytest.mark.eval
def test_latency_sampler_reports_real_tool_execution_time_unchanged():
    result = sample_turn_latency(tool_execution_ms=123, rng=random.Random(1))
    assert result.tool_execution_ms == 123
    assert result.total_ms >= 123
