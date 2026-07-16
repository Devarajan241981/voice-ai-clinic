# Architecture

## Layering

Every domain app (`branches`, `doctors`, `patients`, `appointments`,
`call_sessions`, `pms`) follows the same internal layering, so "where do
I add X" always has the same answer regardless of which app X lives in:

```
api/          Django REST Framework views + urls — HTTP in/out only.
              No business logic. Appointment booking/reschedule/cancel
              are dedicated actions here that call straight into
              services/ — never a generic ModelViewSet.update().
serializers.py  Request/response shape + field-level validation.
services.py/  Business rules, transactions, cross-model orchestration.
services/       Every "can this happen" decision lives here, not in a
                view or a model's save(). This is the layer both the
                staff REST API (api/views.py) and the voice tool layer
                (apps.voice.tools) call into — one implementation of
                "how do I book an appointment," used by both surfaces.
repositories.py Read-side query encapsulation (search_doctors,
              upcoming_for_patient, etc.) — "how do I find X" lives
              here once, instead of ad-hoc querysets scattered across
              views and services.
models.py     Schema, constraints, and only the invariants a database
              row can enforce about itself (e.g. Appointment's
              ExclusionConstraint) — no cross-model business rules.
```

`apps.voice` is the exception with a different shape (`tools/`,
`services/`, `api/`) because its job is different: it's not a domain
with its own data, it's the integration surface between Retell and every
other app's services layer. `apps.common` and `apps.audit` are
cross-cutting (base model classes, exceptions, middleware) rather than
domain apps.

## SOLID in practice, concretely

