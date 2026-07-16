"""
Registers the recurring Celery Beat jobs this project depends on, using
`django_celery_beat`'s DatabaseScheduler (configured in
`config.settings.base.CELERY_BEAT_SCHEDULER`) so schedules are adjustable
from the Django admin at runtime without a redeploy.

Idempotent — safe to re-run on every deploy (`get_or_create` throughout).
"""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django_celery_beat.models import IntervalSchedule, PeriodicTask


class Command(BaseCommand):
    help = "Registers recurring Celery Beat tasks (PMS sync sweep, etc.)."

    def handle(self, *args, **options) -> None:
        every_minute, _ = IntervalSchedule.objects.get_or_create(
            every=1, period=IntervalSchedule.MINUTES
        )
        _, created = PeriodicTask.objects.get_or_create(
            name="pms-sync-sweep",
            defaults={
                "interval": every_minute,
                "task": "apps.pms.tasks.process_pending_sync_jobs",
            },
        )
        verb = "Created" if created else "Already exists"
        self.stdout.write(
            self.style.SUCCESS(f"[{verb}] periodic task: pms-sync-sweep (every 1 minute)")
        )
