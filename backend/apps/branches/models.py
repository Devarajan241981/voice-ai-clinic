from __future__ import annotations

from django.db import models
from django.utils.text import slugify

from apps.common.models import BaseModel
from apps.common.validators import validate_e164_phone_number, validate_not_blank


class Department(BaseModel):
    """
    A clinical department (Cardiology, Orthopaedics, ...). Departments are
    clinic-wide — which branches actually offer a department, and which
    doctors staff it, is expressed through `Doctor.department` +
    `DoctorAvailability`, not a direct link here.
    """

    name = models.CharField(max_length=120, unique=True, validators=[validate_not_blank])
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True)
    cliniko_appointment_type_id = models.CharField(
        max_length=64,
        blank=True,
        help_text="Cliniko `appointment_type_id` this department's visits sync as.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "department"
        ordering = ["name"]
        indexes = [models.Index(fields=["slug"]), models.Index(fields=["is_active"])]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Branch(BaseModel):
    """
    A physical clinic location. Two rows are seeded for this project
    (Apollo Hospitals — Jubilee Hills and Apollo Hospitals — Hitec City),
    but the model places no hard limit on branch count so the clinic can
    expand without a schema change.
    """

    name = models.CharField(max_length=150, unique=True, validators=[validate_not_blank])
    slug = models.SlugField(max_length=170, unique=True, blank=True)
    code = models.CharField(
        max_length=10,
        unique=True,
        help_text="Short internal code used in logs/reports, e.g. JBH, HTC.",
    )
    address_line1 = models.CharField(max_length=255)
    address_line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=12)
    country = models.CharField(max_length=100, default="India")

    phone_number = models.CharField(
        max_length=20,
        validators=[validate_e164_phone_number],
        help_text="Branch front-desk number, E.164 format.",
    )
    email = models.EmailField(blank=True)

    retell_phone_number = models.CharField(
        max_length=20,
        blank=True,
        validators=[validate_e164_phone_number],
        help_text="The Retell-provisioned DID that routes inbound calls to this branch's agent.",
    )
    cliniko_business_id = models.CharField(
        max_length=64,
        blank=True,
        help_text="Cliniko `business_id` this branch maps to, for PMS sync.",
    )

    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    opening_time = models.TimeField(default="08:00")
    closing_time = models.TimeField(default="20:00")
    operates_on_weekends = models.BooleanField(default=True)

    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "branch"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["slug"]),
            models.Index(fields=["code"]),
            models.Index(fields=["is_active"]),
        ]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
        self.code = self.code.upper()
        super().save(*args, **kwargs)
