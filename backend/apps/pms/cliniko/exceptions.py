class ClinikoError(Exception):
    """Base class for all Cliniko client failures."""


class ClinikoAuthenticationError(ClinikoError):
    """401 — API key rejected."""


class ClinikoRateLimitedError(ClinikoError):
    """429 — caller must back off. Carries the `retry_after` seconds if Cliniko sent one."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ClinikoNotFoundError(ClinikoError):
    """404 — remote record does not (or no longer) exists."""


class ClinikoValidationError(ClinikoError):
    """422 — Cliniko rejected the payload; carries their field-level errors."""

    def __init__(self, message: str, errors: dict | None = None) -> None:
        super().__init__(message)
        self.errors = errors or {}


class ClinikoServerError(ClinikoError):
    """5xx — transient upstream failure, safe to retry."""
