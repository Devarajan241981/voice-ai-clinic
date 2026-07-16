"""
HMAC verification for inbound Retell webhooks/function-call requests.

Retell signs every request to your webhook/custom-function URLs with an
HMAC-SHA256 digest of the raw request body, sent in the `X-Retell-Signature`
header, keyed with the webhook signing secret shown in your Retell
dashboard. Verify this on every request before trusting the payload — this
is the only thing standing between the public internet and this system's
booking tools.

(Re-check this against the current Retell API reference before go-live —
webhook signing schemes are versioned by the provider and this was written
from the documented v1 convention, not a live-tested integration.)
"""

from __future__ import annotations

import hashlib
import hmac

SIGNATURE_HEADER = "X-Retell-Signature"


def compute_signature(payload: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_signature(*, payload: bytes, signature_header: str | None, secret: str) -> bool:
    if not secret:
        # Only reachable in local dev, where RETELL_WEBHOOK_SIGNING_SECRET is
        # intentionally left blank. `config.settings.prod` refuses to boot at
        # all if DEBUG is left on, and ops docs require the real secret to be
        # set before a deployment is pointed at a live Retell agent.
        return True
    if not signature_header:
        return False
    expected = compute_signature(payload, secret)
    return hmac.compare_digest(expected, signature_header)
