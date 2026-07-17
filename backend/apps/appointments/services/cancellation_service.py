from __future__ import annotations

import structlog
from django.db import transaction
from django.utils import timezone

from apps.appointments.models import (
    Appointment,
    AppointmentHistory,
    AppointmentHistoryAction,
    AppointmentStatus,
    CancelledByType,
    PerformedByType,
)
from apps.common.exceptions import CancellationNotAllowedError

logger = structlog.get_logger(__name__)


def cancel_appointment(
    *,
    appointment: Appointment,
    reason: str = "",
    cancelled_by: str = CancelledByType.PATIENT,
    call_session=None,
    performed_by_type: str = PerformedByType.VOICE_AI,
    performed_by_identifier: str = "",
) -> Appointment:
    if not appointment.is_active:
        raise CancellationNotAllowedError(
            f"Appointment is already {appointment.status} and cannot be cancelled.",
            details={"appointment_id": str(appointment.id)},
        )
    if appointment.start_time <= timezone.now():
        raise CancellationNotAllowedError(
            "This appointment's time has already passed; ask the front desk to mark it "
            "completed or no-show instead of cancelling it.",
            details={"appointment_id": str(appointment.id)},
        )

    from django.conf import settings

    hours_notice = (appointment.start_time - timezone.now()).total_seconds() / 3600
    is_late_cancellation = hours_notice < settings.CLINIC_CANCELLATION_NOTICE_HOURS

    with transaction.atomic():
        previous_status = appointment.status
        appointment.status = AppointmentStatus.CANCELLED
        appointment.cancelled_at = timezone.now()
        appointment.cancellation_reason = reason
        appointment.cancelled_by = cancelled_by
        appointment.save(
            update_fields=["status", "cancelled_at", "cancellation_reason", "cancelled_by"]
        )

        AppointmentHistory.objects.create(
            appointment=appointment,
            action=AppointmentHistoryAction.CANCELLED,
            changes={
                "status": {"from": previous_status, "to": AppointmentStatus.CANCELLED},
                "is_late_cancellation": is_late_cancellation,
                "notice_hours": round(hours_notice, 2),
            },
            performed_by_type=performed_by_type,
            performed_by_identifier=performed_by_identifier,
            call_session=call_session,
            reason=reason,
        )

    logger.info(
        "appointment_cancelled",
        appointment_id=str(appointment.id),
        is_late_cancellation=is_late_cancellation,
    )

    # Transient (not persisted) — lets the voice tool layer know whether to
    # mention a fee, without a fee ever being invented when it doesn't apply.
    appointment.fee_applies = is_late_cancellation
    appointment.fee_amount = (
        settings.CLINIC_LATE_CHANGE_FEE_AMOUNT if is_late_cancellation else None
    )
    appointment.notice_hours = round(hours_notice, 2)
    return appointment
