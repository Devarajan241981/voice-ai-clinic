"""Shared factory_boy factories used across every app's test suite."""

from __future__ import annotations

import datetime as dt

import factory
from factory.django import DjangoModelFactory

from apps.branches.models import Branch, Department
from apps.call_sessions.models import CallSession
from apps.doctors.models import AvailabilityType, Doctor, DoctorAvailability, Weekday
from apps.patients.models import Patient


class DepartmentFactory(DjangoModelFactory):
    class Meta:
        model = Department
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Test Department {n}")


class BranchFactory(DjangoModelFactory):
    class Meta:
        model = Branch
        django_get_or_create = ("code",)

    name = factory.Sequence(lambda n: f"Apollo Test Branch {n}")
    code = factory.Sequence(lambda n: f"TB{n}")
    address_line1 = "123 Test Road"
    city = "Hyderabad"
    state = "Telangana"
    postal_code = "500001"
    phone_number = factory.Sequence(lambda n: f"+9140000{n:05d}")
    retell_phone_number = factory.Sequence(lambda n: f"+9140011{n:05d}")


class DoctorFactory(DjangoModelFactory):
    class Meta:
        model = Doctor

    first_name = "Test"
    last_name = factory.Sequence(lambda n: f"Doctor{n}")
    department = factory.SubFactory(DepartmentFactory)
    registration_number = factory.Sequence(lambda n: f"TS-TEST-{n:05d}")
    designation = "Consultant"
    qualifications = "MBBS, MD"
    years_of_experience = 10
    languages_spoken = ["en", "hi"]
    consultation_duration_minutes = 15
    is_accepting_new_patients = True
    is_active = True


class DoctorAvailabilityFactory(DjangoModelFactory):
    class Meta:
        model = DoctorAvailability

    doctor = factory.SubFactory(DoctorFactory)
    branch = factory.SubFactory(BranchFactory)
    availability_type = AvailabilityType.RECURRING
    weekday = Weekday.MONDAY
    start_time = dt.time(9, 0)
    end_time = dt.time(13, 0)
    is_active = True


class PatientFactory(DjangoModelFactory):
    class Meta:
        model = Patient

    first_name = "Test"
    last_name = factory.Sequence(lambda n: f"Patient{n}")
    phone_number = factory.Sequence(lambda n: f"+9198765{n:05d}")
    date_of_birth = dt.date(1990, 1, 1)
    preferred_language = "en"


class CallSessionFactory(DjangoModelFactory):
    class Meta:
        model = CallSession

    retell_call_id = factory.Sequence(lambda n: f"call_test_{n}")
    from_number = factory.Sequence(lambda n: f"+9198765{n:05d}")
    to_number = "+914000000001"
    branch = factory.SubFactory(BranchFactory)
