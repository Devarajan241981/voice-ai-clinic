"""
Evaluation-layer checks for natural-language time parsing and earliest-slot
ordering — broader, more scenario-flavored than the unit tests in
`backend/apps/voice/tests/test_time_parser.py`, and reported on alongside
the conversation scenarios.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from apps.appointments.services.slot_finder import find_available_slots
from apps.doctors.models import AvailabilityType, Weekday
from apps.voice.services.time_parser import parse_time_expression
from tests.factories import DoctorAvailabilityFactory

pytestmark = pytest.mark.django_db

# A broad sample of real phrasing patients actually use, per the project's
# TIME UNDERSTANDING requirements.
NATURAL_LANGUAGE_TIME_PHRASES = [
    "tomorrow",
    "day after tomorrow",
    "Monday",
    "Thursday morning",
    "around lunch",
    "after work",
    "around 4",
    "early evening",
    "next week",
    "any weekday",
    "the weekend",
    "today",
    "next Tuesday afternoon",
]


@pytest.mark.eval
@pytest.mark.parametrize("phrase", NATURAL_LANGUAGE_TIME_PHRASES)
def test_phrase_resolves_to_a_future_timezone_aware_window(phrase):
    parsed = parse_time_expression(phrase, reference_now=timezone.now())
    assert parsed.window_start.tzinfo is not None
    assert parsed.window_end.tzinfo is not None
    assert parsed.window_start <= parsed.window_end
    assert parsed.window_start >= timezone.now() - dt.timedelta(seconds=1)


@pytest.mark.eval
def test_earliest_slot_policy_returns_chronologically_sorted_results(doctor, branch):
    for weekday in (Weekday.MONDAY, Weekday.TUESDAY, Weekday.WEDNESDAY):
        DoctorAvailabilityFactory(
            doctor=doctor,
            branch=branch,
            availability_type=AvailabilityType.RECURRING,
            weekday=weekday,
            start_time=dt.time(9, 0),
            end_time=dt.time(12, 0),
        )

    parsed = parse_time_expression("next week", reference_now=timezone.now())
    slots = find_available_slots(
        doctor=doctor,
        branch_id=branch.id,
        window_start=parsed.window_start,
        window_end=parsed.window_end,
    )

    assert len(slots) > 1
    start_times = [s.start_time for s in slots]
    assert start_times == sorted(start_times), "find_slots must return results earliest-first"
