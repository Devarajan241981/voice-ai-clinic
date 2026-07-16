import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from apps.voice.services.time_parser import parse_time_expression

TZ = ZoneInfo("Asia/Kolkata")
# A fixed Friday reference so "next Monday", "tomorrow", etc. are deterministic.
REFERENCE_NOW = dt.datetime(2026, 7, 17, 10, 0, tzinfo=TZ)  # a Friday


def test_tomorrow_resolves_to_next_calendar_day():
    parsed = parse_time_expression("tomorrow", reference_now=REFERENCE_NOW)
    assert parsed.window_start.date() == dt.date(2026, 7, 18)
    assert parsed.window_end.date() == dt.date(2026, 7, 18)


def test_day_after_tomorrow():
    parsed = parse_time_expression("day after tomorrow", reference_now=REFERENCE_NOW)
    assert parsed.window_start.date() == dt.date(2026, 7, 19)


def test_specific_weekday_resolves_to_next_occurrence():
    # Reference is Friday 2026-07-17; "Monday" should resolve to 2026-07-20.
    parsed = parse_time_expression("monday", reference_now=REFERENCE_NOW)
    assert parsed.window_start.date() == dt.date(2026, 7, 20)


def test_thursday_morning_combines_weekday_and_daypart():
    parsed = parse_time_expression("thursday morning", reference_now=REFERENCE_NOW)
    assert parsed.window_start.date() == dt.date(2026, 7, 23)
    assert parsed.window_start.time() == dt.time(8, 0)
    assert parsed.window_end.time() == dt.time(12, 0)


def test_around_lunch_maps_to_midday_window():
    parsed = parse_time_expression("around lunch", reference_now=REFERENCE_NOW)
    assert parsed.window_start.time() == dt.time(12, 0)
    assert parsed.window_end.time() == dt.time(14, 0)


def test_after_work_maps_to_evening_window():
    parsed = parse_time_expression("after work", reference_now=REFERENCE_NOW)
    assert parsed.window_start.time() >= dt.time(17, 0)


def test_around_specific_hour_sets_preferred_time_anchor():
    parsed = parse_time_expression("around 4", reference_now=REFERENCE_NOW)
    assert parsed.preferred_time is not None
    assert parsed.preferred_time.time() == dt.time(16, 0)


def test_early_evening_is_narrower_than_evening():
    early = parse_time_expression("early evening", reference_now=REFERENCE_NOW)
    evening = parse_time_expression("evening", reference_now=REFERENCE_NOW)
    early_span = (early.window_end - early.window_start).total_seconds()
    evening_span = (evening.window_end - evening.window_start).total_seconds()
    assert early_span < evening_span


def test_next_week_spans_a_full_week_starting_monday():
    parsed = parse_time_expression("next week", reference_now=REFERENCE_NOW)
    assert parsed.window_start.weekday() == 0  # Monday
    assert (parsed.window_end.date() - parsed.window_start.date()).days == 6


def test_any_weekday_excludes_weekends():
    parsed = parse_time_expression("any weekday", reference_now=REFERENCE_NOW)
    assert parsed.included_weekdays == {0, 1, 2, 3, 4}
    assert parsed.allows_date(dt.date(2026, 7, 20)) is True  # Monday
    assert parsed.allows_date(dt.date(2026, 7, 25)) is False  # Saturday


def test_weekend_only_includes_saturday_sunday():
    parsed = parse_time_expression("the weekend", reference_now=REFERENCE_NOW)
    assert parsed.included_weekdays == {5, 6}
    assert parsed.allows_date(dt.date(2026, 7, 25)) is True  # Saturday
    assert parsed.allows_date(dt.date(2026, 7, 20)) is False  # Monday


@pytest.mark.parametrize("phrase", ["today", "this afternoon"])
def test_today_variants_resolve_to_current_date(phrase):
    parsed = parse_time_expression(phrase, reference_now=REFERENCE_NOW)
    assert parsed.window_start.date() == REFERENCE_NOW.date()


def test_window_never_starts_before_now():
    reference = dt.datetime(2026, 7, 17, 21, 0, tzinfo=TZ)  # late evening
    parsed = parse_time_expression("today", reference_now=reference)
    assert parsed.window_start >= reference
