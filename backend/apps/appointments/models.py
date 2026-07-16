from __future__ import annotations

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.db import models

from apps.appointments.db_functions import TsTzRange
from apps.common.models import BaseModel, OptimisticLockMixin


class AppointmentStatus(models.TextChoices):
    REQUESTED = "requested", "Requested"
    CONFIRMED = "confirmed", "Confirmed"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"
    NO_SHOW = "no_show", "No Show"
    RESCHEDULED = "rescheduled", "Rescheduled (superseded)"

    @classmethod
    def active_statuses(cls) -> list[str]:
        """Statuses that occupy a doctor's calendar and must not overlap."""
        return [cls.REQUESTED, cls.CONFIRMED]


class BookingChannel(models.TextChoices):
    VOICE_AI = "voice_ai", "Voice AI Receptionist"
    FRONT_DESK = "front_desk", "Front Desk"
    WEB = "web", "Web / Patient Portal"
    CLINIKO_IMPORT = "cliniko_import", "Imported from Cliniko"


class CancelledByType(models.TextChoices):
    PATIENT = "patient", "Patient"
    STAFF = "staff", "Staff"
    SYSTEM = "system", "System (auto)"


class Appointment(BaseModel, OptimisticLockMixin):
    """
    A single booked visit. `start_time`/`end_time` are timezone-aware
    (stored UTC, always rendered in `branch.timezone` — Asia/Kolkata — at
    the API/voice boundary).

    Double-booking prevention is layered:
      1. `select_for_update()` on the doctor's candidate slot inside an
         atomic transaction at booking time (apps.appointments.services
         .booking_service) — the primary defense, catches the race before
         it ever reaches the database.
      2. The partial unique index below — catches same-start-time
         collisions cheaply.
      3. The `ExclusionConstraint` — a Postgres GiST exclusion constraint
         (requires `btree_gist`) that rejects ANY overlapping time range
         for the same doctor among active appointments, even with
         variable-length appointments. This is the true backstop: it holds
         even if application code has a bug.
    """

    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.PROTECT, related_name="appointments"
    )
    doctor = models.ForeignKey(
        "doctors.Doctor", on_delete=models.PROTECT, related_name="appointments"
    )
    branch = models.ForeignKey(
        "branches.Branch", on_delete=models.PROTECT, related_name="appointments"
    )
    call_session = models.ForeignKey(
        "call_sessions.CallSession",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appointments",
    )

    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField()

    status = models.CharField(
        max_length=16, choices=AppointmentStatus.choices, default=AppointmentStatus.REQUESTED
    )
    reason_for_visit = models.CharField(max_length=500, blank=True)
    is_follow_up = models.BooleanField(default=False)
    booking_channel = models.CharField(
        max_length=20, choices=BookingChannel.choices, default=BookingChannel.VOICE_AI
    )

    idempotency_key = models.CharField(max_length=128, unique=True, null=True, blank=True)
    cliniko_appointment_id = models.CharField(max_length=64, blank=True, db_index=True)

    rescheduled_from = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rescheduled_to",
        help_text="If this appointment was created by rescheduling, points at the superseded row.",
    )

    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=255, blank=True)
    cancelled_by = models.CharField(max_length=10, choices=CancelledByType.choices, blank=True)

    notes = models.TextField(blank=True)

    class Meta:
        db_table = "appointment"
        ordering = ["-start_time"]
        indexes = [
            models.Index(fields=["doctor", "start_time"]),
            models.Index(fields=["branch", "start_time"]),
            models.Index(fields=["patient", "start_time"]),
            models.Index(fields=["status"]),
            models.Index(fields=["cliniko_appointment_id"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_time__lt=models.F("end_time")),
                name="appointment_start_before_end",
            ),
            models.UniqueConstraint(
                fields=["doctor", "start_time"],
                condition=models.Q(status__in=AppointmentStatus.active_statuses()),
                name="unique_active_doctor_start_time",
            ),
            ExclusionConstraint(
                name="exclude_overlapping_active_doctor_appointments",
                expressions=[
                    ("doctor", RangeOperators.EQUAL),
                    (TsTzRange("start_time", "end_time"), RangeOperators.OVERLAPS),
                ],
                condition=models.Q(status__in=AppointmentStatus.active_statuses()),
            ),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.patient} with {self.doctor} @ {self.start_time.isoformat()}"

    @property
    def is_active(self) -> bool:
        return self.status in AppointmentStatus.active_statuses()


class AppointmentHistoryAction(models.TextChoices):
    CREATED = "created", "Created"
    CONFIRMED = "confirmed", "Confirmed"
    RESCHEDULED = "rescheduled", "Rescheduled"
    CANCELLED = "cancelled", "Cancelled"
    COMPLETED = "completed", "Completed"
    NO_SHOW = "no_show", "Marked No-Show"
    PMS_SYNC_SUCCEEDED = "pms_sync_succeeded", "Synced to PMS"
    PMS_SYNC_FAILED = "pms_sync_failed", "PMS Sync Failed"


class PerformedByType(models.TextChoices):
    PATIENT = "patient", "Patient (via voice)"
    STAFF = "staff", "Staff"
    VOICE_AI = "voice_ai", "Voice AI (autonomous)"
    SYSTEM = "system", "System"


class AppointmentHistory(BaseModel):
    """
    Append-only audit trail of every state transition an Appointment goes
    through. Never mutated after creation — written once by the services
    layer inside the same transaction as the state change it records, so it
    can never drift from the row it describes.
    """

    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="history")
    action = models.CharField(max_length=32, choices=AppointmentHistoryAction.choices)
    changes = models.JSONField(
        default=dict,
        blank=True,
        help_text='Before/after diff, e.g. {"start_time": {"from": "...", "to": "..."}}',
    )
    performed_by_type = models.CharField(max_length=16, choices=PerformedByType.choices)
    performed_by_identifier = models.CharField(
        max_length=150, blank=True, help_text="Staff username, or the CallSession id for voice_ai."
    )
    call_session = models.ForeignKey(
        "call_sessions.CallSession",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appointment_history_entries",
    )
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "appointment_history"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["appointment", "-created_at"]),
            models.Index(fields=["action"]),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.appointment_id} {self.action} @ {self.created_at.isoformat()}"
