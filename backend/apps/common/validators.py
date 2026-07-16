from __future__ import annotations

import re

from django.core.exceptions import ValidationError
from django.utils import timezone

E164_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


def validate_e164_phone_number(value: str) -> None:
    """Reject anything that isn't a valid E.164 phone number (e.g. +919812345678)."""
    if not value or not E164_PATTERN.match(value):
        raise ValidationError(
            "%(value)s is not a valid phone number. Use E.164 format, e.g. +919812345678.",
            params={"value": value},
            code="invalid_phone_number",
        )


def validate_future_datetime(value) -> None:
    if value <= timezone.now():
        raise ValidationError(
            "%(value)s must be in the future.",
            params={"value": value},
            code="not_future",
        )


def validate_not_blank(value: str) -> None:
    if not value or not value.strip():
        raise ValidationError("This field cannot be blank or whitespace only.", code="blank")
