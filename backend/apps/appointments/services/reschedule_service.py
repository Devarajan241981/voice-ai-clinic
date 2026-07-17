"""
Rescheduling never mutates a booked slot's time in place. Instead it:

  1. Cancels the original `Appointment` (status=RESCHEDULED, distinct from
     CANCELLED so reporting can tell "patient changed their mind" apart
     from "patient moved to a different time").
  2. Books a brand new `Appointment` via `booking_service.book_appointment`
     — reusing every one of its safety guarantees (row lock, overlap
     re-check, ExclusionConstraint backstop) instead of duplicating them.
  3. Links the two rows via `rescheduled_from` so the full lineage of a
     booking survives across any number of reschedules.

This keeps `AppointmentHistory` an honest, append-only record: nobody can
look at an appointment's row and see a start_time that silently changed
under them mid-conversation.
"""

from __future__ import annotations

import datetime as dt

import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.appointments.models import (
    Appointment,
    AppointmentHistory,
    AppointmentHistoryAction,
    AppointmentStatus,
    PerformedByType,
)
from apps.appointments.services.booking_service import book_appointment
from apps.common.exceptions import ValidationFailed
from apps.common.models import ConcurrentUpdateError

logger = structlog.get_logger(__name__)


def reschedule_appointment(
    *,
    appointment: Appointment,
    new_start_time: dt.datetime,
    new_end_time: dt.datetime,
    reason: str = "",
    call_session=None,
    performed_by_type: str = PerformedByType.VOICE_AI,
    performed_by_identifier: str = "",
) -> Appointment:
    if not appointment.is_active:
        raise ValidationFailed(
            f"Appointment is {appointment.status} and cannot be rescheduled.",
            details={"appointment_id": str(appointment.id)},
        )
    if new_start_time <= timezone.now():
        raise ValidationFailed("Cannot reschedule to a time in the past.")

    # Based on notice given on the *original* appointment being moved, not
    # the new time — a fee (if any) is about disrupting the doctor's
    # existing schedule at short notice, not about the new slot chosen.
    hours_notice = (appointment.start_time - timezone.now()).total_seconds() / 3600
    fee_applies = hours_notice < settings.CLINIC_RESCHEDULE_NOTICE_HOURS

    with transaction.atomic():
        new_appointment = book_appointment(
            patient=appointment.patient,
            doctor=appointment.doctor,
            branch=appointment.branch,
            start_time=new_start_time,
            end_time=new_end_time,
            reason_for_visit=appointment.reason_for_visit,
            is_follow_up=appointment.is_follow_up,
            booking_channel=appointment.booking_channel,
            call_session=call_session or appointment.call_session,
            performed_by_type=performed_by_type,
            performed_by_identifier=performed_by_identifier,
        )
        new_appointment.rescheduled_from = appointment
        new_appointment.save(update_fields=["rescheduled_from"])

        previous_status = appointment.status
        previous_start = appointment.start_time
        appointment.status = AppointmentStatus.RESCHEDULED
        try:
            appointment.save(update_fields=["status"])
        except ConcurrentUpdateError:
            logger.warning(
                "reschedule_source_appointment_modified_concurrently",
                appointment_id=str(appointment.id),
            )
            appointment.refresh_from_db()
            appointment.status = AppointmentStatus.RESCHEDULED
            appointment.save(update_fields=["status"])

        AppointmentHistory.objects.create(
            appointment=appointment,
            action=AppointmentHistoryAction.RESCHEDULED,
            changes={
                "status": {"from": previous_status, "to": AppointmentStatus.RESCHEDULED},
                "start_time": {
                    "from": previous_start.isoformat(),
                    "to": new_start_time.isoformat(),
                },
                "rescheduled_to": str(new_appointment.id),
                "is_late_reschedule": fee_applies,
            },
            performed_by_type=performed_by_type,
            performed_by_identifier=performed_by_identifier,
            call_session=call_session,
            reason=reason,
        )

    logger.info(
        "appointment_rescheduled",
        old_appointment_id=str(appointment.id),
        new_appointment_id=str(new_appointment.id),
        is_late_reschedule=fee_applies,
    )

    # Transient (not persisted) — lets the voice tool layer know whether to
    # mention a fee, without a fee ever being invented when it doesn't apply.
    new_appointment.fee_applies = fee_applies
    new_appointment.fee_amount = settings.CLINIC_LATE_CHANGE_FEE_AMOUNT if fee_applies else None
    new_appointment.notice_hours = round(hours_notice, 2)
    return new_appointment
