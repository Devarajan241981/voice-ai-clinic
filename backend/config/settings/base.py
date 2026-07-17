"""
Base Django settings shared by every environment.

Environment-specific overrides live in `dev.py`, `prod.py`, and `test.py`.
Nothing environment-specific (DEBUG, ALLOWED_HOSTS, SSL, etc.) should be
hardcoded here — it must come from `env()` so behaviour is controlled purely
by `.env` / process environment variables.
"""

from datetime import timedelta
from pathlib import Path

import environ

# `backend/` — the Django project root.
BASE_DIR = Path(__file__).resolve().parent.parent.parent
# Repository root, one level above `backend/`, where `.env` lives.
ROOT_DIR = BASE_DIR.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    CLINIKO_SYNC_ENABLED=(bool, False),
    CELERY_TASK_ALWAYS_EAGER=(bool, False),
)
environ.Env.read_env(str(ROOT_DIR / ".env"))

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])

# -----------------------------------------------------------------------------
# Applications
# -----------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt",
    "corsheaders",
    "django_filters",
    "django_celery_beat",
    "django_structlog",
]

LOCAL_APPS = [
    "apps.common",
    "apps.branches",
    "apps.doctors",
    "apps.patients",
    "apps.appointments",
    "apps.call_sessions",
    "apps.pms",
    "apps.audit",
    "apps.voice",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_structlog.middlewares.RequestMiddleware",
    "apps.audit.middleware.AuditLogMiddleware",
    "apps.common.middleware.RequestIDMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# -----------------------------------------------------------------------------
# Database — PostgreSQL via psycopg3, connection pooling enabled.
# -----------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB"),
        "USER": env("POSTGRES_USER"),
        "PASSWORD": env("POSTGRES_PASSWORD"),
        "HOST": env("POSTGRES_HOST"),
        "PORT": env("POSTGRES_PORT", default="5432"),
        # Django's native psycopg3 connection pool manages connection
        # lifecycle itself and is incompatible with CONN_MAX_AGE-style
        # persistent connections, so this must stay 0 while pooling is on.
        "CONN_MAX_AGE": 0,
        "OPTIONS": {
            "pool": {
                "min_size": env.int("DATABASE_POOL_MIN_SIZE", default=2),
                "max_size": env.int("DATABASE_POOL_MAX_SIZE", default=10),
                "timeout": 30,
            },
        },
        "ATOMIC_REQUESTS": False,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# -----------------------------------------------------------------------------
# Auth / password validation
# -----------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# -----------------------------------------------------------------------------
# Internationalization
# -----------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = env("DJANGO_TIME_ZONE", default="Asia/Kolkata")
USE_I18N = True
USE_TZ = True

# -----------------------------------------------------------------------------
# Static files
# -----------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# -----------------------------------------------------------------------------
# Redis — cache, session state, celery broker/result backend each get their
# own logical DB so a flush of one namespace never touches another.
# -----------------------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")


def _redis_url_with_db(db: int) -> str:
    base = REDIS_URL.rsplit("/", 1)[0]
    return f"{base}/{db}"


CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": _redis_url_with_db(env.int("REDIS_CACHE_DB", default=0)),
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SOCKET_CONNECT_TIMEOUT": 5,
            "SOCKET_TIMEOUT": 5,
            "CONNECTION_POOL_KWARGS": {"max_connections": 50},
        },
        "KEY_PREFIX": "voice_ai_clinic",
    }
}

# Conversation / call session state also lives in Redis (fast, TTL-bound,
# ephemeral) — see apps.call_sessions.state_store. Sessions themselves use
# the cache-backed session engine so process restarts don't wipe active
# admin sessions.
SESSION_ENGINE = "django.contrib.sessions.backends.cache"
SESSION_CACHE_ALIAS = "default"

CALL_STATE_REDIS_DB = env.int("REDIS_SESSION_DB", default=1)
CALL_STATE_REDIS_URL = _redis_url_with_db(CALL_STATE_REDIS_DB)
CALL_STATE_TTL_SECONDS = env.int("CALL_STATE_TTL_SECONDS", default=3600)

