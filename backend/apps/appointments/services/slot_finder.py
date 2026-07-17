"""
Computes concrete, bookable time slots for a doctor by combining:

  1. Recurring weekly `DoctorAvailability` templates for the weekday.
  2. Plus any `ONE_OFF` additions for that specific calendar date.
  3. Minus any `BLOCKED` overrides for that specific calendar date (leave,
     holiday).
  4. Minus whatever is already booked (`Appointment` rows in an active
     status) for that doctor.
  5. Minus anything closer than `CLINIC_MIN_BOOKING_NOTICE_MINUTES` from now.

This module only ever *reads*. It never locks or writes anything — the
`select_for_update()` row lock happens at actual booking time in
`booking_service.book_appointment`, which re-validates the chosen slot is
still free right before committing. That two-step (find candidates
optimistically, re-validate under lock at commit time) is what lets
`find_slots` stay fast and side-effect-free while still making booking
race-safe.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Q
from django.utils import timezone as dj_timezone

from apps.appointments.repositories import active_appointments_for_doctor_between
from apps.doctors.models import AvailabilityType, Doctor, DoctorAvailability


@dataclasses.dataclass(frozen=True)
class Slot:
    start_time: dt.datetime
    end_time: dt.datetime

    def as_dict(self) -> dict:
        return {"start_time": self.start_time.isoformat(), "end_time": self.end_time.isoformat()}


def _time_range_overlaps(
    a_start: dt.time, a_end: dt.time, b_start: dt.time, b_end: dt.time
) -> bool:
    return a_start < b_end and b_start < a_end


def _subtract_time_range(
    windows: list[tuple[dt.time, dt.time]], block_start: dt.time, block_end: dt.time
) -> list[tuple[dt.time, dt.time]]:
    result: list[tuple[dt.time, dt.time]] = []
    for start, end in windows:
        if not _time_range_overlaps(start, end, block_start, block_end):
            result.append((start, end))
            continue
        if start < block_start:
            result.append((start, block_start))
        if block_end < end:
            result.append((block_end, end))
    return result


def _working_windows_for_date(
    doctor: Doctor, branch_id, target_date: dt.date
) -> list[tuple[dt.time, dt.time]]:
    weekday = target_date.weekday()  # Monday=0..Sunday=6, matches Weekday choices

    recurring = (
        DoctorAvailability.objects.filter(
            doctor=doctor,
            branch_id=branch_id,
            availability_type=AvailabilityType.RECURRING,
            weekday=weekday,
            is_active=True,
        )
        .filter(Q(effective_from__isnull=True) | Q(effective_from__lte=target_date))
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=target_date))
    )
    windows = [(row.start_time, row.end_time) for row in recurring]

    one_off = DoctorAvailability.objects.filter(
        doctor=doctor,
        branch_id=branch_id,
        availability_type=AvailabilityType.ONE_OFF,
        specific_date=target_date,
        is_active=True,
    )
    windows.extend((row.start_time, row.end_time) for row in one_off)

    blocked = DoctorAvailability.objects.filter(
        doctor=doctor,
        branch_id=branch_id,
        availability_type=AvailabilityType.BLOCKED,
        specific_date=target_date,
        is_active=True,
    )
    for block in blocked:
        windows = _subtract_time_range(windows, block.start_time, block.end_time)

    return sorted(windows)


def find_available_slots(
    *,
    doctor: Doctor,
    branch_id,
    window_start: dt.datetime,
    window_end: dt.datetime,
    slot_duration_minutes: int | None = None,
    max_results: int = 20,
) -> list[Slot]:
    """
    Returns up to `max_results` bookable slots for `doctor` at `branch_id`
    within [window_start, window_end), both timezone-aware. Typically
    called with a window derived from a parsed natural-language time
    phrase (see apps.voice.services.time_parser).
    """
    tzinfo = ZoneInfo(settings.CLINIC_DEFAULT_TIMEZONE)
    window_start = window_start.astimezone(tzinfo)
    window_end = window_end.astimezone(tzinfo)
    duration = dt.timedelta(minutes=slot_duration_minutes or doctor.consultation_duration_minutes)
    buffer = dt.timedelta(minutes=doctor.buffer_minutes)

    now = dj_timezone.now().astimezone(tzinfo)
    earliest_bookable = now + dt.timedelta(minutes=settings.CLINIC_MIN_BOOKING_NOTICE_MINUTES)

    # Widen the fetch by `buffer` so an appointment just outside the search
    # window, but close enough to violate the required gap, is still caught.
    booked = list(
        active_appointments_for_doctor_between(
            doctor.id, window_start - buffer, window_end + buffer
        ).values_list("start_time", "end_time")
    )

    slots: list[Slot] = []
    current_date = window_start.date()
    while current_date <= window_end.date() and len(slots) < max_results:
        for win_start_t, win_end_t in _working_windows_for_date(doctor, branch_id, current_date):
            cursor = dt.datetime.combine(current_date, win_start_t, tzinfo=tzinfo)
            window_close = dt.datetime.combine(current_date, win_end_t, tzinfo=tzinfo)
            while cursor + duration <= window_close and len(slots) < max_results:
                candidate_end = cursor + duration
                if cursor < window_start or candidate_end > window_end:
                    cursor += duration
                    continue
                if cursor < earliest_bookable:
                    cursor += duration
                    continue
                overlaps_existing = any(
                    cursor < booked_end + buffer and booked_start - buffer < candidate_end
                    for booked_start, booked_end in booked
                )
                if not overlaps_existing:
                    slots.append(Slot(start_time=cursor, end_time=candidate_end))
                cursor += duration
        current_date += dt.timedelta(days=1)

    return slots
