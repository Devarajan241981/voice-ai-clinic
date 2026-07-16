"""
Redis-backed working memory for an in-progress call.

Every tool call during a live conversation reads and writes here — it has
to be fast (sub-millisecond) because it sits directly in the turn-taking
loop between the patient and the agent. The durable, crash-safe copy lives
in Postgres (`apps.call_sessions.models.ConversationState`), checkpointed
here on every meaningful transition; see `checkpoint_to_db` /
`restore_from_db`, which power `resume_call` after a dropped call.

The Redis client is injected (constructor param) rather than reached for
as a global, so tests can pass a `fakeredis` instance instead of talking to
a real server — see backend/tests/conftest.py.
"""

from __future__ import annotations

import json
from typing import Any

import redis
import structlog
from django.conf import settings

logger = structlog.get_logger(__name__)

_KEY_PREFIX = "call_state"


class ConversationStateStore:
    def __init__(self, client: redis.Redis | None = None) -> None:
        self._client = client or redis.Redis.from_url(
            settings.CALL_STATE_REDIS_URL, decode_responses=True
        )

    def _key(self, call_session_id: str) -> str:
        return f"{_KEY_PREFIX}:{call_session_id}"

    def get(self, call_session_id: str) -> dict[str, Any]:
        raw = self._client.get(self._key(call_session_id))
        return json.loads(raw) if raw else {}

    def set(self, call_session_id: str, state: dict[str, Any]) -> None:
        self._client.set(
            self._key(call_session_id),
            json.dumps(state, default=str),
            ex=settings.CALL_STATE_TTL_SECONDS,
        )

    def patch(self, call_session_id: str, **fields: Any) -> dict[str, Any]:
        state = self.get(call_session_id)
        state.update(fields)
        self.set(call_session_id, state)
        return state

    def delete(self, call_session_id: str) -> None:
        self._client.delete(self._key(call_session_id))

    def exists(self, call_session_id: str) -> bool:
        return bool(self._client.exists(self._key(call_session_id)))


_default_store: ConversationStateStore | None = None


def get_state_store() -> ConversationStateStore:
    """
    Process-wide singleton for production use. Services/tools take a
    `store: ConversationStateStore` constructor/function argument that
    defaults to calling this, rather than importing a module-level global
    directly, so a test can substitute its own instance without patching.
    """
    global _default_store
    if _default_store is None:
        _default_store = ConversationStateStore()
    return _default_store


def checkpoint_to_db(
    call_session_id: str, state: dict[str, Any], *, last_tool_called: str = ""
) -> None:
    """Persists the current Redis state to Postgres as a durable checkpoint."""
    from apps.call_sessions.models import ConversationState

    conversation_state, _ = ConversationState.objects.get_or_create(
        call_session_id=call_session_id, defaults={"state": state}
    )
    conversation_state.state = state
    conversation_state.checkpoint_sequence += 1
    if last_tool_called:
        conversation_state.last_tool_called = last_tool_called
    conversation_state.save(update_fields=["state", "checkpoint_sequence", "last_tool_called"])
    logger.debug(
        "conversation_state_checkpointed",
        call_session_id=str(call_session_id),
        checkpoint_sequence=conversation_state.checkpoint_sequence,
    )


def restore_from_db(
    call_session_id: str, *, store: ConversationStateStore | None = None
) -> dict[str, Any]:
    """
    Rehydrates Redis from the last durable checkpoint — the core of
    `resume_call` after a dropped call or a worker restart wiped the
    in-memory copy.
    """
    from apps.call_sessions.models import ConversationState

    store = store or get_state_store()
    try:
        conversation_state = ConversationState.objects.get(call_session_id=call_session_id)
    except ConversationState.DoesNotExist:
        return {}
    store.set(str(call_session_id), conversation_state.state)
    return conversation_state.state
