import pytest

from apps.common.models import ConcurrentUpdateError
from tests.factories import BranchFactory

pytestmark = pytest.mark.django_db


def test_soft_delete_excludes_from_default_manager():
    from apps.branches.models import Branch

    branch = BranchFactory()
    branch.soft_delete()

    assert not Branch.objects.filter(pk=branch.pk).exists()
    assert Branch.all_objects.filter(pk=branch.pk).exists()
    assert Branch.all_objects.get(pk=branch.pk).is_deleted is True


def test_restore_brings_row_back():
    from apps.branches.models import Branch

    branch = BranchFactory()
    branch.soft_delete()
    branch.restore()

    assert Branch.objects.filter(pk=branch.pk).exists()


def test_optimistic_lock_detects_concurrent_modification():
    from apps.appointments.models import Appointment

    branch = BranchFactory()
    from tests.factories import DoctorFactory, PatientFactory

    doctor = DoctorFactory()
    patient = PatientFactory()

    import datetime as dt

    from django.utils import timezone

    start = timezone.now() + dt.timedelta(days=1)
    appointment = Appointment.objects.create(
        patient=patient,
        doctor=doctor,
        branch=branch,
        start_time=start,
        end_time=start + dt.timedelta(minutes=15),
    )

    # Simulate two in-memory copies of the same row, as two concurrent
    # requests would each hold.
    copy_a = Appointment.objects.get(pk=appointment.pk)
    copy_b = Appointment.objects.get(pk=appointment.pk)

    copy_a.notes = "updated by A"
    copy_a.save(update_fields=["notes"])

    copy_b.notes = "updated by B"
    with pytest.raises(ConcurrentUpdateError):
        copy_b.save(update_fields=["notes"])
