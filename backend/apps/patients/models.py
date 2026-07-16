from __future__ import annotations

from django.db import models

from apps.common.models import BaseModel
from apps.common.validators import validate_e164_phone_number, validate_not_blank
from apps.doctors.models import Language


class PatientSource(models.TextChoices):
    VOICE_AI = "voice_ai", "Voice AI Receptionist"
    WALK_IN = "walk_in", "Walk-in / Front Desk"
    CLINIKO_IMPORT = "cliniko_import", "Imported from Cliniko"
    WEB = "web", "Web / Patient Portal"


class Gender(models.TextChoices):
    MALE = "M", "Male"
    FEMALE = "F", "Female"
    OTHER = "O", "Other"
    UNDISCLOSED = "U", "Prefer not to say"


class Patient(BaseModel):
    """
    A clinic patient. Phone number is deliberately NOT unique — Indian
    households commonly share one contact number across family members —
    so returning-patient lookup (see apps.voice.tools.search_patient)
    matches on phone number and then disambiguates by name/DOB when more
    than one patient shares that number.
    """

    first_name = models.CharField(max_length=100, validators=[validate_not_blank])
    last_name = models.CharField(max_length=100, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=1, choices=Gender.choices, default=Gender.UNDISCLOSED)

    phone_number = models.CharField(
        max_length=20, db_index=True, validators=[validate_e164_phone_number]
    )
    alternate_phone_number = models.CharField(
        max_length=20, blank=True, validators=[validate_e164_phone_number]
    )
    email = models.EmailField(blank=True)

    preferred_language = models.CharField(
        max_length=8, choices=Language.choices, default=Language.ENGLISH
    )

    address_line1 = models.CharField(max_length=255, blank=True)
    address_line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=12, blank=True)

    home_branch = models.ForeignKey(
        "branches.Branch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="patients",
    )

    emergency_contact_name = models.CharField(max_length=200, blank=True)
    emergency_contact_phone = models.CharField(
        max_length=20, blank=True, validators=[validate_e164_phone_number]
    )

    cliniko_patient_id = models.CharField(
        max_length=64, blank=True, db_index=True, help_text="Cliniko `patient_id` for PMS sync."
    )
    source = models.CharField(
        max_length=20, choices=PatientSource.choices, default=PatientSource.VOICE_AI
    )
    notes = models.TextField(blank=True)

    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "patient"
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["phone_number"]),
            models.Index(fields=["last_name", "first_name"]),
            models.Index(fields=["cliniko_patient_id"]),
            models.Index(fields=["is_active"]),
        ]
        constraints = [
            # Guards create_patient against creating an exact duplicate
            # record for the same person on the same phone number — the
            # service layer still does a fuzzy pre-check, this is the
            # hard backstop.
            models.UniqueConstraint(
                fields=["phone_number", "first_name", "last_name", "date_of_birth"],
                name="unique_patient_identity_per_phone",
            )
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.full_name} ({self.phone_number})"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()
