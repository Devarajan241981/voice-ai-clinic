"""Settings for the pytest suite — fast, hermetic, no external network calls."""

from .base import *  # noqa: F403

DEBUG = False
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}

# Tests exercise the Redis-backed conversation state store through fakeredis
# (see backend/tests/conftest.py) rather than a live Redis instance.
CALL_STATE_REDIS_URL = "redis://localhost:6379/15"

RETELL_WEBHOOK_SIGNING_SECRET = "test-signing-secret"  # noqa: S105
CLINIKO_SYNC_ENABLED = False

LOGGING["root"]["level"] = "WARNING"  # noqa: F405
