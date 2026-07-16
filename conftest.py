from __future__ import annotations

import fakeredis
import pytest

from tests.factories import (
    BranchFactory,
    CallSessionFactory,
    DepartmentFactory,
    DoctorAvailabilityFactory,
    DoctorFactory,
    PatientFactory,
)


@pytest.fixture
def fake_redis_client():
    return fakeredis.FakeStrictRedis(decode_responses=True)


@pytest.fixture(autouse=True)
def _patch_conversation_state_store(monkeypatch, fake_redis_client):
    """
    Every test gets a fresh in-memory fake Redis instead of talking to a
    real server — `apps.call_sessions.state_store.get_state_store()` is the
    only production entry point, so patching that one factory function is
    enough to redirect every caller.
    """
    from apps.call_sessions import state_store

    store = state_store.ConversationStateStore(client=fake_redis_client)
    monkeypatch.setattr(state_store, "_default_store", store)
    return store


@pytest.fixture
def branch(db):
    return BranchFactory()


@pytest.fixture
def department(db):
    return DepartmentFactory()


@pytest.fixture
def doctor(db, department):
    return DoctorFactory(department=department)


@pytest.fixture
def doctor_availability(db, doctor, branch):
    return DoctorAvailabilityFactory(doctor=doctor, branch=branch)


@pytest.fixture
def patient(db):
    return PatientFactory()


@pytest.fixture
def call_session(db, branch):
    return CallSessionFactory(branch=branch)
