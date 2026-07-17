from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils.text import slugify

from apps.common.models import BaseModel
from apps.common.validators import validate_not_blank


class Language(models.TextChoices):
    ENGLISH = "en", "English"
    HINDI = "hi", "Hindi"
    TELUGU = "te", "Telugu"


class Doctor(BaseModel):
    """
    A practicing clinician. Which branches/times a doctor is actually
    reachable at is expressed through `DoctorAvailability`, not here — a
    doctor may split their week across both Apollo branches.
    """

    first_name = models.CharField(max_length=100, validators=[validate_not_blank])
    last_name = models.CharField(max_length=100, validators=[validate_not_blank])
    slug = models.SlugField(max_length=220, unique=True, blank=True)

    department = models.ForeignKey(
        "branches.Department", on_delete=models.PROTECT, related_name="doctors"
    )

    registration_number = models.CharField(
        max_length=64,
        unique=True,
        help_text="State Medical Council registration number.",
    )
    designation = models.CharField(
        max_length=150, help_text='e.g. "Senior Consultant Cardiologist"'
    )
    qualifications = models.CharField(max_length=255, help_text='e.g. "MBBS, MD, DM (Cardiology)"')
    years_of_experience = models.PositiveSmallIntegerField(default=0)
    gender = models.CharField(
        max_length=1, choices=[("M", "Male"), ("F", "Female"), ("O", "Other")], blank=True
    )
    languages_spoken = ArrayField(
        base_field=models.CharField(max_length=8, choices=Language.choices),
        default=list,
        blank=True,
        help_text="Languages this doctor can consult in.",
    )
    bio = models.TextField(blank=True)

    consultation_duration_minutes = models.PositiveSmallIntegerField(
        default=15,
        help_text="Default slot length for this doctor; overridable per DoctorAvailability row.",
    )
    buffer_minutes = models.PositiveSmallIntegerField(
        default=0,
        help_text=(
            "Minimum gap required immediately before and after any of this "
            "doctor's appointments (e.g. for notes, room turnover). 0 means "
            "back-to-back booking is fine. Enforced both when searching for "
            "slots and at booking write time — see slot_finder.py and "
            "booking_service.py."
        ),
    )
    consultation_fee = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)

    cliniko_practitioner_id = models.CharField(
        max_length=64, blank=True, help_text="Cliniko `practitioner_id` for PMS sync."
    )

    is_accepting_new_patients = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "doctor"
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["slug"]),
            models.Index(fields=["last_name", "first_name"]),
            models.Index(fields=["is_active"]),
            models.Index(fields=["department"]),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"Dr. {self.first_name} {self.last_name}"

    @property
    def full_name(self) -> str:
        return f"Dr. {self.first_name} {self.last_name}"

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(f"{self.first_name}-{self.last_name}-{self.registration_number}")
        super().save(*args, **kwargs)


class AvailabilityType(models.TextChoices):
    RECURRING = "recurring", "Recurring weekly"
    ONE_OFF = "one_off", "One-off addition"
    BLOCKED = "blocked", "Blocked (leave / holiday)"


class Weekday(models.IntegerChoices):
    MONDAY = 0, "Monday"
    TUESDAY = 1, "Tuesday"
    WEDNESDAY = 2, "Wednesday"
    THURSDAY = 3, "Thursday"
    FRIDAY = 4, "Friday"
    SATURDAY = 5, "Saturday"
    SUNDAY = 6, "Sunday"


class DoctorAvailability(BaseModel):
    """
    A doctor's schedule at a given branch.

    Two shapes, distinguished by `availability_type`:
      * RECURRING — a weekly template (`weekday` + `start_time`/`end_time`),
        optionally bounded by `effective_from`/`effective_to`.
      * ONE_OFF / BLOCKED — a specific calendar `specific_date` override,
        used for extra clinics or for leave/holiday blackouts that should
        take precedence over the recurring template for that date.

    Slot generation (see apps.appointments.services.slot_finder) reads the
    recurring template for a date, then subtracts any BLOCKED rows and adds
    any ONE_OFF rows for that same date, before checking existing
    Appointments for what's actually still free.
    """

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="availabilities")
    branch = models.ForeignKey(
        "branches.Branch", on_delete=models.CASCADE, related_name="doctor_availabilities"
    )
    availability_type = models.CharField(
        max_length=16, choices=AvailabilityType.choices, default=AvailabilityType.RECURRING
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices, null=True, blank=True)
    specific_date = models.DateField(null=True, blank=True)

    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_duration_minutes = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Overrides Doctor.consultation_duration_minutes if set."
    )

    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)

    is_active = models.BooleanField(default=True, db_index=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "doctor_availability"
        ordering = ["doctor_id", "weekday", "start_time"]
        indexes = [
            models.Index(fields=["doctor", "branch", "weekday"]),
            models.Index(fields=["doctor", "specific_date"]),
            models.Index(fields=["branch", "weekday"]),
            models.Index(fields=["is_active"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_time__lt=models.F("end_time")),
                name="doctor_availability_start_before_end",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        availability_type="recurring",
                        weekday__isnull=False,
                        specific_date__isnull=True,
                    )
                    | models.Q(
                        availability_type__in=["one_off", "blocked"],
                        weekday__isnull=True,
                        specific_date__isnull=False,
                    )
                ),
                name="doctor_availability_type_matches_schedule_kind",
            ),
            models.UniqueConstraint(
                fields=[
                    "doctor",
                    "branch",
                    "availability_type",
                    "weekday",
                    "specific_date",
                    "start_time",
                    "end_time",
                ],
                name="unique_doctor_availability_slot_definition",
            ),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        when = self.get_weekday_display() if self.weekday is not None else self.specific_date
        return f"{self.doctor} @ {self.branch.code} — {when} {self.start_time}-{self.end_time}"

    @property
    def effective_slot_duration_minutes(self) -> int:
        return self.slot_duration_minutes or self.doctor.consultation_duration_minutes
