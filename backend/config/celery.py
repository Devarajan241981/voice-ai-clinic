import os

from celery import Celery
from celery.signals import setup_logging

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("voice_ai_clinic")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


@setup_logging.connect
def _configure_celery_logging(**kwargs) -> None:
    """Defer to Django's LOGGING config instead of Celery's default setup."""
    import logging.config

    from django.conf import settings

    logging.config.dictConfig(settings.LOGGING)


app.conf.task_routes = {
    "apps.pms.tasks.*": {"queue": "pms_sync"},
    "apps.call_sessions.tasks.*": {"queue": "call_sessions"},
    "apps.voice.tasks.*": {"queue": "voice"},
}
