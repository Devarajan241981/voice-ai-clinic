"""
Booking is the single highest-risk write path in this system: two callers
(two phone calls, or a phone call racing a front-desk click) must never be
able to book the same doctor for overlapping times.

Defense in depth, in the order it actually executes:

  1. `transaction.atomic()` wraps the whole operation.
  2. `select_for_update()` on the doctor's `Doctor` row inside that
     transaction serializes concurrent booking attempts for the SAME
     doctor — a second transaction trying to book that doctor blocks at
     the database until the first commits or rolls back.
  3. Inside the lock, we re-check for overlapping active appointments
     (`repositories.active_appointments_for_doctor_between`) — this catches
     a slot that was free when `find_slots` ran but got taken by another
     transaction that committed in between.
  4. Even if all of the above were somehow bypassed (a bug, a raw SQL
     write, a PMS-import race), the `ExclusionConstraint` on `Appointment`
     (see apps.appointments.models) makes an overlapping active row for the
     same doctor impossible at the database level — `IntegrityError` is the
     backstop of last resort, which we translate into `DoubleBookingError`.
"""

from __future__ import annotations

import datetime as dt

import structlog
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.appointments.models import (
    Appointment,
    AppointmentHistory,
    AppointmentHistoryAction,
    AppointmentStatus,
    BookingChannel,
    PerformedByType,
)
from apps.appointments.repositories import active_appointments_for_doctor_between
from apps.common.exceptions import DoubleBookingError, SlotUnavailableError, ValidationFailed
from apps.doctors.models import Doctor
from apps.pms.models import SyncDirection
from apps.pms.services import enqueue_sync

logger = structlog.get_logger(__name__)


def book_appointment(
    *,
    patient,
    doctor: Doctor,
    branch,
    start_time: dt.datetime,
    end_time: dt.datetime,
    reason_for_visit: str = "",
    is_follow_up: bool = False,
    booking_channel: str = BookingChannel.VOICE_AI,
    call_session=None,
    idempotency_key: str | None = None,
    performed_by_type: str = PerformedByType.VOICE_AI,
    performed_by_identifier: str = "",
) -> Appointment:
    if start_time >= end_time:
        raise ValidationFailed("start_time must be before end_time.")
    if start_time <= timezone.now():
        raise ValidationFailed("Cannot book an appointment in the past.")

    if idempotency_key:
        existing = Appointment.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            logger.info("book_appointment_idempotent_replay", idempotency_key=idempotency_key)
            return existing

    try:
        with transaction.atomic():
            # Locks the doctor row so a second concurrent booking attempt
            # for this same doctor cannot proceed past this point until we
            # commit or roll back — this is what actually prevents the race,
            # not just the constraints below.
            locked_doctor = Doctor.objects.select_for_update().get(pk=doctor.pk)

            # Buffer-aware: a slot that merely doesn't *overlap* another
            # appointment can still violate this doctor's required gap
            # (locked_doctor.buffer_minutes) — widen the conflict check by
            # that buffer on both sides, same rule slot_finder used to
            # surface this slot as a candidate in the first place.
            buffer = dt.timedelta(minutes=locked_doctor.buffer_minutes)
            conflicts = active_appointments_for_doctor_between(
                doctor.pk, start_time - buffer, end_time + buffer
            )
            if conflicts.exists():
                raise SlotUnavailableError(
                    "That slot was just taken. Please choose another time.",
                    details={"doctor_id": str(doctor.pk)},
                )

            appointment = Appointment.objects.create(
                patient=patient,
                doctor=doctor,
                branch=branch,
                call_session=call_session,
                start_time=start_time,
                end_time=end_time,
                status=AppointmentStatus.CONFIRMED,
                reason_for_visit=reason_for_visit,
                is_follow_up=is_follow_up,
                booking_channel=booking_channel,
                idempotency_key=idempotency_key,
            )
            AppointmentHistory.objects.create(
                appointment=appointment,
                action=AppointmentHistoryAction.CREATED,
                changes={
                    "status": {"from": None, "to": AppointmentStatus.CONFIRMED},
                    "start_time": {"from": None, "to": start_time.isoformat()},
                },
                performed_by_type=performed_by_type,
                performed_by_identifier=performed_by_identifier,
                call_session=call_session,
            )
            enqueue_sync(appointment, direction=SyncDirection.PUSH)
    except IntegrityError as exc:
        # Backstop: the ExclusionConstraint / partial unique index caught an
        # overlap our application-level check somehow missed.
        logger.error(
            "double_booking_prevented_by_db_constraint", doctor_id=str(doctor.pk), exc_info=exc
        )
        raise DoubleBookingError(
            "This doctor already has an appointment at that time.",
            details={"doctor_id": str(doctor.pk)},
        ) from exc

    logger.info(
        "appointment_booked",
        appointment_id=str(appointment.id),
        doctor_id=str(doctor.pk),
        start_time=start_time.isoformat(),
    )
    return appointment
