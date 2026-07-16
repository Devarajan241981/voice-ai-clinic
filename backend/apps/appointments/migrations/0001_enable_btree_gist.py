from django.contrib.postgres.operations import BtreeGistExtension
from django.db import migrations


class Migration(migrations.Migration):
    """
    Enables the `btree_gist` Postgres extension, required by the
    `ExclusionConstraint` on `Appointment` that prevents any overlapping
    active appointments for the same doctor at the database level.

    `btree_gist` is a "trusted" extension since PostgreSQL 13, so the
    application's own database role (the owner of POSTGRES_DB) can install
    it without superuser privileges.
    """

    initial = True

    dependencies: list[tuple[str, str]] = []

    operations = [
        BtreeGistExtension(),
    ]
