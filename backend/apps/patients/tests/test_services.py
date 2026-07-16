import datetime as dt

import pytest

from apps.patients import services
from tests.factories import PatientFactory

pytestmark = pytest.mark.django_db


def test_find_or_disambiguate_returns_not_found_for_unknown_number():
    result = services.find_or_disambiguate(phone_number="+919999999999")
    assert result.status == "not_found"


def test_find_or_disambiguate_matches_single_patient():
    patient = PatientFactory(phone_number="+919111111111")
    result = services.find_or_disambiguate(phone_number="+919111111111")
    assert result.status == "matched"
    assert result.patient.id == patient.id


def test_find_or_disambiguate_is_ambiguous_for_shared_household_number():
    PatientFactory(phone_number="+919222222222", first_name="Amit")
    PatientFactory(phone_number="+919222222222", first_name="Sunita")
    result = services.find_or_disambiguate(phone_number="+919222222222")
    assert result.status == "ambiguous"
    assert len(result.candidates) == 2


def test_find_or_disambiguate_narrows_by_first_name():
    PatientFactory(phone_number="+919333333333", first_name="Amit")
    sunita = PatientFactory(phone_number="+919333333333", first_name="Sunita")
    result = services.find_or_disambiguate(phone_number="+919333333333", first_name="Sunita")
    assert result.status == "matched"
    assert result.patient.id == sunita.id


def test_create_patient_is_idempotent_for_same_identity():
    patient1, created1 = services.create_patient(
        phone_number="+919444444444",
        first_name="Ravi",
        last_name="Kumar",
        date_of_birth=dt.date(1985, 5, 5),
    )
    patient2, created2 = services.create_patient(
        phone_number="+919444444444",
        first_name="Ravi",
        last_name="Kumar",
        date_of_birth=dt.date(1985, 5, 5),
    )
    assert created1 is True
    assert created2 is False
    assert patient1.id == patient2.id


def test_create_patient_enqueues_pms_sync():
    from apps.pms.models import PMSSync

    patient, _ = services.create_patient(
        phone_number="+919555555555", first_name="Meena", last_name="Iyer"
    )
    assert PMSSync.objects.filter(object_id=patient.id).exists()
