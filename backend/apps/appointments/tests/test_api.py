import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.common.models import StaffProfile, StaffRole
from apps.common.tokens import RoleClaimTokenObtainPairSerializer
from tests.factories import BranchFactory, DoctorFactory, PatientFactory

pytestmark = pytest.mark.django_db

User = get_user_model()


def _authenticated_client(role: str) -> APIClient:
    user = User.objects.create_user(username=f"staff_{role}", password="irrelevant-not-used")
    StaffProfile.objects.create(user=user, role=role)
    token = RoleClaimTokenObtainPairSerializer.get_token(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    return client


def test_unauthenticated_request_is_rejected():
    client = APIClient()
    response = client.get(reverse("appointment-list"))
    assert response.status_code == 401


def test_front_desk_can_book_an_appointment():
    client = _authenticated_client(StaffRole.FRONT_DESK)
    doctor = DoctorFactory()
    branch = BranchFactory()
    patient = PatientFactory()
    start = timezone.now() + dt.timedelta(days=2)

    response = client.post(
        reverse("appointment-book"),
        {
            "patient_id": str(patient.id),
            "doctor_id": str(doctor.id),
            "branch_id": str(branch.id),
            "start_time": start.isoformat(),
            "end_time": (start + dt.timedelta(minutes=15)).isoformat(),
            "reason_for_visit": "Front-desk walk-in",
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.data["status"] == "confirmed"


def test_double_booking_via_api_returns_409():
    client = _authenticated_client(StaffRole.FRONT_DESK)
    doctor = DoctorFactory()
    branch = BranchFactory()
    start = timezone.now() + dt.timedelta(days=2)
    payload = {
        "doctor_id": str(doctor.id),
        "branch_id": str(branch.id),
        "start_time": start.isoformat(),
        "end_time": (start + dt.timedelta(minutes=15)).isoformat(),
    }

    client.post(
        reverse("appointment-book"),
        {**payload, "patient_id": str(PatientFactory().id)},
        format="json",
    )
    response = client.post(
        reverse("appointment-book"),
        {**payload, "patient_id": str(PatientFactory().id)},
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "SLOT_UNAVAILABLE"


def test_branch_delete_requires_admin_role():
    branch = BranchFactory()
    front_desk_client = _authenticated_client(StaffRole.FRONT_DESK)
    response = front_desk_client.delete(reverse("branch-detail", args=[branch.id]))
    assert response.status_code == 403

    admin_client = _authenticated_client(StaffRole.ADMIN)
    response = admin_client.delete(reverse("branch-detail", args=[branch.id]))
    assert response.status_code == 204
