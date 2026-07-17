import datetime as dt

import pytest
from django.conf import settings
from django.utils import timezone

from apps.appointments.models import AppointmentStatus
from apps.appointments.services.booking_service import book_appointment
from apps.appointments.services.cancellation_service import cancel_appointment
from apps.appointments.services.reschedule_service import reschedule_appointment
from apps.common.exceptions import CancellationNotAllowedError, ValidationFailed
from tests.factories import BranchFactory, DoctorFactory, PatientFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def existing_appointment():
    start = timezone.now() + dt.timedelta(days=2)
    return book_appointment(
        patient=PatientFactory(),
        doctor=DoctorFactory(),
        branch=BranchFactory(),
        start_time=start,
        end_time=start + dt.timedelta(minutes=15),
    )


def test_reschedule_creates_new_row_and_marks_original_superseded(existing_appointment):
    new_start = existing_appointment.start_time + dt.timedelta(days=1)
    new_end = new_start + dt.timedelta(minutes=15)

    new_appointment = reschedule_appointment(
        appointment=existing_appointment, new_start_time=new_start, new_end_time=new_end
    )

    existing_appointment.refresh_from_db()
    assert existing_appointment.status == AppointmentStatus.RESCHEDULED
    assert new_appointment.status == AppointmentStatus.CONFIRMED
    assert new_appointment.rescheduled_from_id == existing_appointment.id
    assert new_appointment.patient_id == existing_appointment.patient_id
    assert new_appointment.doctor_id == existing_appointment.doctor_id


def test_reschedule_rejects_already_cancelled_appointment(existing_appointment):
    cancel_appointment(appointment=existing_appointment, reason="patient request")
    with pytest.raises(ValidationFailed):
        reschedule_appointment(
            appointment=existing_appointment,
            new_start_time=existing_appointment.start_time + dt.timedelta(days=1),
            new_end_time=existing_appointment.end_time + dt.timedelta(days=1),
        )


def test_cancel_appointment_succeeds(existing_appointment):
    cancelled = cancel_appointment(appointment=existing_appointment, reason="no longer needed")
    assert cancelled.status == AppointmentStatus.CANCELLED
    assert cancelled.cancelled_at is not None
    assert cancelled.history.filter(action="cancelled").exists()


def test_cancel_appointment_rejects_double_cancel(existing_appointment):
    cancel_appointment(appointment=existing_appointment, reason="first cancellation")
    with pytest.raises(CancellationNotAllowedError):
        cancel_appointment(appointment=existing_appointment, reason="second cancellation")


def test_cancel_appointment_no_fee_with_plenty_of_notice(existing_appointment):
    cancelled = cancel_appointment(appointment=existing_appointment, reason="")
    assert cancelled.fee_applies is False
    assert cancelled.fee_amount is None


def test_cancel_appointment_fee_applies_within_notice_window():
    # CLINIC_CANCELLATION_NOTICE_HOURS defaults to 2 hours; 90 minutes'
    # notice is inside that window but still respects the separate
    # CLINIC_MIN_BOOKING_NOTICE_MINUTES (60) needed to book at all.
    start = timezone.now() + dt.timedelta(minutes=90)
    appointment = book_appointment(
        patient=PatientFactory(),
        doctor=DoctorFactory(),
        branch=BranchFactory(),
        start_time=start,
        end_time=start + dt.timedelta(minutes=15),
    )
    cancelled = cancel_appointment(appointment=appointment, reason="")
    assert cancelled.fee_applies is True
    assert cancelled.fee_amount == settings.CLINIC_LATE_CHANGE_FEE_AMOUNT


def test_reschedule_no_fee_with_plenty_of_notice(existing_appointment):
    new_start = existing_appointment.start_time + dt.timedelta(days=1)
    new_appointment = reschedule_appointment(
        appointment=existing_appointment,
        new_start_time=new_start,
        new_end_time=new_start + dt.timedelta(minutes=15),
    )
    assert new_appointment.fee_applies is False
    assert new_appointment.fee_amount is None


def test_reschedule_fee_applies_within_notice_window():
    # CLINIC_RESCHEDULE_NOTICE_HOURS defaults to 4 hours; 90 minutes'
    # notice on the *original* appointment is inside that window.
    start = timezone.now() + dt.timedelta(minutes=90)
    appointment = book_appointment(
        patient=PatientFactory(),
        doctor=DoctorFactory(),
        branch=BranchFactory(),
        start_time=start,
        end_time=start + dt.timedelta(minutes=15),
    )
    new_start = start + dt.timedelta(days=3)
    new_appointment = reschedule_appointment(
        appointment=appointment,
        new_start_time=new_start,
        new_end_time=new_start + dt.timedelta(minutes=15),
    )
    assert new_appointment.fee_applies is True
    assert new_appointment.fee_amount == settings.CLINIC_LATE_CHANGE_FEE_AMOUNT


def test_cancel_appointment_rejects_past_appointment():
    from apps.appointments.models import Appointment

    start = timezone.now() - dt.timedelta(hours=2)
    appointment = Appointment.objects.create(
        patient=PatientFactory(),
        doctor=DoctorFactory(),
        branch=BranchFactory(),
        start_time=start,
        end_time=start + dt.timedelta(minutes=15),
    )
    with pytest.raises(CancellationNotAllowedError):
        cancel_appointment(appointment=appointment, reason="too late")
