"""
Natural-language time expression parser.

Converts what a patient actually says — "tomorrow", "Thursday morning",
"around lunch", "after work", "around 4", "early evening", "next week",
"any weekday", "the weekend" — into a concrete, timezone-aware datetime
window in `Asia/Kolkata`. This is a deliberately rule-based parser, not a
translation dictionary: it reasons about calendar dates and day-parts, it
does not map phrases between languages (that's the LLM's job per the
Language Policy — see voice/prompt/language_policy.md).

Output is a `ParsedTimeExpression`: a `[window_start, window_end)` range,
optionally narrowed by `included_weekdays`/`excluded_weekdays` for phrases
like "any weekday" or "the weekend" that describe a whole class of days
rather than one, plus an optional `preferred_time` anchor (for "around 4")
so slot ranking can prefer candidates closest to what was actually asked
for instead of just the first ones in the window.

`find_slots` (apps.voice.tools.find_slots) is the only caller — this module
never touches the database.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import re
from zoneinfo import ZoneInfo

from django.conf import settings

_WEEKDAY_NAMES = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}

# (start_hour, end_hour) in 24h clock — deliberately generous windows;
# actual bookable slots are still bounded by each doctor's real
# `DoctorAvailability`, this just narrows what part of the day to search.
_DAYPART_WINDOWS: dict[str, tuple[float, float]] = {
    "early morning": (7.0, 9.0),
    "morning": (8.0, 12.0),
    "late morning": (10.0, 12.0),
    "noon": (12.0, 13.0),
    "lunch": (12.0, 14.0),
    "around lunch": (12.0, 14.0),
    "afternoon": (14.0, 17.0),
    "late afternoon": (15.5, 17.5),
    "after work": (17.5, 20.0),
    "evening": (17.0, 20.0),
    "early evening": (17.0, 18.5),
    "late evening": (18.5, 20.0),
    "night": (19.0, 21.0),
}

_AROUND_HOUR_RE = re.compile(r"\baround\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b")
_AT_HOUR_RE = re.compile(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b")


@dataclasses.dataclass
class ParsedTimeExpression:
    window_start: dt.datetime
    window_end: dt.datetime
    included_weekdays: set[int] | None = None
    excluded_weekdays: set[int] | None = None
    preferred_time: dt.datetime | None = None
    matched_phrase: str = ""

    def allows_date(self, candidate: dt.date) -> bool:
        weekday = candidate.weekday()
        if self.included_weekdays is not None and weekday not in self.included_weekdays:
            return False
        if self.excluded_weekdays is not None and weekday in self.excluded_weekdays:
            return False
        return True


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.CLINIC_DEFAULT_TIMEZONE)


def _start_of_day(d: dt.date, tzinfo: ZoneInfo) -> dt.datetime:
    return dt.datetime.combine(d, dt.time(0, 0), tzinfo=tzinfo)


def _end_of_day(d: dt.date, tzinfo: ZoneInfo) -> dt.datetime:
    return dt.datetime.combine(d, dt.time(23, 59, 59), tzinfo=tzinfo)


def _hour_float_to_time(hour_float: float) -> dt.time:
    hour = int(hour_float)
    minute = int(round((hour_float - hour) * 60))
    return dt.time(hour % 24, minute % 60)


def _resolve_next_weekday(
    reference_date: dt.date, target_weekday: int, *, force_next_week: bool
) -> dt.date:
    days_ahead = (target_weekday - reference_date.weekday()) % 7
    if days_ahead == 0 and force_next_week:
        days_ahead = 7
    elif days_ahead == 0:
        days_ahead = 0  # today is that weekday — treat "Monday" said on Monday as today
    candidate = reference_date + dt.timedelta(days=days_ahead)
    if force_next_week and candidate <= reference_date:
        candidate += dt.timedelta(days=7)
    return candidate


def _extract_daypart_window(phrase: str) -> tuple[float, float] | None:
    # Longest keys first so "early evening" matches before the bare "evening".
    for key in sorted(_DAYPART_WINDOWS, key=len, reverse=True):
        if key in phrase:
            return _DAYPART_WINDOWS[key]
    return None


def _extract_explicit_hour(phrase: str) -> float | None:
    match = _AROUND_HOUR_RE.search(phrase) or _AT_HOUR_RE.search(phrase)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    meridiem = match.group(3)
    if meridiem == "pm" and hour != 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    elif meridiem is None and 1 <= hour <= 7:
        # Bare "around 4" with no am/pm in a clinic context almost always
        # means the afternoon, not 4 a.m.
        hour += 12
    return hour + minute / 60


def parse_time_expression(
    phrase: str,
    *,
    reference_now: dt.datetime | None = None,
) -> ParsedTimeExpression:
    tzinfo = _tz()
    now = (reference_now or dt.datetime.now(tz=tzinfo)).astimezone(tzinfo)
    normalized = phrase.strip().lower()

    lookahead_days = settings.CLINIC_BOOKING_LOOKAHEAD_DAYS

    # ---- whole-class-of-days phrases -----------------------------------
    if "any weekday" in normalized or "weekday" in normalized:
        return ParsedTimeExpression(
            window_start=now,
            window_end=_end_of_day(now.date() + dt.timedelta(days=lookahead_days), tzinfo),
            included_weekdays={0, 1, 2, 3, 4},
            matched_phrase=phrase,
        )
    if "weekend" in normalized:
        return ParsedTimeExpression(
            window_start=now,
            window_end=_end_of_day(now.date() + dt.timedelta(days=lookahead_days), tzinfo),
            included_weekdays={5, 6},
            matched_phrase=phrase,
        )
    if "next week" in normalized:
        days_until_next_monday = (7 - now.weekday()) % 7 or 7
        next_monday = now.date() + dt.timedelta(days=days_until_next_monday)
        next_sunday = next_monday + dt.timedelta(days=6)
        return ParsedTimeExpression(
            window_start=_start_of_day(next_monday, tzinfo),
            window_end=_end_of_day(next_sunday, tzinfo),
            matched_phrase=phrase,
        )

    # ---- specific date resolution ---------------------------------------
    target_date = None
    if "day after tomorrow" in normalized:
        target_date = now.date() + dt.timedelta(days=2)
    elif "tomorrow" in normalized:
        target_date = now.date() + dt.timedelta(days=1)
    elif "today" in normalized or "this afternoon" in normalized or "this evening" in normalized:
        target_date = now.date()
    else:
        force_next_week = "next" in normalized
        for name, weekday in _WEEKDAY_NAMES.items():
            if re.search(rf"\b{name}\b", normalized):
                target_date = _resolve_next_weekday(
                    now.date(), weekday, force_next_week=force_next_week
                )
                break

    daypart = _extract_daypart_window(normalized)
    explicit_hour = _extract_explicit_hour(normalized)

    if target_date is None:
        # No date phrase at all — e.g. a bare "around 4" — assume the
        # soonest occurrence: today if that day-part/hour hasn't passed
        # yet, otherwise tomorrow.
        target_date = now.date()
        if daypart is not None and now.hour >= daypart[1]:
            target_date += dt.timedelta(days=1)
        elif explicit_hour is not None and now.hour >= explicit_hour:
            target_date += dt.timedelta(days=1)

    preferred_time = None
    if explicit_hour is not None:
        anchor_time = _hour_float_to_time(explicit_hour)
        preferred_time = dt.datetime.combine(target_date, anchor_time, tzinfo=tzinfo)
        window_start = preferred_time - dt.timedelta(minutes=30)
        window_end = preferred_time + dt.timedelta(hours=2)
    elif daypart is not None:
        start_time = _hour_float_to_time(daypart[0])
        end_time = _hour_float_to_time(daypart[1])
        window_start = dt.datetime.combine(target_date, start_time, tzinfo=tzinfo)
        window_end = dt.datetime.combine(target_date, end_time, tzinfo=tzinfo)
    else:
        window_start = _start_of_day(target_date, tzinfo)
        window_end = _end_of_day(target_date, tzinfo)

    if window_start < now:
        window_start = now

    return ParsedTimeExpression(
        window_start=window_start,
        window_end=window_end,
        preferred_time=preferred_time,
        matched_phrase=phrase,
    )