# -----------------------------------------------------------------------------
# Celery
# -----------------------------------------------------------------------------
CELERY_BROKER_URL = _redis_url_with_db(env.int("REDIS_CELERY_BROKER_DB", default=2))
CELERY_RESULT_BACKEND = _redis_url_with_db(env.int("REDIS_CELERY_RESULT_DB", default=3))
CELERY_TASK_ALWAYS_EAGER = env("CELERY_TASK_ALWAYS_EAGER")
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 120
CELERY_TASK_SOFT_TIME_LIMIT = 90
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_WORKER_MAX_TASKS_PER_CHILD = 200
CELERY_TASK_DEFAULT_RETRY_DELAY = 5
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"

# -----------------------------------------------------------------------------
# Django REST Framework / JWT
# -----------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_RENDERER_CLASSES": ("rest_framework.renderers.JSONRenderer",),
    "DEFAULT_PARSER_CLASSES": ("rest_framework.parsers.JSONParser",),
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_THROTTLE_CLASSES": ("rest_framework.throttling.ScopedRateThrottle",),
    "DEFAULT_THROTTLE_RATES": {
        "tool-call": f"{env.int('RATELIMIT_TOOL_CALLS_PER_MINUTE', default=120)}/min",
        "webhook": f"{env.int('RATELIMIT_WEBHOOK_CALLS_PER_MINUTE', default=300)}/min",
        "auth": f"{env.int('RATELIMIT_AUTH_ATTEMPTS_PER_MINUTE', default=10)}/min",
    },
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "rest_framework.schemas.coreapi.AutoSchema",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=env.int("JWT_ACCESS_TOKEN_LIFETIME_MINUTES", default=15)
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_TOKEN_LIFETIME_DAYS", default=7)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# -----------------------------------------------------------------------------
# CORS
# -----------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])

# -----------------------------------------------------------------------------
# Retell AI
# -----------------------------------------------------------------------------
RETELL_API_KEY = env("RETELL_API_KEY", default="")
RETELL_API_BASE_URL = env("RETELL_API_BASE_URL", default="https://api.retellai.com")
RETELL_WEBHOOK_SIGNING_SECRET = env("RETELL_WEBHOOK_SIGNING_SECRET", default="")
RETELL_AGENT_ID_ENGLISH = env("RETELL_AGENT_ID_ENGLISH", default="")
RETELL_AGENT_ID_MULTILINGUAL = env("RETELL_AGENT_ID_MULTILINGUAL", default="")
RETELL_LLM_ID = env("RETELL_LLM_ID", default="")
RETELL_TOOL_WEBHOOK_BASE_URL = env("RETELL_TOOL_WEBHOOK_BASE_URL", default="")
RETELL_HTTP_TIMEOUT_SECONDS = env.float("RETELL_HTTP_TIMEOUT_SECONDS", default=8.0)
RETELL_HTTP_MAX_RETRIES = env.int("RETELL_HTTP_MAX_RETRIES", default=3)

BRANCH_PHONE_NUMBERS = {
    "jubilee_hills": env("RETELL_PHONE_NUMBER_BRANCH_JUBILEE_HILLS", default=""),
    "hitec_city": env("RETELL_PHONE_NUMBER_BRANCH_HITEC_CITY", default=""),
}

# -----------------------------------------------------------------------------
# Cliniko PMS
# -----------------------------------------------------------------------------
CLINIKO_API_KEY = env("CLINIKO_API_KEY", default="")
CLINIKO_SHARD = env("CLINIKO_SHARD", default="au4")
CLINIKO_API_BASE_URL = env("CLINIKO_API_BASE_URL", default="https://api.cliniko.com/v1")
CLINIKO_SYNC_ENABLED = env("CLINIKO_SYNC_ENABLED")
CLINIKO_WEBHOOK_SIGNING_SECRET = env("CLINIKO_WEBHOOK_SIGNING_SECRET", default="")
CLINIKO_HTTP_TIMEOUT_SECONDS = env.float("CLINIKO_HTTP_TIMEOUT_SECONDS", default=10.0)
CLINIKO_HTTP_MAX_RETRIES = env.int("CLINIKO_HTTP_MAX_RETRIES", default=3)
CLINIKO_USER_AGENT = "VoiceAIClinic (jaichandra.kumar@seaedu.ac.in)"

