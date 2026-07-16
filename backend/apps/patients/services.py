"""
Business logic for patient identity resolution and creation — the layer
`apps.voice.tools.search_patient` / `create_patient` call into, and the only
place that's allowed to decide "is this a returning patient or a new one."
"""

from __future__ import annotations

import dataclasses
from datetime import date

import structlog
from django.db import transaction

from apps.patients.models import Gender, Language, Patient, PatientSource
from apps.patients.repositories import find_by_phone, find_exact_match
from apps.pms.models import SyncDirection

logger = structlog.get_logger(__name__)


@dataclasses.dataclass
class IdentityLookupResult:
    status: str  # "not_found" | "matched" | "ambiguous"
    patient: Patient | None = None
    candidates: list[Patient] = dataclasses.field(default_factory=list)


def find_or_disambiguate(
    *,
    phone_number: str,
    first_name: str | None = None,
    date_of_birth: date | None = None,
) -> IdentityLookupResult:
    """
    Looks up patients by phone number and narrows to a single match using
    whatever additional identifying detail the caller has already given —
    this is exactly the data the Identity Verification Policy tells the
    agent to collect before it will discuss or modify a booking.
    """
    candidates = list(find_by_phone(phone_number))
    if not candidates:
        return IdentityLookupResult(status="not_found")
    if len(candidates) == 1:
        return IdentityLookupResult(status="matched", patient=candidates[0])

    narrowed = candidates
    if first_name:
        by_name = [
            p for p in narrowed if p.first_name.strip().lower() == first_name.strip().lower()
        ]
        if by_name:
            narrowed = by_name
    if date_of_birth:
        by_dob = [p for p in narrowed if p.date_of_birth == date_of_birth]
        if by_dob:
            narrowed = by_dob

    if len(narrowed) == 1:
        return IdentityLookupResult(status="matched", patient=narrowed[0])
    return IdentityLookupResult(status="ambiguous", candidates=narrowed)


def create_patient(
    *,
    phone_number: str,
    first_name: str,
    last_name: str = "",
    date_of_birth: date | None = None,
    gender: str = Gender.UNDISCLOSED,
    preferred_language: str = Language.ENGLISH,
    email: str = "",
    home_branch=None,
    source: str = PatientSource.VOICE_AI,
) -> tuple[Patient, bool]:
    """
    Idempotent create: if a patient with this exact identity already exists
    on this phone number, returns it instead of creating a duplicate (a
    patient hanging up mid-registration and calling back should never end
    up with two records). Returns `(patient, created)`.
    """
    from apps.pms.services import enqueue_sync

    with transaction.atomic():
        existing = find_exact_match(
            phone_number=phone_number,
            first_name=first_name,
            last_name=last_name,
            date_of_birth=date_of_birth,
        )
        if existing:
            return existing, False

        patient = Patient.objects.create(
            phone_number=phone_number,
            first_name=first_name,
            last_name=last_name,
            date_of_birth=date_of_birth,
            gender=gender,
            preferred_language=preferred_language,
            email=email,
            home_branch=home_branch,
            source=source,
        )
        enqueue_sync(patient, direction=SyncDirection.PUSH)
        logger.info("patient_created", patient_id=str(patient.id), source=source)
        return patient, True
