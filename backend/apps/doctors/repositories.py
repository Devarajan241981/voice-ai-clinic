"""
Read-side query encapsulation for Doctor lookup.

Both the staff REST API (`apps.doctors.api.views`) and the voice tool layer
(`apps.voice.tools.search_doctor`) go through this module rather than
building ad-hoc querysets, so "how do we search for a doctor" has exactly
one implementation.
"""

from __future__ import annotations

from django.db.models import Q, QuerySet

from apps.doctors.models import Doctor


def search_doctors(
    *,
    name: str | None = None,
    department_slug: str | None = None,
    branch_slug: str | None = None,
    language: str | None = None,
    accepting_new_patients_only: bool = False,
) -> QuerySet[Doctor]:
    queryset = Doctor.objects.select_related("department").filter(is_active=True)

    if name:
        queryset = queryset.filter(Q(first_name__icontains=name) | Q(last_name__icontains=name))
    if department_slug:
        queryset = queryset.filter(department__slug=department_slug)
    if branch_slug:
        queryset = queryset.filter(availabilities__branch__slug=branch_slug).distinct()
    if language:
        queryset = queryset.filter(languages_spoken__contains=[language])
    if accepting_new_patients_only:
        queryset = queryset.filter(is_accepting_new_patients=True)

    return queryset.order_by("last_name", "first_name")


def get_doctor_branches(doctor: Doctor) -> QuerySet:
    from apps.branches.models import Branch

    return Branch.objects.filter(
        doctor_availabilities__doctor=doctor, doctor_availabilities__is_active=True
    ).distinct()
