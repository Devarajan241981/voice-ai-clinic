import datetime as dt

import pytest
from django.utils import timezone

from apps.appointments.services.booking_service import book_appointment
from apps.appointments.services.slot_finder import find_available_slots
from apps.doctors.models import AvailabilityType, Weekday
from tests.factories import DoctorAvailabilityFactory, PatientFactory

pytestmark = pytest.mark.django_db


def _next_weekday(reference: dt.date, weekday: int) -> dt.date:
    days_ahead = (weekday - reference.weekday()) % 7
    return reference + dt.timedelta(days=days_ahead or 7)


def test_find_available_slots_respects_recurring_window(doctor, branch):
    monday = _next_weekday(timezone.localdate(), Weekday.MONDAY)
    DoctorAvailabilityFactory(
        doctor=doctor,
        branch=branch,
        availability_type=AvailabilityType.RECURRING,
        weekday=Weekday.MONDAY,
        start_time=dt.time(9, 0),
        end_time=dt.time(10, 0),
    )
    tzinfo = timezone.get_current_timezone()
    window_start = dt.datetime.combine(monday, dt.time(0, 0), tzinfo=tzinfo)
    window_end = dt.datetime.combine(monday, dt.time(23, 59), tzinfo=tzinfo)

    slots = find_available_slots(
        doctor=doctor, branch_id=branch.id, window_start=window_start, window_end=window_end
    )

    assert len(slots) == 4  # 60 minutes / 15-minute slots
    assert slots[0].start_time.time() == dt.time(9, 0)
    assert slots[-1].end_time.time() == dt.time(10, 0)


def test_find_available_slots_excludes_already_booked_time(doctor, branch):
    monday = _next_weekday(timezone.localdate(), Weekday.MONDAY)
    DoctorAvailabilityFactory(
        doctor=doctor,
        branch=branch,
        availability_type=AvailabilityType.RECURRING,
        weekday=Weekday.MONDAY,
        start_time=dt.time(9, 0),
        end_time=dt.time(10, 0),
    )
    tzinfo = timezone.get_current_timezone()
    booked_start = dt.datetime.combine(monday, dt.time(9, 0), tzinfo=tzinfo)
    book_appointment(
        patient=PatientFactory(),
        doctor=doctor,
        branch=branch,
        start_time=booked_start,
        end_time=booked_start + dt.timedelta(minutes=15),
    )

    window_start = dt.datetime.combine(monday, dt.time(0, 0), tzinfo=tzinfo)
    window_end = dt.datetime.combine(monday, dt.time(23, 59), tzinfo=tzinfo)
    slots = find_available_slots(
        doctor=doctor, branch_id=branch.id, window_start=window_start, window_end=window_end
    )

    assert all(slot.start_time.time() != dt.time(9, 0) for slot in slots)
    assert len(slots) == 3


def test_find_available_slots_respects_blocked_override(doctor, branch):
    monday = _next_weekday(timezone.localdate(), Weekday.MONDAY)
    DoctorAvailabilityFactory(
        doctor=doctor,
        branch=branch,
        availability_type=AvailabilityType.RECURRING,
        weekday=Weekday.MONDAY,
        start_time=dt.time(9, 0),
        end_time=dt.time(11, 0),
    )
    DoctorAvailabilityFactory(
        doctor=doctor,
        branch=branch,
        availability_type=AvailabilityType.BLOCKED,
        weekday=None,
        specific_date=monday,
        start_time=dt.time(9, 0),
        end_time=dt.time(10, 0),
    )
    tzinfo = timezone.get_current_timezone()
    window_start = dt.datetime.combine(monday, dt.time(0, 0), tzinfo=tzinfo)
    window_end = dt.datetime.combine(monday, dt.time(23, 59), tzinfo=tzinfo)

    slots = find_available_slots(
        doctor=doctor, branch_id=branch.id, window_start=window_start, window_end=window_end
    )

    assert all(slot.start_time.time() >= dt.time(10, 0) for slot in slots)
