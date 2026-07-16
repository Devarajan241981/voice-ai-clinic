from __future__ import annotations

from datetime import date

from django.db.models import QuerySet

from apps.patients.models import Patient


def find_by_phone(phone_number: str) -> QuerySet[Patient]:
    """
    All patients registered against a phone number. May return more than
    one row — households commonly share a single contact number — callers
    (voice tools, front desk) disambiguate by name/DOB from there.
    """
    return Patient.objects.filter(phone_number=phone_number).order_by("first_name", "last_name")


def find_exact_match(
    *, phone_number: str, first_name: str, last_name: str, date_of_birth: date | None
) -> Patient | None:
    """Used by `create_patient` to avoid creating an exact duplicate record."""
    return Patient.objects.filter(
        phone_number=phone_number,
        first_name__iexact=first_name,
        last_name__iexact=last_name or "",
        date_of_birth=date_of_birth,
    ).first()


def search(query: str) -> QuerySet[Patient]:
    from django.db.models import Q

    return Patient.objects.filter(
        Q(first_name__icontains=query)
        | Q(last_name__icontains=query)
        | Q(phone_number__icontains=query)
        | Q(email__icontains=query)
    ).order_by("first_name", "last_name")
