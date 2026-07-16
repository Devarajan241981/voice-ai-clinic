"""Shared setup helpers for scenario `setup()` callbacks — thin wrappers over
`tests.factories` that also assign realistic weekly availability.

Every helper here sets `call_session.branch` to match the doctor's real
availability, mirroring production (where `call_session.branch` is
resolved from the DID the patient actually dialed) — `find_slots` defaults
to `call_session.branch` when no `branch_slug` is given, exactly like a
real call.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from apps.doctors.models import AvailabilityType, Weekday
from tests.factories import BranchFactory, DoctorAvailabilityFactory, DoctorFactory, PatientFactory


def make_clinic_context(
    call_session, *, department_languages: list[str] | None = None, second_branch: bool = False
) -> dict[str, Any]:
    branch = BranchFactory()
    doctor = DoctorFactory(languages_spoken=department_languages or ["en", "hi"])

    for weekday in (
        Weekday.MONDAY,
        Weekday.TUESDAY,
        Weekday.WEDNESDAY,
        Weekday.THURSDAY,
        Weekday.FRIDAY,
    ):
        DoctorAvailabilityFactory(
            doctor=doctor,
            branch=branch,
            availability_type=AvailabilityType.RECURRING,
            weekday=weekday,
            start_time=dt.time(9, 0),
            end_time=dt.time(13, 0),
        )

    call_session.branch = branch
    call_session.save(update_fields=["branch"])

    context: dict[str, Any] = {
        "branch_id": str(branch.id),
        "branch_slug": branch.slug,
        "doctor_id": str(doctor.id),
        "department_slug": doctor.department.slug,
    }

    if second_branch:
        other_branch = BranchFactory()
        DoctorAvailabilityFactory(
            doctor=doctor,
            branch=other_branch,
            availability_type=AvailabilityType.RECURRING,
            weekday=Weekday.WEDNESDAY,
            start_time=dt.time(14, 0),
            end_time=dt.time(18, 0),
        )
        context["other_branch_id"] = str(other_branch.id)
        context["other_branch_slug"] = other_branch.slug

    return context


def make_returning_patient(call_session, *, phone_number: str = "+919800000001") -> dict[str, Any]:
    patient = PatientFactory(phone_number=phone_number)
    call_session.from_number = phone_number
    call_session.save(update_fields=["from_number"])
    context = make_clinic_context(call_session)
    context["patient_id"] = str(patient.id)
    context["patient_phone"] = phone_number
    return context
