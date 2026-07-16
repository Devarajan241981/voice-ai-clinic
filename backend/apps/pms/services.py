"""
Sync orchestration between local models and Cliniko.

Design: transactional outbox. A local write (booking, cancellation, patient
creation) commits and enqueues a `PMSSync` row in the SAME transaction — it
never blocks on Cliniko being reachable. `apps.pms.tasks.process_pending_sync`
(Celery) drains the outbox with retry/backoff. This keeps a slow or down PMS
from ever adding latency to a live phone call.
"""

from __future__ import annotations

import uuid

import structlog
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import ExternalServiceError
from apps.pms.cliniko.client import ClinikoClient
from apps.pms.cliniko.exceptions import ClinikoError, ClinikoNotFoundError, ClinikoRateLimitedError
from apps.pms.cliniko.mappers import appointment_to_cliniko_payload, patient_to_cliniko_payload
from apps.pms.models import PMSProvider, PMSSync, SyncDirection, SyncStatus

logger = structlog.get_logger(__name__)

_RETRY_BACKOFF_SECONDS = [30, 120, 600, 1800, 3600]  # 30s, 2m, 10m, 30m, 1h


def get_cliniko_client() -> ClinikoClient:
    return ClinikoClient(
        api_key=settings.CLINIKO_API_KEY,
        shard=settings.CLINIKO_SHARD,
        user_agent=settings.CLINIKO_USER_AGENT,
        base_url=settings.CLINIKO_API_BASE_URL or None,
        timeout_seconds=settings.CLINIKO_HTTP_TIMEOUT_SECONDS,
        max_retries=settings.CLINIKO_HTTP_MAX_RETRIES,
    )


def enqueue_sync(
    local_object,
    *,
    direction: str = SyncDirection.PUSH,
    provider: str = PMSProvider.CLINIKO,
    idempotency_key: str | None = None,
) -> PMSSync:
    """
    Enqueues a sync job for `local_object` (a `Patient` or `Appointment`
    instance). Call this from inside the same `transaction.atomic()` block
    as the local write it's syncing, so the outbox entry can never exist
    without the row it describes (or vice versa).
    """
    content_type = ContentType.objects.get_for_model(local_object)
    key = (
        idempotency_key
        or f"{provider}:{direction}:{content_type.model}:{local_object.pk}:{uuid.uuid4().hex[:12]}"
    )
    return PMSSync.objects.create(
        provider=provider,
        direction=direction,
        content_type=content_type,
        object_id=local_object.pk,
        idempotency_key=key,
        status=SyncStatus.PENDING,
    )


def _mark_failed(sync_job: PMSSync, error: Exception) -> None:
    sync_job.attempts += 1
    sync_job.last_attempted_at = timezone.now()
    sync_job.last_error = str(error)
    if sync_job.is_exhausted:
        sync_job.status = SyncStatus.FAILED
        sync_job.next_retry_at = None
        logger.error("pms_sync_exhausted", sync_job_id=str(sync_job.id), error=str(error))
    else:
        sync_job.status = SyncStatus.PENDING
        backoff = _RETRY_BACKOFF_SECONDS[
            min(sync_job.attempts - 1, len(_RETRY_BACKOFF_SECONDS) - 1)
        ]
        sync_job.next_retry_at = timezone.now() + timezone.timedelta(seconds=backoff)
        logger.warning(
            "pms_sync_retry_scheduled", sync_job_id=str(sync_job.id), backoff_seconds=backoff
        )
    sync_job.save(
        update_fields=["attempts", "last_attempted_at", "last_error", "status", "next_retry_at"]
    )


def _mark_succeeded(sync_job: PMSSync, *, remote_id: str, response_payload: dict) -> None:
    sync_job.status = SyncStatus.SUCCEEDED
    sync_job.remote_id = remote_id
    sync_job.response_payload = response_payload
    sync_job.last_attempted_at = timezone.now()
    sync_job.next_retry_at = None
    sync_job.save(
        update_fields=[
            "status",
            "remote_id",
            "response_payload",
            "last_attempted_at",
            "next_retry_at",
        ]
    )


