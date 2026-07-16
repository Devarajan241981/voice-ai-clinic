from __future__ import annotations

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

from apps.common.models import BaseModel


class ActorType(models.TextChoices):
    STAFF = "staff", "Staff"
    VOICE_AI = "voice_ai", "Voice AI"
    SYSTEM = "system", "System"
    PATIENT = "patient", "Patient"


class AuditLog(BaseModel):
    """
    General-purpose, append-only audit trail for security- and
    compliance-relevant actions: staff auth events, CRUD on patient/
    appointment records, admin actions, PMS sync triggers. Domain-specific
    business history (what happened to a specific appointment) lives in
    `apps.appointments.models.AppointmentHistory` instead — this table
    answers "who did what, from where, when" across the whole system.
    """

    actor_type = models.CharField(max_length=16, choices=ActorType.choices)
    actor_identifier = models.CharField(
        max_length=150,
        help_text="Staff username, or the CallSession id for voice_ai/system actions.",
    )
    action = models.CharField(max_length=100, db_index=True, help_text='e.g. "appointment.cancel"')

    content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    object_id = models.UUIDField(null=True, blank=True)
    target = GenericForeignKey("content_type", "object_id")

    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "audit_log"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["actor_type", "actor_identifier"]),
            models.Index(fields=["action"]),
            models.Index(fields=["content_type", "object_id"]),
            models.Index(fields=["request_id"]),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        when = self.created_at.isoformat()
        return f"{self.actor_type}:{self.actor_identifier} {self.action} @ {when}"


class ToolExecutionStatus(models.TextChoices):
    SUCCESS = "success", "Success"
    VALIDATION_ERROR = "validation_error", "Validation Error"
    ERROR = "error", "Error"


class ToolExecutionLog(BaseModel):
    """
    One row per invocation of a voice tool function (`search_patient`,
    `book_appointment`, etc — see apps.voice.tools). This is the system's
    proof that the AI never touched the database directly: every action it
    took is a logged, timed, replayable call through this layer, keyed to
    the CallSession it happened on.
    """

    call_session = models.ForeignKey(
        "call_sessions.CallSession", on_delete=models.CASCADE, related_name="tool_executions"
    )
    tool_name = models.CharField(max_length=64, db_index=True)
    retell_invocation_id = models.CharField(max_length=128, blank=True, db_index=True)

    request_payload = models.JSONField(default=dict, blank=True)
    response_payload = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=20, choices=ToolExecutionStatus.choices)
    error_message = models.TextField(blank=True)

    latency_ms = models.PositiveIntegerField(
        help_text="Wall-clock time to execute the tool function."
    )
    idempotency_key = models.CharField(max_length=128, blank=True, db_index=True)

    class Meta:
        db_table = "tool_execution_log"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["call_session", "created_at"]),
            models.Index(fields=["tool_name", "status"]),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.tool_name} ({self.status}) — {self.latency_ms}ms"
