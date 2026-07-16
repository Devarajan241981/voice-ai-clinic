"""Abstract base models shared by every domain app.

Every concrete model in this project composes from `BaseModel` (UUID PK,
timestamps, soft delete) and, where concurrent mutation is a real risk,
`OptimisticLockMixin` (version-checked conditional updates). Row-level
locking for the "no double booking" invariant is handled separately at the
booking transaction boundary with `select_for_update()` — see
`apps.appointments.services.booking_service`.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class ConcurrentUpdateError(Exception):
    """Raised when an optimistic-locked row was modified since it was read."""


class SoftDeleteQuerySet(models.QuerySet):
    def alive(self) -> SoftDeleteQuerySet:
        return self.filter(is_deleted=False)

    def dead(self) -> SoftDeleteQuerySet:
        return self.filter(is_deleted=True)

    def delete(self) -> tuple[int, dict[str, int]]:
        """Bulk soft-delete — never physically removes rows."""
        now = timezone.now()
        count = self.update(is_deleted=True, deleted_at=now)
        return count, {self.model._meta.label: count}

    def hard_delete(self) -> tuple[int, dict[str, int]]:
        return super().delete()


class SoftDeleteManager(models.Manager):
    """Default manager: only ever returns non-deleted rows."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        return SoftDeleteQuerySet(self.model, using=self._db).alive()


class AllObjectsManager(models.Manager):
    """Escape hatch for admin / audit tooling that must see deleted rows."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        return SoftDeleteQuerySet(self.model, using=self._db)


class BaseModel(models.Model):
    """UUID primary key + created/updated timestamps + soft delete."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True
        get_latest_by = "created_at"

    def soft_delete(self, *, using: str | None = None) -> None:
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(using=using, update_fields=["is_deleted", "deleted_at", "updated_at"])

    def restore(self, *, using: str | None = None) -> None:
        self.is_deleted = False
        self.deleted_at = None
        self.save(using=using, update_fields=["is_deleted", "deleted_at", "updated_at"])


class OptimisticLockMixin(models.Model):
    """
    Adds a monotonically increasing `version` column and turns `save()` on
    existing rows into a conditional `UPDATE ... WHERE version = <loaded>`.

    If zero rows are affected, some other process mutated the row between
    our read and our write, and we raise `ConcurrentUpdateError` instead of
    silently clobbering their change. Callers (services layer) decide how to
    react — typically: reload, re-validate business rules, retry once.
    """

    version = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        abstract = True

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._loaded_version = self.version

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_version = instance.version
        return instance

    def save(self, *args, **kwargs) -> None:
        if self._state.adding:
            super().save(*args, **kwargs)
            self._loaded_version = self.version
            return

        update_fields = kwargs.pop("update_fields", None)
        force_insert = kwargs.pop("force_insert", False)
        force_update = kwargs.pop("force_update", False)
        using = kwargs.pop("using", None)

        skip = {"id", "version", "created_at"}
        field_names = update_fields or [
            f.name for f in self._meta.local_fields if f.name not in skip
        ]
        values = {name: getattr(self, name) for name in field_names}
        values["version"] = models.F("version") + 1

        with transaction.atomic(using=using):
            manager = (
                type(self).all_objects if hasattr(type(self), "all_objects") else type(self).objects
            )
            rows = manager.filter(pk=self.pk, version=self._loaded_version).update(**values)
            if rows == 0:
                raise ConcurrentUpdateError(
                    f"{type(self).__name__}({self.pk}) was modified by another "
                    f"process (expected version {self._loaded_version}); reload and retry."
                )
        self.refresh_from_db()
        self._loaded_version = self.version
        # Preserve Django's save() contract for callers that inspect these.
        del force_insert, force_update


class StaffRole(models.TextChoices):
    FRONT_DESK = "front_desk", "Front Desk"
    DOCTOR = "doctor", "Doctor"
    BRANCH_MANAGER = "branch_manager", "Branch Manager"
    ADMIN = "admin", "Administrator"


class StaffProfile(BaseModel):
    """
    RBAC profile for clinic staff who log into the ops/admin REST API
    (front-desk, branch managers, clinic admins). Patients never authenticate
    — they only ever reach the system through the voice channel, which
    authenticates at the webhook layer via Retell signature verification,
    not JWT.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile"
    )
    role = models.CharField(max_length=32, choices=StaffRole.choices, default=StaffRole.FRONT_DESK)
    branch = models.ForeignKey(
        "branches.Branch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_members",
        help_text="Home branch for front-desk/branch-manager roles. Null for admins.",
    )

    class Meta:
        db_table = "staff_profile"
        indexes = [models.Index(fields=["role"])]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.user.get_username()} ({self.role})"