- **Single responsibility**: `apps.appointments.services.booking_service`
  only decides "can this booking happen and does it happen atomically" —
  it doesn't format an HTTP response (that's `api/views.py`) or decide
  what the AI says about it (that's the prompt layer).
- **Open/closed**: adding a 13th voice tool means adding a new function
  to `apps.voice.tools` and registering it in `TOOL_REGISTRY` — nothing
  in the webhook dispatch view (`ToolCallWebhookView`) changes.
- **Liskov substitution**: every domain model composes from the same
  `BaseModel`/`OptimisticLockMixin` — any code written against "a
  soft-deletable, optimistically-locked model" works unmodified against
  `Appointment` or `ConversationState` interchangeably.
- **Interface segregation**: `apps.doctors.repositories.search_doctors`
  and `apps.patients.repositories.find_by_phone` expose narrow,
  purpose-built query functions rather than one generic "query builder"
  the voice tools would have to know too much about.
- **Dependency inversion**: `apps.call_sessions.state_store.get_state_store()`
  is a factory function every caller depends on, not a concrete Redis
  client constructed inline — tests inject a `fakeredis` instance instead
  (see `backend/conftest.py`), production gets a real one.

## Booking flow, end to end

```mermaid
sequenceDiagram
    actor Patient
    participant Retell as Retell (ASR/LLM/TTS)
    participant WH as ToolCallWebhookView
    participant Tool as apps.voice.tools
    participant Svc as booking_service
    participant DB as PostgreSQL
    participant PMS as PMSSync outbox

    Patient->>Retell: "I'd like to see Dr. Rao Thursday morning"
    Retell->>WH: POST /webhooks/tools/find_slots/ (HMAC-signed)
    WH->>WH: verify_signature()
    WH->>Tool: find_slots(call_session, time_phrase="Thursday morning", doctor_id)
    Tool->>Tool: parse_time_expression("Thursday morning")
    Tool->>DB: query DoctorAvailability + active Appointments in window
    DB-->>Tool: candidate slots
    Tool-->>WH: {"success": true, "data": {"slots": [...]}}
    WH-->>Retell: 200 JSON
    Retell->>Patient: "I have Thursday at 9:30 — shall I book it?"
    Patient->>Retell: "Yes, please"
    Retell->>WH: POST /webhooks/tools/book_appointment/ (HMAC-signed)
    WH->>Tool: book_appointment(call_session, patient_id, doctor_id, branch_id, start_time)
    Tool->>Svc: book_appointment(...)
    Svc->>DB: BEGIN; SELECT ... FOR UPDATE (doctor row)
    Svc->>DB: check overlapping active appointments
    alt slot still free
        Svc->>DB: INSERT Appointment; INSERT AppointmentHistory
        Svc->>PMS: enqueue_sync(appointment)
        Svc->>DB: COMMIT
        Svc-->>Tool: Appointment(status=confirmed)
        Tool-->>WH: {"success": true, "data": {appointment_id, ...}}
        WH-->>Retell: 200 JSON
        Retell->>Patient: "You're all set for Thursday at 9:30."
    else slot just taken (race)
        DB-->>Svc: IntegrityError (ExclusionConstraint) or conflict found
        Svc->>DB: ROLLBACK
        Svc-->>Tool: raise SlotUnavailableError
        Tool-->>WH: {"success": false, "error": {"code": "SLOT_UNAVAILABLE"}}
        WH-->>Retell: 200 JSON (tool-level failure, not an HTTP error)
        Retell->>Patient: "That slot was just taken — let me find another."
    end
    Note over PMS: Celery worker drains the outbox asynchronously —<br/>Cliniko latency never blocks the call.
```

Every arrow into `WH` is HMAC-verified before anything else happens (see
`apps.voice.services.retell_signature`). Every arrow into `Svc` happens
inside one `transaction.atomic()` block — the `alt` branch in the
diagram is the same "layered defense" described in `docs/DATABASE.md`,
just shown as it actually executes over the wire.

## Dropped-call recovery flow

```mermaid
sequenceDiagram
    actor Patient
    participant Retell
    participant WH as CallLifecycleWebhookView
    participant Svc as call_sessions.services
    participant Redis
    participant DB as PostgreSQL

    Note over Patient,Retell: Call drops mid-booking
    Retell->>WH: POST /webhooks/call-events/ {event: call_ended, disconnection_reason: "dial_failed"}
    WH->>Svc: end_call_session(status=DROPPED, was_dropped=True)
    Svc->>DB: UPDATE CallSession SET status='dropped', was_dropped=true

    Note over Patient: Patient calls back within 30 minutes
    Patient->>Retell: (new call, same number)
    Retell->>WH: POST /webhooks/call-events/ {event: call_started}
    WH->>Svc: start_call_session(new retell_call_id)
    Retell->>WH: POST /webhooks/tools/resume_call/
    WH->>Svc: find_resumable_dropped_call(from_number)
    Svc->>DB: SELECT dropped CallSession WHERE from_number=... AND was_dropped AND not yet resumed
    DB-->>Svc: dropped_call_session
    Svc->>DB: SELECT ConversationState WHERE call_session=dropped_call_session
    DB-->>Svc: last checkpointed state
    Svc->>Redis: SET new_call_session_id -> restored state
    Svc-->>Retell: {"resumed": true, "restored_state": {...}}
    Retell->>Patient: "Welcome back — you were booking with Dr. Rao. Continue?"
```

## What's simulated vs. real in this build

Being explicit about this, since it matters for evaluating the project:

| Layer | Status |
|---|---|
| Django backend, Postgres, Redis, Celery, Docker stack | **Real** — built, migrated, and live-tested against real Postgres/Redis (including inside Docker Compose) |
| Double-booking constraint | **Real** — verified with an actual concurrent booking attempt against Postgres |
| Voice tool dispatch, webhook signature verification | **Real** — verified with actual signed HTTP requests |
| Cliniko sync | **Real code**, unverified against a live Cliniko account (no trial credentials available while building) — see `docs/PMS_SETUP.md` |
| Retell agent/LLM/voice configuration | **Real config**, unverified against a live Retell account for the same reason — `voice/retell/provision_agent.py --dry-run` confirms the assembled payloads are well-formed |
| ASR/LLM/TTS/network latency figures in the eval reports | **Simulated** from documented typical ranges — see `eval/harness/latency.py`. Tool-execution latency in the same reports is real, measured wall-clock time |
| A recorded demo video | **Not produced** — no live phone line to call. `docs/DEMO_SCRIPT.md` is a recording script for whoever has Retell credentials to run this against |
