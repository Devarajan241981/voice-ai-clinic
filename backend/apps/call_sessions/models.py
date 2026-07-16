from __future__ import annotations

from django.db import models

from apps.common.models import BaseModel, OptimisticLockMixin
from apps.common.validators import validate_e164_phone_number


class CallDirection(models.TextChoices):
    INBOUND = "inbound", "Inbound"
    OUTBOUND = "outbound", "Outbound (callback)"


class CallStatus(models.TextChoices):
    RINGING = "ringing", "Ringing"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED = "completed", "Completed"
    DROPPED = "dropped", "Dropped"
    FAILED = "failed", "Failed"


class DetectedLanguage(models.TextChoices):
    ENGLISH = "en", "English"
    HINDI = "hi", "Hindi"
    MIXED = "mixed", "Mixed / Code-switched"
    UNKNOWN = "unknown", "Unknown"


class CallOutcome(models.TextChoices):
    BOOKED = "booked", "Appointment Booked"
    RESCHEDULED = "rescheduled", "Appointment Rescheduled"
    CANCELLED = "cancelled", "Appointment Cancelled"
    INFO_PROVIDED = "info_provided", "Information Provided"
    CALLBACK_REQUESTED = "callback_requested", "Callback Requested"
    ESCALATED = "escalated", "Escalated to Human"
    ABANDONED = "abandoned", "Abandoned / No Resolution"
    NO_ACTION = "no_action", "No Action Taken"


class CallSession(BaseModel):
    """
    One phone call handled (or attempted) by the Retell voice agent, from
    ring to hangup. This is the top-level object every tool call,
    conversation-state checkpoint, callback request, and appointment
    created during the call links back to — the single thread that lets us
    reconstruct "what happened on this call" end to end.
    """

    retell_call_id = models.CharField(max_length=128, unique=True, db_index=True)
    retell_agent_id = models.CharField(max_length=128, blank=True)

    branch = models.ForeignKey(
        "branches.Branch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="call_sessions",
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="call_sessions",
    )

    direction = models.CharField(
        max_length=10, choices=CallDirection.choices, default=CallDirection.INBOUND
    )
    from_number = models.CharField(max_length=20, validators=[validate_e164_phone_number])
    to_number = models.CharField(max_length=20, validators=[validate_e164_phone_number])

    status = models.CharField(max_length=16, choices=CallStatus.choices, default=CallStatus.RINGING)
    detected_language = models.CharField(
        max_length=10, choices=DetectedLanguage.choices, default=DetectedLanguage.UNKNOWN
    )
    outcome = models.CharField(max_length=20, choices=CallOutcome.choices, blank=True)

    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    disconnection_reason = models.CharField(max_length=64, blank=True)

    was_dropped = models.BooleanField(default=False)
    resumed_from = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resumed_by",
        help_text="If this is a callback after a drop, points at the dropped call.",
    )

    transcript = models.JSONField(
        default=list, blank=True, help_text="Ordered list of {role, text, timestamp_ms} turns."
    )
    recording_url = models.URLField(blank=True)

    asr_latency_ms_avg = models.PositiveIntegerField(null=True, blank=True)
    llm_latency_ms_avg = models.PositiveIntegerField(null=True, blank=True)
    tts_latency_ms_avg = models.PositiveIntegerField(null=True, blank=True)
    turn_count = models.PositiveIntegerField(default=0)

    raw_webhook_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "call_session"
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["retell_call_id"]),
            models.Index(fields=["from_number"]),
            models.Index(fields=["status"]),
            models.Index(fields=["branch", "started_at"]),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"Call {self.retell_call_id} ({self.status})"


class ConversationState(BaseModel, OptimisticLockMixin):
    """
    Durable checkpoint of the in-progress conversation's working memory.

    During a live call, the authoritative copy of this state lives in Redis
    (`apps.call_sessions.state_store`) for sub-millisecond read/write on
    every turn. This row is the periodic durable checkpoint — written after
    every meaningful state transition (identity resolved, intent locked in,
    slot selected, confirmation pending, etc.) — so that a dropped call or a
    worker restart can be recovered via `resume_call` without asking the
    patient to repeat themselves from scratch.
    """

    call_session = models.OneToOneField(
        CallSession, on_delete=models.CASCADE, related_name="conversation_state"
    )
    state = models.JSONField(
        default=dict,
        blank=True,
        help_text=(
            "Structured slot-filling memory: intent, identified_patient_id, "
            "branch_id, doctor_id, candidate_slot, collected_fields, "
            "pending_confirmation, language, last_tool_called, etc."
        ),
    )
    checkpoint_sequence = models.PositiveIntegerField(default=0)
    last_tool_called = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "conversation_state"
        indexes = [models.Index(fields=["call_session"])]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"State for {self.call_session_id} @ checkpoint {self.checkpoint_sequence}"


class CallbackReason(models.TextChoices):
    REQUESTED_HUMAN = "requested_human", "Patient Requested a Human"
    DROPPED_CALL_INCOMPLETE = "dropped_call_incomplete", "Dropped Call — Booking Incomplete"
    COMPLEX_QUERY = "complex_query", "Query Too Complex for AI"
    NO_SLOTS_AVAILABLE = "no_slots_available", "No Suitable Slot Found"
    PATIENT_REQUESTED_LATER = "patient_requested_later", "Patient Asked to Be Called Back Later"
    SYSTEM_ERROR = "system_error", "System Error During Call"


class CallbackStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SCHEDULED = "scheduled", "Scheduled"
    ATTEMPTED = "attempted", "Attempted"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class CallbackRequest(BaseModel):
    """
    A promise to call the patient back — either because the AI couldn't
    finish (dropped call, ambiguous request escalated to a human) or
    because the patient explicitly asked for a callback at a later time.
    """

    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="callback_requests",
    )
    phone_number = models.CharField(max_length=20, validators=[validate_e164_phone_number])
    branch = models.ForeignKey(
        "branches.Branch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="callback_requests",
    )

    reason = models.CharField(max_length=32, choices=CallbackReason.choices)
    notes = models.TextField(blank=True)

    preferred_window_start = models.DateTimeField(null=True, blank=True)
    preferred_window_end = models.DateTimeField(null=True, blank=True)

    status = models.CharField(
        max_length=16, choices=CallbackStatus.choices, default=CallbackStatus.PENDING
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    last_attempted_at = models.DateTimeField(null=True, blank=True)

    assigned_to = models.ForeignKey(
        "common.StaffProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_callbacks",
    )

    originating_call_session = models.ForeignKey(
        CallSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="callbacks_created",
    )
    resulting_call_session = models.ForeignKey(
        CallSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fulfills_callback",
    )

    class Meta:
        db_table = "callback_request"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["phone_number"]),
            models.Index(fields=["branch", "status"]),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"Callback for {self.phone_number} ({self.status})"
