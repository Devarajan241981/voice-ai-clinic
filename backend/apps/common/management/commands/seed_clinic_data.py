"""
Seeds reference/demo data for Apollo Hospitals — two Hyderabad branches,
real clinical departments, and a small realistic roster of doctors with
weekly availability templates.

Idempotent: safe to re-run — every row is created with `get_or_create`
keyed on a natural unique field, so running this twice never duplicates
data.

NOTE: branch addresses/phone numbers below are illustrative placeholders
in the clinic's real locality (Jubilee Hills / HITEC City, Hyderabad) —
replace them with the clinic's verified registration details, Retell DID
numbers, and Cliniko business IDs before going to production. See
docs/PMS_SETUP.md.
"""

from __future__ import annotations

import datetime as dt

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.branches.models import Branch, Department
from apps.doctors.models import AvailabilityType, Doctor, DoctorAvailability, Weekday

_BRANCHES = [
    {
        "name": "Apollo Hospitals Jubilee Hills",
        "code": "JBH",
        "address_line1": "Road No. 72, Jubilee Hills",
        "city": "Hyderabad",
        "state": "Telangana",
        "postal_code": "500033",
        "phone_number": "+914023607777",
        "retell_phone_number": "+914000000001",
    },
    {
        "name": "Apollo Hospitals HITEC City",
        "code": "HTC",
        "address_line1": "Survey No. 1, HITEC City",
        "city": "Hyderabad",
        "state": "Telangana",
        "postal_code": "500081",
        "phone_number": "+914049607777",
        "retell_phone_number": "+914000000002",
    },
]

_DEPARTMENTS = [
    "Cardiology",
    "Orthopaedics",
    "Dermatology",
    "ENT",
    "General Medicine",
    "Pediatrics",
    "Gynaecology & Obstetrics",
    "Dentistry",
    "Ophthalmology",
    "Gastroenterology",
]

# Tuple shape: (first_name, last_name, department, designation, qualifications,
# years_exp, languages, [(branch_code, weekday, start_time, end_time), ...])
_DOCTORS = [
    (
        "Ramesh",
        "Rao",
        "Cardiology",
        "Senior Consultant Cardiologist",
        "MBBS, MD, DM (Cardiology)",
        18,
        ["en", "hi", "te"],
        [
            ("JBH", Weekday.MONDAY, "09:00", "13:00"),
            ("JBH", Weekday.WEDNESDAY, "09:00", "13:00"),
            ("HTC", Weekday.FRIDAY, "14:00", "18:00"),
        ],
    ),
    (
        "Anjali",
        "Mehta",
        "Cardiology",
        "Consultant Cardiologist",
        "MBBS, MD, DNB (Cardiology)",
        9,
        ["en", "hi"],
        [("HTC", Weekday.TUESDAY, "10:00", "14:00"), ("HTC", Weekday.THURSDAY, "10:00", "14:00")],
    ),
    (
        "Suresh",
        "Reddy",
        "Orthopaedics",
        "Senior Consultant Orthopaedic Surgeon",
        "MBBS, MS (Orthopaedics)",
        20,
        ["en", "te"],
        [("JBH", Weekday.MONDAY, "14:00", "18:00"), ("JBH", Weekday.THURSDAY, "14:00", "18:00")],
    ),
    (
        "Priya",
        "Nair",
        "Dermatology",
        "Consultant Dermatologist",
        "MBBS, MD (Dermatology)",
        7,
        ["en", "hi"],
        [("JBH", Weekday.TUESDAY, "09:00", "13:00"), ("HTC", Weekday.SATURDAY, "09:00", "13:00")],
    ),
    (
        "Kiran",
        "Kumar",
        "ENT",
        "Consultant ENT Surgeon",
        "MBBS, MS (ENT)",
        11,
        ["en", "te", "hi"],
        [("HTC", Weekday.MONDAY, "09:00", "13:00"), ("HTC", Weekday.WEDNESDAY, "09:00", "13:00")],
    ),
    (
        "Neha",
        "Sharma",
        "General Medicine",
        "Consultant Physician",
        "MBBS, MD (General Medicine)",
        8,
        ["en", "hi"],
        [
            ("JBH", Weekday.MONDAY, "09:00", "17:00"),
            ("JBH", Weekday.TUESDAY, "09:00", "17:00"),
            ("JBH", Weekday.WEDNESDAY, "09:00", "17:00"),
        ],
    ),
    (
        "Arjun",
        "Iyer",
        "Pediatrics",
        "Senior Consultant Pediatrician",
        "MBBS, MD (Pediatrics)",
        15,
        ["en", "te"],
        [("HTC", Weekday.MONDAY, "10:00", "14:00"), ("HTC", Weekday.FRIDAY, "10:00", "14:00")],
    ),
    (
        "Deepa",
        "Krishnan",
        "Gynaecology & Obstetrics",
        "Senior Consultant Gynaecologist",
        "MBBS, MS (Obstetrics & Gynaecology)",
        16,
        ["en", "hi", "te"],
        [("JBH", Weekday.TUESDAY, "14:00", "18:00"), ("JBH", Weekday.FRIDAY, "14:00", "18:00")],
    ),
    (
        "Vikram",
        "Singh",
        "Dentistry",
        "Consultant Dental Surgeon",
        "BDS, MDS",
        6,
        ["en", "hi"],
        [("HTC", Weekday.WEDNESDAY, "10:00", "14:00"), ("HTC", Weekday.SATURDAY, "10:00", "14:00")],
    ),
    (
        "Lakshmi",
        "Venkat",
        "Ophthalmology",
        "Consultant Ophthalmologist",
        "MBBS, MS (Ophthalmology)",
        10,
        ["en", "te"],
        [("JBH", Weekday.THURSDAY, "09:00", "13:00")],
    ),
    (
        "Rahul",
        "Bose",
        "Gastroenterology",
        "Consultant Gastroenterologist",
        "MBBS, MD, DM (Gastroenterology)",
        12,
        ["en", "hi"],
        [("HTC", Weekday.TUESDAY, "14:00", "18:00"), ("HTC", Weekday.THURSDAY, "14:00", "18:00")],
    ),
]


