import json

import pytest
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.call_sessions.models import CallSession, CallStatus
from apps.voice.services.retell_signature import SIGNATURE_HEADER, compute_signature

pytestmark = pytest.mark.django_db

_SECRET = "test-signing-secret"


def _post_signed(client: APIClient, url: str, body: dict):
    payload = json.dumps(body).encode("utf-8")
    signature = compute_signature(payload, _SECRET)
    return client.generic(
        "POST",
        url,
        data=payload,
        content_type="application/json",
        **{f"HTTP_{SIGNATURE_HEADER.upper().replace('-', '_')}": signature},
    )


@override_settings(RETELL_WEBHOOK_SIGNING_SECRET=_SECRET)
def test_tool_webhook_rejects_bad_signature(branch):
    client = APIClient()
    url = reverse("voice-tool-webhook", kwargs={"tool_name": "search_branch"})
    response = client.post(
        url,
        data=json.dumps(
            {
                "call": {
                    "call_id": "call_1",
                    "from_number": "+919000000001",
                    "to_number": branch.retell_phone_number,
                },
                "args": {},
            }
        ),
        content_type="application/json",
        HTTP_X_RETELL_SIGNATURE="not-the-right-signature",
    )
    assert response.status_code == 403


@override_settings(RETELL_WEBHOOK_SIGNING_SECRET=_SECRET)
def test_tool_webhook_dispatches_to_registered_tool(branch):
    client = APIClient()
    url = reverse("voice-tool-webhook", kwargs={"tool_name": "search_branch"})
    body = {
        "call": {
            "call_id": "call_2",
            "from_number": "+919000000002",
            "to_number": branch.retell_phone_number,
        },
        "args": {},
    }
    response = _post_signed(client, url, body)
    assert response.status_code == 200
    assert response.data["success"] is True
    assert CallSession.objects.filter(retell_call_id="call_2").exists()


@override_settings(RETELL_WEBHOOK_SIGNING_SECRET=_SECRET)
def test_tool_webhook_unknown_tool_returns_404(branch):
    client = APIClient()
    url = reverse("voice-tool-webhook", kwargs={"tool_name": "not_a_real_tool"})
    body = {
        "call": {
            "call_id": "call_3",
            "from_number": "+919000000003",
            "to_number": branch.retell_phone_number,
        },
        "args": {},
    }
    response = _post_signed(client, url, body)
    assert response.status_code == 404


@override_settings(RETELL_WEBHOOK_SIGNING_SECRET=_SECRET)
def test_call_lifecycle_started_then_ended(branch):
    client = APIClient()
    url = reverse("voice-call-events-webhook")

    started_body = {
        "event": "call_started",
        "call": {
            "call_id": "call_4",
            "from_number": "+919000000004",
            "to_number": branch.retell_phone_number,
        },
    }
    response = _post_signed(client, url, started_body)
    assert response.status_code == 200
    assert CallSession.objects.get(retell_call_id="call_4").status == CallStatus.IN_PROGRESS

    ended_body = {
        "event": "call_ended",
        "call": {
            "call_id": "call_4",
            "disconnection_reason": "user_hangup",
            "transcript_object": [{"role": "agent", "content": "Hello"}],
        },
    }
    response = _post_signed(client, url, ended_body)
    assert response.status_code == 200
    call_session = CallSession.objects.get(retell_call_id="call_4")
    assert call_session.status == CallStatus.COMPLETED
    assert call_session.was_dropped is False


@override_settings(RETELL_WEBHOOK_SIGNING_SECRET=_SECRET)
def test_call_lifecycle_marks_abnormal_disconnect_as_dropped(branch):
    client = APIClient()
    url = reverse("voice-call-events-webhook")
    _post_signed(
        client,
        url,
        {
            "event": "call_started",
            "call": {
                "call_id": "call_5",
                "from_number": "+919000000005",
                "to_number": branch.retell_phone_number,
            },
        },
    )
    _post_signed(
        client,
        url,
        {
            "event": "call_ended",
            "call": {"call_id": "call_5", "disconnection_reason": "dial_failed"},
        },
    )
    call_session = CallSession.objects.get(retell_call_id="call_5")
    assert call_session.status == CallStatus.DROPPED
    assert call_session.was_dropped is True
