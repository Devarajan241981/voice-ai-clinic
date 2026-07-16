from __future__ import annotations

from django.shortcuts import get_object_or_404

from apps.appointments.models import Appointment
from apps.common.exceptions import ValidationFailed
from apps.patients.models import Patient
from apps.pms.services import enqueue_sync
from apps.pms.tasks import sync_record_to_pms
from apps.voice.services.responses import ok
from apps.voice.services.tool_logging import log_tool_call

_ENTITY_MODELS = {"patient": Patient, "appointment": Appointment}


@log_tool_call("sync_to_pms")
def sync_to_pms(*, call_session, entity_type: str, object_id: str) -> dict:
    """
    Explicitly (re-)queues a patient or appointment record for sync to
    Cliniko. Booking/cancellation/reschedule already enqueue this
    automatically — this tool exists for the rare case where the agent (or
    a recovery flow) needs to force a re-sync, e.g. after `resume_call`
    restores a booking that may not have synced before the drop.
    """
    model = _ENTITY_MODELS.get(entity_type)
    if model is None:
        raise ValidationFailed(
            f"'{entity_type}' is not syncable; expected one of {list(_ENTITY_MODELS)}."
        )

    instance = get_object_or_404(model, pk=object_id)
    sync_job = enqueue_sync(instance)
    sync_record_to_pms.delay(str(sync_job.id))
    return ok({"sync_job_id": str(sync_job.id), "status": sync_job.status})


__all__ = ["sync_to_pms"]
