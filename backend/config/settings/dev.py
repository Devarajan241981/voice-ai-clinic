"""Local development settings."""

from .base import *  # noqa: F403

DEBUG = True

INSTALLED_APPS += [  # noqa: F405
    "django_extensions",
]

# Human-readable console logs locally; JSON everywhere else (prod, staging,
# and inside Docker where logs are scraped by the log aggregator).
LOGGING["handlers"]["console"]["formatter"] = "plain"  # noqa: F405

# Verbose SQL logging is opt-in via LOG_LEVEL=DEBUG in .env, not hardcoded here.
