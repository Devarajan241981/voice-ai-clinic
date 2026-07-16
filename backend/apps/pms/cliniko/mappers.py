"""Pure functions translating between our domain models and Cliniko payloads.

Kept isolated from `services.py` so the mapping rules (what we send, what we
read back) can be unit-tested without any HTTP or database involvement.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apps.appointments.models import Appointment
    from apps.patients.models import Patient


def patient_to_cliniko_payload(patient: Patient) -> dict:
    payload: dict = {
        "first_name": patient.first_name,
        "last_name": patient.last_name or "-",
        "patient_phone_numbers": [{"phone_type": "Mobile", "number": patient.phone_number}],
    }
    if patient.date_of_birth:
        payload["date_of_birth"] = patient.date_of_birth.isoformat()
    if patient.email:
        payload["patient_email_addresses"] = [{"email": patient.email, "email_type": "Primary"}]
    return payload


def cliniko_patient_to_fields(remote: dict) -> dict:
    """Maps a Cliniko `/patients/{id}` response onto our `Patient` field names."""
    phones = remote.get("patient_phone_numbers") or []
    emails = remote.get("patient_email_addresses") or []
    return {
        "first_name": remote.get("first_name", ""),
        "last_name": remote.get("last_name", ""),
        "date_of_birth": remote.get("date_of_birth"),
        "phone_number": phones[0]["number"] if phones else "",
        "email": emails[0]["email"] if emails else "",
        "cliniko_patient_id": str(remote.get("id", "")),
    }


def appointment_to_cliniko_payload(
    appointment: Appointment,
    *,
    business_id: str,
    practitioner_id: str,
    appointment_type_id: str,
) -> dict:
    return {
        "business_id": business_id,
        "practitioner_id": practitioner_id,
        "appointment_type_id": appointment_type_id,
        "patient_id": appointment.patient.cliniko_patient_id,
        "starts_at": appointment.start_time.isoformat(),
        "ends_at": appointment.end_time.isoformat(),
        "notes": appointment.reason_for_visit,
    }
