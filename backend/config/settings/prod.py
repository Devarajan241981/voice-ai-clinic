"""Production settings.

Fails loudly (raises at import time) if security-critical env vars are left
at insecure defaults, rather than silently booting an insecure server.
"""

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.redis import RedisIntegration

from .base import *  # noqa: F403
from .base import ALLOWED_HOSTS, DEBUG, SECRET_KEY, SENTRY_DSN, env

if DEBUG:
    raise RuntimeError("DJANGO_DEBUG must be false in production")

_PLACEHOLDER_SECRET_KEY = (
    "change-me-to-a-random-50-char-string"  # noqa: S105 - marker, not a credential
)
if SECRET_KEY == _PLACEHOLDER_SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be overridden in production")

if not ALLOWED_HOSTS or ALLOWED_HOSTS == ["localhost", "127.0.0.1"]:
    raise RuntimeError("DJANGO_ALLOWED_HOSTS must be set explicitly in production")

# ---- Transport security ----
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# ---- Sentry ----
if SENTRY_DSN:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration(), CeleryIntegration(), RedisIntegration()],
        traces_sample_rate=env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.1),
        profiles_sample_rate=env.float("SENTRY_PROFILES_SAMPLE_RATE", default=0.1),
        send_default_pii=False,
        environment="production",
    )