class Command(BaseCommand):
    help = "Seeds Apollo Hospitals reference data: branches, departments, doctors, availability."

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        branches_by_code = self._seed_branches()
        self._seed_departments()
        self._seed_doctors(branches_by_code)
        self.stdout.write(self.style.SUCCESS("Clinic reference data seeded successfully."))

    def _seed_branches(self) -> dict[str, Branch]:
        branches = {}
        for data in _BRANCHES:
            branch, created = Branch.objects.get_or_create(code=data["code"], defaults=data)
            branches[data["code"]] = branch
            self._log(created, "Branch", branch.name)
        return branches

    def _seed_departments(self) -> None:
        for name in _DEPARTMENTS:
            department, created = Department.objects.get_or_create(name=name)
            self._log(created, "Department", department.name)

    def _seed_doctors(self, branches_by_code: dict[str, Branch]) -> None:
        for (
            first_name,
            last_name,
            department_name,
            designation,
            qualifications,
            years_exp,
            languages,
            schedule,
        ) in _DOCTORS:
            department = Department.objects.get(name=department_name)
            registration_number = (
                f"TS-MED-{first_name[:2].upper()}{last_name[:2].upper()}-{years_exp:02d}"
            )
            doctor, created = Doctor.objects.get_or_create(
                registration_number=registration_number,
                defaults={
                    "first_name": first_name,
                    "last_name": last_name,
                    "department": department,
                    "designation": designation,
                    "qualifications": qualifications,
                    "years_of_experience": years_exp,
                    "languages_spoken": languages,
                    "consultation_duration_minutes": 15,
                    # Orthopaedics needs room/equipment turnover time between
                    # patients; other departments book back-to-back.
                    "buffer_minutes": 10 if department_name == "Orthopaedics" else 0,
                },
            )
            self._log(created, "Doctor", doctor.full_name)

            for branch_code, weekday, start_str, end_str in schedule:
                branch = branches_by_code[branch_code]
                _, created = DoctorAvailability.objects.get_or_create(
                    doctor=doctor,
                    branch=branch,
                    availability_type=AvailabilityType.RECURRING,
                    weekday=weekday,
                    start_time=dt.time.fromisoformat(start_str),
                    end_time=dt.time.fromisoformat(end_str),
                )
                weekday_label = Weekday(weekday).label
                self._log(
                    created,
                    "Availability",
                    f"{doctor.full_name} @ {branch.code} {weekday_label} {start_str}-{end_str}",
                )

    def _log(self, created: bool, kind: str, label: str) -> None:
        verb = "Created" if created else "Already exists"
        self.stdout.write(f"  [{verb}] {kind}: {label}")
