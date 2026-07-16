import pytest

from apps.call_sessions.state_store import ConversationStateStore, checkpoint_to_db, restore_from_db

pytestmark = pytest.mark.django_db


def test_set_get_roundtrip(fake_redis_client):
    store = ConversationStateStore(client=fake_redis_client)
    store.set("call-1", {"intent": "book_appointment", "step": 2})
    assert store.get("call-1") == {"intent": "book_appointment", "step": 2}


def test_get_missing_key_returns_empty_dict(fake_redis_client):
    store = ConversationStateStore(client=fake_redis_client)
    assert store.get("does-not-exist") == {}


def test_patch_merges_fields(fake_redis_client):
    store = ConversationStateStore(client=fake_redis_client)
    store.set("call-2", {"intent": "book_appointment"})
    result = store.patch("call-2", step=3, doctor_id="abc")
    assert result == {"intent": "book_appointment", "step": 3, "doctor_id": "abc"}


def test_delete_removes_key(fake_redis_client):
    store = ConversationStateStore(client=fake_redis_client)
    store.set("call-3", {"foo": "bar"})
    store.delete("call-3")
    assert store.exists("call-3") is False


def test_checkpoint_and_restore_roundtrip(call_session, fake_redis_client):
    state = {"intent": "reschedule", "appointment_id": "xyz"}
    checkpoint_to_db(str(call_session.id), state, last_tool_called="find_slots")

    from apps.call_sessions.models import ConversationState

    saved = ConversationState.objects.get(call_session=call_session)
    assert saved.state == state
    assert saved.checkpoint_sequence == 1
    assert saved.last_tool_called == "find_slots"

    restored = restore_from_db(
        str(call_session.id), store=ConversationStateStore(client=fake_redis_client)
    )
    assert restored == state


def test_checkpoint_increments_sequence_on_repeated_calls(call_session):
    from apps.call_sessions.models import ConversationState

    checkpoint_to_db(str(call_session.id), {"step": 1})
    checkpoint_to_db(str(call_session.id), {"step": 2})

    saved = ConversationState.objects.get(call_session=call_session)
    assert saved.checkpoint_sequence == 2
    assert saved.state == {"step": 2}
