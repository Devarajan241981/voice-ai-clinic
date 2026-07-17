"""
Compact, LLM-friendly JSON shapes for the twelve tool responses.

Deliberately NOT the same shape as the staff-facing DRF serializers in
`apps.patients.serializers` etc. — those describe a full record for a
human looking at a dashboard; these describe just enough for the agent to
say something correct and useful out loud without flooding its context
window with fields it will never mention.
"""

from __future__ import annotations

from apps.appointments.models import Appointment
from apps.branches.models import Branch
from apps.doctors.models import Doctor
from apps.patients.models import Patient


def patient_summary(patient: Patient) -> dict:
    return {
        "patient_id": str(patient.id),
        "full_name": patient.full_name,
        "phone_number": patient.phone_number,
        "date_of_birth": patient.date_of_birth.isoformat() if patient.date_of_birth else None,
        "preferred_language": patient.preferred_language,
    }


def doctor_summary(doctor: Doctor) -> dict:
    return {
        "doctor_id": str(doctor.id),
        "full_name": doctor.full_name,
        "department": doctor.department.name,
        "designation": doctor.designation,
        "languages_spoken": doctor.languages_spoken,
        "is_accepting_new_patients": doctor.is_accepting_new_patients,
    }


def branch_summary(branch: Branch) -> dict:
    return {
        "branch_id": str(branch.id),
        "name": branch.name,
        "code": branch.code,
        "address": ", ".join(
            part
            for part in [branch.address_line1, branch.address_line2, branch.city, branch.state]
            if part
        ),
        "phone_number": branch.phone_number,
        "opening_time": branch.opening_time.isoformat(timespec="minutes"),
        "closing_time": branch.closing_time.isoformat(timespec="minutes"),
        "operates_on_weekends": branch.operates_on_weekends,
    }


def appointment_summary(appointment: Appointment) -> dict:
    return {
        "appointment_id": str(appointment.id),
        "patient_id": str(appointment.patient_id),
        "doctor_id": str(appointment.doctor_id),
        "doctor_name": appointment.doctor.full_name,
        "branch_id": str(appointment.branch_id),
        "branch_name": appointment.branch.name,
        "start_time": appointment.start_time.isoformat(),
        "end_time": appointment.end_time.isoformat(),
        "status": appointment.status,
        "reason_for_visit": appointment.reason_for_visit,
        # Only set (non-default) on cancel/reschedule, by
        # cancellation_service / reschedule_service — a fresh booking never
        # has a fee to mention. Mention `fee_amount` to the caller only when
        # `fee_applies` is true; never state a fee otherwise.
        "fee_applies": getattr(appointment, "fee_applies", False),
        "fee_amount": getattr(appointment, "fee_amount", None),
    }