def process_sync_job(sync_job_id: str) -> None:
    """Executed by the `pms_sync` Celery queue — see apps.pms.tasks."""
    if not settings.CLINIKO_SYNC_ENABLED:
        logger.info("pms_sync_disabled_skipping", sync_job_id=sync_job_id)
        return

    sync_job = PMSSync.objects.select_related("content_type").get(pk=sync_job_id)
    if sync_job.status == SyncStatus.SUCCEEDED:
        return

    sync_job.status = SyncStatus.IN_PROGRESS
    sync_job.save(update_fields=["status"])

    model_name = sync_job.content_type.model
    try:
        if model_name == "appointment":
            _validate_appointment_syncable(sync_job.local_object)

        with get_cliniko_client() as client:
            if model_name == "patient":
                remote_id, response = _sync_patient(client, sync_job)
            elif model_name == "appointment":
                remote_id, response = _sync_appointment(client, sync_job)
            else:
                raise ExternalServiceError(f"No Cliniko sync handler for model '{model_name}'.")
        _mark_succeeded(sync_job, remote_id=remote_id, response_payload=response)
        _persist_remote_id(sync_job, remote_id)
    except ClinikoRateLimitedError as exc:
        _mark_failed(sync_job, exc)
    except ClinikoNotFoundError as exc:
        _mark_failed(sync_job, exc)
    except ClinikoError as exc:
        _mark_failed(sync_job, exc)
    except Exception as exc:
        logger.exception("pms_sync_unexpected_error", sync_job_id=sync_job_id)
        _mark_failed(sync_job, exc)


def _sync_patient(client: ClinikoClient, sync_job: PMSSync) -> tuple[str, dict]:
    patient = sync_job.local_object
    payload = patient_to_cliniko_payload(patient)
    if patient.cliniko_patient_id:
        response = client.update_patient(patient.cliniko_patient_id, payload)
        return patient.cliniko_patient_id, response
    response = client.create_patient(payload)
    return str(response["id"]), response


def _validate_appointment_syncable(appointment) -> None:
    """Fail fast — before even opening a Cliniko connection — if the
    department this appointment's doctor belongs to hasn't been mapped to
    a Cliniko appointment type yet."""
    department = appointment.doctor.department
    if not department.cliniko_appointment_type_id:
        raise ExternalServiceError(
            f"Department '{department.name}' has no cliniko_appointment_type_id configured "
            "— set it in the Django admin before this department's appointments can sync. "
            "See docs/PMS_SETUP.md.",
            details={"department_id": str(department.id)},
        )


def _sync_appointment(client: ClinikoClient, sync_job: PMSSync) -> tuple[str, dict]:
    appointment = sync_job.local_object
    branch = appointment.branch
    doctor = appointment.doctor
    business_id = settings.CLINIKO_BUSINESS_IDS.get(branch.slug) or branch.cliniko_business_id
    payload = appointment_to_cliniko_payload(
        appointment,
        business_id=business_id,
        practitioner_id=doctor.cliniko_practitioner_id,
        appointment_type_id=doctor.department.cliniko_appointment_type_id,
    )
    if appointment.cliniko_appointment_id:
        response = client.update_appointment(appointment.cliniko_appointment_id, payload)
        return appointment.cliniko_appointment_id, response
    response = client.create_appointment(payload)
    return str(response["id"]), response


def _persist_remote_id(sync_job: PMSSync, remote_id: str) -> None:
    with transaction.atomic():
        local_object = sync_job.local_object
        model_name = sync_job.content_type.model
        if model_name == "patient" and not local_object.cliniko_patient_id:
            local_object.cliniko_patient_id = remote_id
            local_object.save(update_fields=["cliniko_patient_id", "updated_at"])
        elif model_name == "appointment" and not local_object.cliniko_appointment_id:
            local_object.cliniko_appointment_id = remote_id
            local_object.save(update_fields=["cliniko_appointment_id", "updated_at"])
