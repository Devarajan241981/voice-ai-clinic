from __future__ import annotations

import structlog
from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from apps.pms.models import PMSSync, SyncStatus
from apps.pms.services import process_sync_job

logger = structlog.get_logger(__name__)


@shared_task(
    bind=True,
    max_retries=5,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def sync_record_to_pms(self, sync_job_id: str) -> None:
    """Enqueued right after a `PMSSync` row is created — see apps.pms.services.enqueue_sync."""
    process_sync_job(sync_job_id)


@shared_task
def process_pending_sync_jobs() -> int:
    """
    Celery-beat periodic sweep (every minute — see docker/celery-beat
    schedule in config.settings) that picks up:
      * jobs whose `next_retry_at` backoff window has elapsed, and
      * jobs that were left IN_PROGRESS by a worker that crashed mid-sync.
    Returns the number of jobs re-enqueued, for monitoring.
    """
    now = timezone.now()
    due = PMSSync.objects.filter(
        Q(status=SyncStatus.PENDING, next_retry_at__lte=now)
        | Q(status=SyncStatus.PENDING, next_retry_at__isnull=True)
        | Q(
            status=SyncStatus.IN_PROGRESS,
            last_attempted_at__lte=now - timezone.timedelta(minutes=10),
        )
    ).values_list("id", flat=True)[:200]

    count = 0
    for sync_job_id in due:
        sync_record_to_pms.delay(str(sync_job_id))
        count += 1
    if count:
        logger.info("pms_sync_sweep_enqueued", count=count)
    return count
