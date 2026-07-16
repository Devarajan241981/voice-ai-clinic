"""Small Postgres function wrappers used only for constraint definitions."""

from django.contrib.postgres.fields import DateTimeRangeField
from django.db.models import Func


class TsTzRange(Func):
    """Wraps two `timestamptz` columns as a Postgres `tstzrange(...)`.

    Used exclusively by `Appointment`'s `ExclusionConstraint` — see
    apps/appointments/models.py — to enforce "no overlapping appointments
    for the same doctor" at the database level, independent of application
    code.
    """

    function = "TSTZRANGE"
    output_field = DateTimeRangeField()
