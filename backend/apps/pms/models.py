from __future__ import annotations

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

from apps.common.models import BaseModel


class PMSProvider(models.TextChoices):
    CLINIKO = "cliniko", "Cliniko"


class SyncDirection(models.TextChoices):
    PUSH = "push", "Push (local → PMS)"
    PULL = "pull", "Pull (PMS → local)"


class SyncStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    IN_PROGRESS = "in_progress", "In Progress"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"
    SKIPPED = "skipped", "Skipped"


class PMSSync(BaseModel):
    """
    Transactional-outbox-style record of one sync attempt between a local
    row (a `Patient` or an `Appointment`) and the external PMS (Cliniko).

    Local writes commit immediately and are never blocked on the PMS being
    reachable — a `PMSSync` row is enqueued in the same transaction as the
    local write, and a Celery task (`apps.pms.tasks.sync_pending_records`)
    processes it asynchronously with retry/backoff. This is what makes
    `sync_to_pms` safe to call from a live voice call without adding
    Cliniko's latency to the patient's turn-taking loop.
    """

    provider = models.CharField(
        max_length=20, choices=PMSProvider.choices, default=PMSProvider.CLINIKO
    )
    direction = models.CharField(
        max_length=10, choices=SyncDirection.choices, default=SyncDirection.PUSH
    )

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.UUIDField()
    local_object = GenericForeignKey("content_type", "object_id")

    remote_id = models.CharField(
        max_length=64, blank=True, help_text="The PMS-side record ID once known."
    )

    status = models.CharField(max_length=16, choices=SyncStatus.choices, default=SyncStatus.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    last_attempted_at = models.DateTimeField(null=True, blank=True)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    request_payload = models.JSONField(default=dict, blank=True)
    response_payload = models.JSONField(default=dict, blank=True)

    idempotency_key = models.CharField(max_length=128, unique=True)

    class Meta:
        db_table = "pms_sync"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
            models.Index(fields=["status"]),
            models.Index(fields=["provider", "status"]),
            models.Index(fields=["next_retry_at"]),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        target = f"{self.content_type.model}#{self.object_id}"
        return f"{self.provider}:{self.direction} {target} ({self.status})"

    @property
    def is_exhausted(self) -> bool:
        return self.attempts >= self.max_attempts
