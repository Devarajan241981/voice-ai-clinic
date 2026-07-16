import datetime as dt
from unittest.mock import MagicMock, patch

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.pms import services
from apps.pms.cliniko.exceptions import ClinikoServerError
from apps.pms.models import SyncStatus
from tests.factories import BranchFactory, DoctorFactory, PatientFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def enabled_sync():
    with override_settings(CLINIKO_SYNC_ENABLED=True):
        yield


def test_enqueue_sync_creates_pending_job():
    patient = PatientFactory()
    sync_job = services.enqueue_sync(patient)
    assert sync_job.status == SyncStatus.PENDING
    assert sync_job.local_object.id == patient.id


def test_process_sync_job_marks_succeeded_on_client_success(enabled_sync):
    patient = PatientFactory()
    sync_job = services.enqueue_sync(patient)

    mock_client = MagicMock()
    mock_client.create_patient.return_value = {"id": "cliniko-123"}
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with patch("apps.pms.services.get_cliniko_client", return_value=mock_client):
        services.process_sync_job(str(sync_job.id))

    sync_job.refresh_from_db()
    patient.refresh_from_db()
    assert sync_job.status == SyncStatus.SUCCEEDED
    assert sync_job.remote_id == "cliniko-123"
    assert patient.cliniko_patient_id == "cliniko-123"


def test_process_sync_job_schedules_retry_on_transient_failure(enabled_sync):
    patient = PatientFactory()
    sync_job = services.enqueue_sync(patient)

    mock_client = MagicMock()
    mock_client.create_patient.side_effect = ClinikoServerError("temporary outage")
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with patch("apps.pms.services.get_cliniko_client", return_value=mock_client):
        services.process_sync_job(str(sync_job.id))

    sync_job.refresh_from_db()
    assert sync_job.status == SyncStatus.PENDING
    assert sync_job.attempts == 1
    assert sync_job.next_retry_at is not None


def test_process_sync_job_marks_failed_after_exhausting_retries(enabled_sync):
    patient = PatientFactory()
    sync_job = services.enqueue_sync(patient)
    sync_job.attempts = sync_job.max_attempts - 1
    sync_job.save(update_fields=["attempts"])

    mock_client = MagicMock()
    mock_client.create_patient.side_effect = ClinikoServerError("still down")
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with patch("apps.pms.services.get_cliniko_client", return_value=mock_client):
        services.process_sync_job(str(sync_job.id))

    sync_job.refresh_from_db()
    assert sync_job.status == SyncStatus.FAILED


def test_process_sync_job_skips_when_sync_disabled():
    patient = PatientFactory()
    sync_job = services.enqueue_sync(patient)

    with patch("apps.pms.services.get_cliniko_client") as mock_factory:
        services.process_sync_job(str(sync_job.id))
        mock_factory.assert_not_called()

    sync_job.refresh_from_db()
    assert sync_job.status == SyncStatus.PENDING


def test_process_sync_job_is_a_noop_if_already_succeeded(enabled_sync):
    patient = PatientFactory()
    sync_job = services.enqueue_sync(patient)
    sync_job.status = SyncStatus.SUCCEEDED
    sync_job.save(update_fields=["status"])

    with patch("apps.pms.services.get_cliniko_client") as mock_factory:
        services.process_sync_job(str(sync_job.id))
        mock_factory.assert_not_called()


def _book_appointment_for_sync():
    from apps.appointments.services.booking_service import book_appointment

    branch = BranchFactory()
    doctor = DoctorFactory()
    patient = PatientFactory()
    start = timezone.now() + dt.timedelta(days=1)
    return book_appointment(
        patient=patient,
        doctor=doctor,
        branch=branch,
        start_time=start,
        end_time=start + dt.timedelta(minutes=15),
    )


def test_process_sync_job_rejects_appointment_with_no_department_appointment_type(enabled_sync):
    appointment = _book_appointment_for_sync()
    assert appointment.doctor.department.cliniko_appointment_type_id == ""
    sync_job = services.enqueue_sync(appointment)

    with patch("apps.pms.services.get_cliniko_client") as mock_factory:
        services.process_sync_job(str(sync_job.id))
        mock_factory.assert_not_called()

    sync_job.refresh_from_db()
    assert sync_job.status == SyncStatus.PENDING
    assert "cliniko_appointment_type_id" in sync_job.last_error


def test_process_sync_job_syncs_appointment_once_department_is_configured(enabled_sync):
    appointment = _book_appointment_for_sync()
    department = appointment.doctor.department
    department.cliniko_appointment_type_id = "apt-type-123"
    department.save(update_fields=["cliniko_appointment_type_id"])

    sync_job = services.enqueue_sync(appointment)

    mock_client = MagicMock()
    mock_client.create_appointment.return_value = {"id": "cliniko-appt-456"}
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with patch("apps.pms.services.get_cliniko_client", return_value=mock_client):
        services.process_sync_job(str(sync_job.id))

    sync_job.refresh_from_db()
    appointment.refresh_from_db()
    assert sync_job.status == SyncStatus.SUCCEEDED
    assert appointment.cliniko_appointment_id == "cliniko-appt-456"
    sent_payload = mock_client.create_appointment.call_args.args[0]
    assert sent_payload["appointment_type_id"] == "apt-type-123"
