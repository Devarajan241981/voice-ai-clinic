import datetime as dt

import pytest
from django.utils import timezone

from apps.call_sessions import services
from apps.call_sessions.models import CallbackReason, CallStatus
from tests.factories import CallSessionFactory

pytestmark = pytest.mark.django_db


def test_start_call_session_is_idempotent_on_retell_call_id(branch):
    first = services.start_call_session(
        retell_call_id="call_abc", from_number="+919000000001", to_number=branch.retell_phone_number
    )
    second = services.start_call_session(
        retell_call_id="call_abc", from_number="+919000000001", to_number=branch.retell_phone_number
    )
    assert first.id == second.id


def test_find_resumable_dropped_call_finds_recent_drop():
    dropped = CallSessionFactory(
        from_number="+919000000002",
        status=CallStatus.DROPPED,
        was_dropped=True,
        ended_at=timezone.now() - dt.timedelta(minutes=5),
    )
    found = services.find_resumable_dropped_call("+919000000002")
    assert found.id == dropped.id


def test_find_resumable_dropped_call_ignores_old_drops():
    CallSessionFactory(
        from_number="+919000000003",
        status=CallStatus.DROPPED,
        was_dropped=True,
        ended_at=timezone.now() - dt.timedelta(minutes=60),
    )
    assert services.find_resumable_dropped_call("+919000000003") is None


def test_find_resumable_dropped_call_ignores_already_resumed_calls():
    dropped = CallSessionFactory(
        from_number="+919000000004",
        status=CallStatus.DROPPED,
        was_dropped=True,
        ended_at=timezone.now() - dt.timedelta(minutes=5),
    )
    CallSessionFactory(resumed_from=dropped)
    assert services.find_resumable_dropped_call("+919000000004") is None


def test_link_resumed_call_restores_state(fake_redis_client):
    dropped = CallSessionFactory(status=CallStatus.DROPPED, was_dropped=True)
    from apps.call_sessions.state_store import checkpoint_to_db

    checkpoint_to_db(str(dropped.id), {"intent": "book_appointment"})

    new_call = CallSessionFactory()
    restored = services.link_resumed_call(new_call_session=new_call, dropped_call_session=dropped)

    new_call.refresh_from_db()
    assert new_call.resumed_from_id == dropped.id
    assert restored == {"intent": "book_appointment"}


def test_log_callback_creates_pending_request(call_session):
    callback = services.log_callback(
        phone_number="+919000000005",
        reason=CallbackReason.DROPPED_CALL_INCOMPLETE,
        originating_call_session=call_session,
    )
    assert callback.status == "pending"
    assert callback.originating_call_session_id == call_session.id
