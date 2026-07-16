import datetime as dt

import pytest
from django.utils import timezone

from apps.appointments.models import Appointment, AppointmentStatus
from apps.audit.models import ToolExecutionLog
from apps.call_sessions.models import CallbackReason
from apps.doctors.models import AvailabilityType, Weekday
from apps.voice.tools import (
    book_appointment,
    cancel_appointment,
    create_patient,
    find_slots,
    get_previous_visit,
    log_callback,
    reschedule_appointment,
    resume_call,
    search_branch,
    search_doctor,
    search_patient,
    sync_to_pms,
)
from tests.factories import DoctorAvailabilityFactory, PatientFactory

pytestmark = pytest.mark.django_db


def _call_kwargs(**overrides):
    base = {"idempotency_key": "", "retell_invocation_id": "test-invocation"}
    base.update(overrides)
    return base


def test_search_patient_not_found_logs_execution(call_session):
    response = search_patient(
        call_session=call_session, phone_number="+919000000099", **_call_kwargs()
    )
    assert response["success"] is True
    assert response["data"]["status"] == "not_found"
    assert ToolExecutionLog.objects.filter(
        call_session=call_session, tool_name="search_patient"
    ).exists()


def test_search_patient_matched_links_call_session(call_session):
    patient = PatientFactory(phone_number="+919000000100")
    response = search_patient(
        call_session=call_session, phone_number="+919000000100", **_call_kwargs()
    )
    assert response["data"]["status"] == "matched"
    call_session.refresh_from_db()
    assert call_session.patient_id == patient.id


def test_create_patient_tool_creates_and_links(call_session):
    response = create_patient(
        call_session=call_session,
        phone_number="+919000000101",
        first_name="Kavya",
        last_name="Rao",
        **_call_kwargs(),
    )
    assert response["success"] is True
    assert response["data"]["created"] is True
    call_session.refresh_from_db()
    assert call_session.patient is not None


def test_get_previous_visit_no_history(call_session, patient):
    response = get_previous_visit(
        call_session=call_session, patient_id=str(patient.id), **_call_kwargs()
    )
    assert response["data"]["has_previous_visit"] is False


def test_find_slots_by_doctor_id(call_session, doctor, branch):
    DoctorAvailabilityFactory(
        doctor=doctor,
        branch=branch,
        availability_type=AvailabilityType.RECURRING,
        weekday=Weekday.MONDAY,
        start_time=dt.time(9, 0),
        end_time=dt.time(11, 0),
    )
    call_session.branch = branch
    call_session.save(update_fields=["branch"])

    response = find_slots(
        call_session=call_session,
        time_phrase="next week",
        doctor_id=str(doctor.id),
        **_call_kwargs(),
    )
    assert response["success"] is True
    assert isinstance(response["data"]["slots"], list)


def test_find_slots_requires_doctor_or_department(call_session):
    response = find_slots(call_session=call_session, time_phrase="tomorrow", **_call_kwargs())
    assert response["success"] is False
    assert response["error"]["code"] == "VALIDATION_FAILED"


def test_book_reschedule_cancel_appointment_flow(call_session, doctor, branch, patient):
    start = timezone.now() + dt.timedelta(days=3)
    book_response = book_appointment(
        call_session=call_session,
        patient_id=str(patient.id),
        doctor_id=str(doctor.id),
        branch_id=str(branch.id),
        start_time=start.isoformat(),
        reason_for_visit="Checkup",
        **_call_kwargs(),
    )
    assert book_response["success"] is True
    appointment_id = book_response["data"]["appointment_id"]
    assert Appointment.objects.get(pk=appointment_id).status == AppointmentStatus.CONFIRMED

    new_start = start + dt.timedelta(days=1)
    reschedule_response = reschedule_appointment(
        call_session=call_session,
        appointment_id=appointment_id,
        new_start_time=new_start.isoformat(),
        **_call_kwargs(),
    )
    assert reschedule_response["success"] is True
    new_appointment_id = reschedule_response["data"]["appointment_id"]
    assert new_appointment_id != appointment_id

    cancel_response = cancel_appointment(
        call_session=call_session,
        appointment_id=new_appointment_id,
        reason="patient changed mind",
        **_call_kwargs(),
    )
    assert cancel_response["success"] is True
    assert cancel_response["data"]["status"] == AppointmentStatus.CANCELLED


def test_search_branch_returns_active_branches(call_session, branch):
    response = search_branch(call_session=call_session, **_call_kwargs())
    assert response["success"] is True
    codes = [b["branch_id"] for b in response["data"]["branches"]]
    assert str(branch.id) in codes


def test_search_doctor_filters_by_department(call_session, doctor, department):
    response = search_doctor(
        call_session=call_session, department_slug=department.slug, **_call_kwargs()
    )
    assert response["success"] is True
    assert any(d["doctor_id"] == str(doctor.id) for d in response["data"]["doctors"])


def test_log_callback_tool(call_session):
    response = log_callback(
        call_session=call_session,
        reason=CallbackReason.PATIENT_REQUESTED_LATER,
        notes="call after 5pm",
        **_call_kwargs(),
    )
    assert response["success"] is True
    assert response["data"]["status"] == "pending"


def test_log_callback_rejects_unknown_reason(call_session):
    response = log_callback(call_session=call_session, reason="not_a_real_reason", **_call_kwargs())
    assert response["success"] is False


def test_resume_call_when_no_dropped_call_exists(call_session):
    response = resume_call(call_session=call_session, **_call_kwargs())
    assert response["data"]["resumed"] is False


def test_sync_to_pms_tool_enqueues_job(call_session, patient):
    response = sync_to_pms(
        call_session=call_session,
        entity_type="patient",
        object_id=str(patient.id),
        **_call_kwargs(),
    )
    assert response["success"] is True
    assert "sync_job_id" in response["data"]


def test_sync_to_pms_rejects_unknown_entity_type(call_session, patient):
    response = sync_to_pms(
        call_session=call_session, entity_type="doctor", object_id=str(patient.id), **_call_kwargs()
    )
    assert response["success"] is False
