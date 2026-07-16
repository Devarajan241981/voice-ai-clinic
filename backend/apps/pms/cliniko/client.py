"""
Thin, typed HTTP client for the Cliniko Practice Management System API v1.

Reference: https://developer.cliniko.com/api

Notes for whoever wires up the live sandbox:
  * Auth is HTTP Basic with the Cliniko API key as the username and an
    empty password.
  * Cliniko REQUIRES a descriptive `User-Agent` header identifying the
    integration and a contact address, or it will reject every request.
  * The API is region-sharded — the hostname is `api.{shard}.cliniko.com`
    (e.g. `api.au4.cliniko.com`), not a single global host.
  * Collections are HAL-ish: `{"<resource>": [...], "total_entries": N,
    "_links": {"self": {...}, "next": {"href": "..."}}}`.
  * This client covers the endpoints this project actually calls
    (patients, individual_appointments, practitioners, businesses,
    appointment_types, available_times). Field names below match Cliniko's
    documented schema as of this writing — re-verify against a live trial
    account before pointing this at production, since the schema is
    versioned externally and can change.

Every method retries transient failures (429s honoring `Retry-After`, and
5xx) with exponential backoff via `tenacity`, and raises a typed exception
from `apps.pms.cliniko.exceptions` on anything else so callers never have to
guess what an httpx `HTTPStatusError` meant.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    wait_random_exponential,
)

from apps.pms.cliniko.exceptions import (
    ClinikoAuthenticationError,
    ClinikoError,
    ClinikoNotFoundError,
    ClinikoRateLimitedError,
    ClinikoServerError,
    ClinikoValidationError,
)

logger = structlog.get_logger(__name__)

_RETRYABLE = (ClinikoRateLimitedError, ClinikoServerError, httpx.TransportError)


class ClinikoClient:
    def __init__(
        self,
        *,
        api_key: str,
        shard: str,
        user_agent: str,
        base_url: str | None = None,
        timeout_seconds: float = 10.0,
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise ClinikoError("CLINIKO_API_KEY is not configured.")

        self._base_url = base_url or f"https://api.{shard}.cliniko.com/v1"
        self._max_retries = max_retries
        self._client = httpx.Client(
            base_url=self._base_url,
            auth=(api_key, ""),
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            timeout=httpx.Timeout(timeout_seconds),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )

    def __enter__(self) -> ClinikoClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    # ---- core request/retry machinery ----------------------------------

    def _raise_for_response(self, response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        if response.status_code == 401:
            raise ClinikoAuthenticationError("Cliniko rejected the API key.")
        if response.status_code == 404:
            raise ClinikoNotFoundError(f"Cliniko resource not found: {response.request.url}")
        if response.status_code == 422:
            body = self._safe_json(response)
            raise ClinikoValidationError("Cliniko rejected the payload.", errors=body)
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            raise ClinikoRateLimitedError(
                "Cliniko rate limit hit.", retry_after=float(retry_after) if retry_after else None
            )
        if response.status_code >= 500:
            raise ClinikoServerError(f"Cliniko server error {response.status_code}.")
        raise ClinikoError(
            f"Unexpected Cliniko response {response.status_code}: {response.text[:500]}"
        )

    @staticmethod
    def _safe_json(response: httpx.Response) -> dict:
        try:
            return response.json()
        except ValueError:
            return {}

    def _request(self, method: str, path: str, **kwargs: Any) -> dict:
        @retry(
            reraise=True,
            stop=stop_after_attempt(self._max_retries),
            wait=wait_exponential(multiplier=0.5, min=0.5, max=8)
            + wait_random_exponential(multiplier=0.1, max=1),
            retry=retry_if_exception_type(_RETRYABLE),
        )
        def _do_request() -> dict:
            logger.debug("cliniko_request", method=method, path=path)
            response = self._client.request(method, path, **kwargs)
            self._raise_for_response(response)
            return self._safe_json(response)

        try:
            return _do_request()
        except _RETRYABLE:
            logger.error("cliniko_request_failed_after_retries", method=method, path=path)
            raise

    def _paginate(self, path: str, resource_key: str, params: dict | None = None) -> Iterator[dict]:
        next_path: str | None = path
        next_params: dict | None = params
        while next_path:
            body = self._request("GET", next_path, params=next_params)
            yield from body.get(resource_key, [])
            next_link = body.get("_links", {}).get("next", {}).get("href")
            next_path = next_link
            next_params = None  # the `next` href already carries pagination query params

    # ---- Patients --------------------------------------------------------

    def list_patients(self, *, q: str | None = None, page_size: int = 50) -> Iterator[dict]:
        params: dict[str, Any] = {"per_page": page_size}
        if q:
            params["q[]"] = q
        yield from self._paginate("/patients", "patients", params=params)

    def get_patient(self, patient_id: str) -> dict:
        return self._request("GET", f"/patients/{patient_id}")

    def create_patient(self, payload: dict) -> dict:
        return self._request("POST", "/patients", json=payload)

    def update_patient(self, patient_id: str, payload: dict) -> dict:
        return self._request("PATCH", f"/patients/{patient_id}", json=payload)

    # ---- Reference data --------------------------------------------------

    def list_businesses(self) -> Iterator[dict]:
        yield from self._paginate("/businesses", "businesses")

    def list_practitioners(self, *, business_id: str | None = None) -> Iterator[dict]:
        params = {"business_id": business_id} if business_id else None
        yield from self._paginate("/practitioners", "practitioners", params=params)

    def list_appointment_types(self) -> Iterator[dict]:
        yield from self._paginate("/appointment_types", "appointment_types")

    # ---- Availability ------------------------------------------------------

    def get_available_times(
        self,
        *,
        business_id: str,
        practitioner_id: str,
        appointment_type_id: str,
        from_date: str,
        to_date: str,
    ) -> list[dict]:
        """`from_date`/`to_date` are ISO date strings (YYYY-MM-DD)."""
        path = (
            f"/businesses/{business_id}/practitioners/{practitioner_id}"
            f"/appointment_types/{appointment_type_id}/available_times"
        )
        body = self._request("GET", path, params={"from": from_date, "to": to_date})
        return body.get("available_times", [])

    # ---- Appointments ------------------------------------------------------

    def create_appointment(self, payload: dict) -> dict:
        return self._request("POST", "/individual_appointments", json=payload)

    def get_appointment(self, appointment_id: str) -> dict:
        return self._request("GET", f"/individual_appointments/{appointment_id}")

    def update_appointment(self, appointment_id: str, payload: dict) -> dict:
        return self._request("PATCH", f"/individual_appointments/{appointment_id}", json=payload)

    def cancel_appointment(self, appointment_id: str, *, cancellation_reason: str) -> dict:
        return self._request(
            "PATCH",
            f"/individual_appointments/{appointment_id}/cancel",
            json={"cancellation_reason": cancellation_reason},
        )
