import datetime as dt

import pytest
from django.utils import timezone

from apps.appointments.models import AppointmentStatus
from apps.appointments.services.booking_service import book_appointment
from apps.common.exceptions import SlotUnavailableError, ValidationFailed
from tests.factories import BranchFactory, DoctorFactory, PatientFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def booking_context():
    return {"doctor": DoctorFactory(), "branch": BranchFactory(), "patient": PatientFactory()}


def _future_window(days=2, hours=2, minutes=15):
    start = timezone.now() + dt.timedelta(days=days, hours=hours)
    return start, start + dt.timedelta(minutes=minutes)


def test_book_appointment_succeeds(booking_context):
    start, end = _future_window()
    appointment = book_appointment(
        patient=booking_context["patient"],
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
        reason_for_visit="Annual checkup",
    )
    assert appointment.status == AppointmentStatus.CONFIRMED
    assert appointment.history.filter(action="created").exists()


def test_book_appointment_rejects_overlapping_slot_for_same_doctor(booking_context):
    start, end = _future_window()
    book_appointment(
        patient=booking_context["patient"],
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
    )

    other_patient = PatientFactory()
    overlapping_start = start + dt.timedelta(minutes=5)
    overlapping_end = overlapping_start + dt.timedelta(minutes=15)

    with pytest.raises(SlotUnavailableError):
        book_appointment(
            patient=other_patient,
            doctor=booking_context["doctor"],
            branch=booking_context["branch"],
            start_time=overlapping_start,
            end_time=overlapping_end,
        )


def test_book_appointment_allows_back_to_back_non_overlapping_slots(booking_context):
    start, end = _future_window()
    book_appointment(
        patient=booking_context["patient"],
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
    )
    other_patient = PatientFactory()
    second = book_appointment(
        patient=other_patient,
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=end,
        end_time=end + dt.timedelta(minutes=15),
    )
    assert second.status == AppointmentStatus.CONFIRMED


def test_book_appointment_rejects_past_start_time(booking_context):
    start = timezone.now() - dt.timedelta(hours=1)
    with pytest.raises(ValidationFailed):
        book_appointment(
            patient=booking_context["patient"],
            doctor=booking_context["doctor"],
            branch=booking_context["branch"],
            start_time=start,
            end_time=start + dt.timedelta(minutes=15),
        )


def test_book_appointment_is_idempotent(booking_context):
    start, end = _future_window()
    first = book_appointment(
        patient=booking_context["patient"],
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
        idempotency_key="idem-key-123",
    )
    replay = book_appointment(
        patient=booking_context["patient"],
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
        idempotency_key="idem-key-123",
    )
    assert first.id == replay.id


def test_book_appointment_rejects_slot_within_doctor_buffer(booking_context):
    booking_context["doctor"].buffer_minutes = 10
    booking_context["doctor"].save(update_fields=["buffer_minutes"])
    start, end = _future_window()
    book_appointment(
        patient=booking_context["patient"],
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
    )

    # Starts right when the first appointment ends — no overlap, but inside
    # the doctor's required 10-minute buffer.
    with pytest.raises(SlotUnavailableError):
        book_appointment(
            patient=PatientFactory(),
            doctor=booking_context["doctor"],
            branch=booking_context["branch"],
            start_time=end,
            end_time=end + dt.timedelta(minutes=15),
        )


def test_book_appointment_allows_slot_outside_doctor_buffer(booking_context):
    booking_context["doctor"].buffer_minutes = 10
    booking_context["doctor"].save(update_fields=["buffer_minutes"])
    start, end = _future_window()
    book_appointment(
        patient=booking_context["patient"],
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
    )

    later_start = end + dt.timedelta(minutes=10)
    second = book_appointment(
        patient=PatientFactory(),
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=later_start,
        end_time=later_start + dt.timedelta(minutes=15),
    )
    assert second.status == AppointmentStatus.CONFIRMED


def test_book_appointment_different_doctors_can_share_same_time(booking_context):
    start, end = _future_window()
    book_appointment(
        patient=booking_context["patient"],
        doctor=booking_context["doctor"],
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
    )
    other_doctor = DoctorFactory()
    other_patient = PatientFactory()
    second = book_appointment(
        patient=other_patient,
        doctor=other_doctor,
        branch=booking_context["branch"],
        start_time=start,
        end_time=end,
    )
    assert second.status == AppointmentStatus.CONFIRMED
