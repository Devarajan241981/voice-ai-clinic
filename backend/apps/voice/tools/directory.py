from __future__ import annotations

from django.db.models import Q

from apps.branches.models import Branch
from apps.doctors.repositories import get_doctor_branches, search_doctors
from apps.voice.services.presenters import branch_summary, doctor_summary
from apps.voice.services.responses import ok
from apps.voice.services.tool_logging import log_tool_call


@log_tool_call("search_branch")
def search_branch(*, call_session, query: str = "") -> dict:
    """Looks up clinic branches by name or city. With no query, returns all active branches."""
    queryset = Branch.objects.filter(is_active=True)
    if query:
        queryset = queryset.filter(Q(name__icontains=query) | Q(city__icontains=query))
    branches = list(queryset.order_by("name"))
    return ok({"branches": [branch_summary(b) for b in branches]})


@log_tool_call("search_doctor")
def search_doctor(
    *,
    call_session,
    name: str = "",
    department_slug: str = "",
    branch_slug: str = "",
    language: str = "",
    accepting_new_patients_only: bool = False,
) -> dict:
    """
    Looks up doctors by name, department, branch, or language spoken — use
    this for both "who treats X" and "does Dr. Y speak Hindi" style
    questions, per the Doctor Search Policy.
    """
    doctors = list(
        search_doctors(
            name=name or None,
            department_slug=department_slug or None,
            branch_slug=branch_slug or None,
            language=language or None,
            accepting_new_patients_only=accepting_new_patients_only,
        )
    )
    results = []
    for doctor in doctors:
        summary = doctor_summary(doctor)
        summary["branches"] = [branch_summary(b) for b in get_doctor_branches(doctor)]
        results.append(summary)
    return ok({"doctors": results})


__all__ = ["search_branch", "search_doctor"]
