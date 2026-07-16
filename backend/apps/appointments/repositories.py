"""Read-side query encapsulation for Appointment lookups."""

from __future__ import annotations

import datetime as dt

from django.db.models import QuerySet

from apps.appointments.models import Appointment, AppointmentStatus


def active_appointments_for_doctor_between(
    doctor_id, window_start: dt.datetime, window_end: dt.datetime
) -> QuerySet[Appointment]:
    return Appointment.objects.filter(
        doctor_id=doctor_id,
        status__in=AppointmentStatus.active_statuses(),
        start_time__lt=window_end,
        end_time__gt=window_start,
    ).order_by("start_time")


def upcoming_for_patient(patient_id) -> QuerySet[Appointment]:
    from django.utils import timezone

    return (
        Appointment.objects.select_related("doctor", "branch")
        .filter(
            patient_id=patient_id,
            status__in=AppointmentStatus.active_statuses(),
            start_time__gte=timezone.now(),
        )
        .order_by("start_time")
    )


def most_recent_completed_for_patient(patient_id) -> Appointment | None:
    return (
        Appointment.objects.select_related("doctor", "branch")
        .filter(patient_id=patient_id, status=AppointmentStatus.COMPLETED)
        .order_by("-start_time")
        .first()
    )


def get_by_id_for_update(appointment_id) -> Appointment:
    """Row-locked fetch — always call inside `transaction.atomic()`."""
    return (
        Appointment.objects.select_for_update()
        .select_related("doctor", "patient", "branch")
        .get(pk=appointment_id)
    )