CLINIKO_BUSINESS_IDS = {
    "jubilee_hills": env("CLINIKO_BUSINESS_ID_JUBILEE_HILLS", default=""),
    "hitec_city": env("CLINIKO_BUSINESS_ID_HITEC_CITY", default=""),
}

# -----------------------------------------------------------------------------
# Idempotency
# -----------------------------------------------------------------------------
IDEMPOTENCY_KEY_TTL_SECONDS = env.int("IDEMPOTENCY_KEY_TTL_SECONDS", default=86400)

# Shared secret for server-to-server calls that must never be reachable by an
# external client even with a valid staff JWT (e.g. Celery-triggered internal
# reconciliation endpoints).
INTERNAL_SERVICE_KEY = env("INTERNAL_SERVICE_KEY", default="")

# -----------------------------------------------------------------------------
# Observability
# -----------------------------------------------------------------------------
SENTRY_DSN = env("SENTRY_DSN", default="")
LOG_LEVEL = env("LOG_LEVEL", default="INFO")

import structlog  # noqa: E402

_STRUCTLOG_SHARED_PROCESSORS = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.filter_by_level,
    structlog.stdlib.add_logger_name,
    structlog.stdlib.add_log_level,
    structlog.stdlib.PositionalArgumentsFormatter(),
    structlog.processors.TimeStamper(fmt="iso"),
    structlog.processors.StackInfoRenderer(),
    structlog.processors.format_exc_info,
    structlog.processors.UnicodeDecoder(),
]

structlog.configure(
    processors=[
        *_STRUCTLOG_SHARED_PROCESSORS,
        structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": structlog.stdlib.ProcessorFormatter,
            "processors": [
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.JSONRenderer(),
            ],
            "foreign_pre_chain": _STRUCTLOG_SHARED_PROCESSORS,
        },
        "plain": {
            "()": structlog.stdlib.ProcessorFormatter,
            "processors": [
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.dev.ConsoleRenderer(),
            ],
            "foreign_pre_chain": _STRUCTLOG_SHARED_PROCESSORS,
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": LOG_LEVEL,
    },
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "django_structlog": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "apps": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "celery": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}

DJANGO_STRUCTLOG_CELERY_ENABLED = True

# -----------------------------------------------------------------------------
# Clinic domain configuration (real clinic: Apollo Hospitals, two branches)
# -----------------------------------------------------------------------------
CLINIC_NAME = "Apollo Hospitals"
CLINIC_DEFAULT_TIMEZONE = "Asia/Kolkata"
CLINIC_APPOINTMENT_SLOT_MINUTES = env.int("CLINIC_APPOINTMENT_SLOT_MINUTES", default=15)
CLINIC_BOOKING_LOOKAHEAD_DAYS = env.int("CLINIC_BOOKING_LOOKAHEAD_DAYS", default=45)
CLINIC_MIN_BOOKING_NOTICE_MINUTES = env.int("CLINIC_MIN_BOOKING_NOTICE_MINUTES", default=60)
CLINIC_CANCELLATION_NOTICE_HOURS = env.int("CLINIC_CANCELLATION_NOTICE_HOURS", default=2)
CLINIC_RESCHEDULE_NOTICE_HOURS = env.int("CLINIC_RESCHEDULE_NOTICE_HOURS", default=4)
# INR — the clinic's actual currency (Apollo Hospitals, Hyderabad). Only
# relevant when a cancellation/reschedule falls inside the notice window
# above; see apps.appointments.services.{cancellation,reschedule}_service.
CLINIC_LATE_CHANGE_FEE_AMOUNT = env.float("CLINIC_LATE_CHANGE_FEE_AMOUNT", default=200.0)
