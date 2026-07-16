# Database design

PostgreSQL 16. Every table: UUID primary key, `created_at`/`updated_at`,
soft delete (`is_deleted`/`deleted_at`) via `apps.common.models.BaseModel`.
`Appointment` and `ConversationState` additionally carry a `version`
column for optimistic locking (`apps.common.models.OptimisticLockMixin`).

## Entity-relationship diagram

```mermaid
erDiagram
    DEPARTMENT ||--o{ DOCTOR : "staffs"
    BRANCH ||--o{ DOCTOR_AVAILABILITY : "hosts"
    DOCTOR ||--o{ DOCTOR_AVAILABILITY : "has schedule"
    BRANCH ||--o{ PATIENT : "home branch"
    BRANCH ||--o{ APPOINTMENT : "at"
    DOCTOR ||--o{ APPOINTMENT : "sees"
    PATIENT ||--o{ APPOINTMENT : "books"
    APPOINTMENT ||--o{ APPOINTMENT_HISTORY : "audit trail"
    APPOINTMENT }o--o| APPOINTMENT : "rescheduled_from"
    CALL_SESSION ||--o{ APPOINTMENT : "created during"
    CALL_SESSION ||--o| CONVERSATION_STATE : "checkpoint"
    CALL_SESSION }o--o| CALL_SESSION : "resumed_from"
    BRANCH ||--o{ CALL_SESSION : "dialed"
    PATIENT ||--o{ CALL_SESSION : "caller"
    PATIENT ||--o{ CALLBACK_REQUEST : "requested by"
    BRANCH ||--o{ CALLBACK_REQUEST : "concerns"
    STAFF_PROFILE ||--o{ CALLBACK_REQUEST : "assigned to"
    CALL_SESSION ||--o{ CALLBACK_REQUEST : "originated from"
    CALL_SESSION ||--o{ TOOL_EXECUTION_LOG : "logs"
    STAFF_PROFILE }o--|| BRANCH : "home branch"
    PMS_SYNC }o..o{ PATIENT : "syncs (generic FK)"
    PMS_SYNC }o..o{ APPOINTMENT : "syncs (generic FK)"
    AUDIT_LOG }o..o{ APPOINTMENT : "logs (generic FK)"

    DEPARTMENT {
        uuid id PK
        string name UK
        string slug UK
        string cliniko_appointment_type_id
        bool is_active
    }
    BRANCH {
        uuid id PK
        string name UK
        string code UK
        string phone_number
        string retell_phone_number
        string cliniko_business_id
        string timezone
        time opening_time
        time closing_time
        bool operates_on_weekends
    }
    DOCTOR {
        uuid id PK
        uuid department_id FK
        string first_name
        string last_name
        string registration_number UK
        string designation
        array languages_spoken
        int consultation_duration_minutes
        string cliniko_practitioner_id
        bool is_accepting_new_patients
    }
    DOCTOR_AVAILABILITY {
        uuid id PK
        uuid doctor_id FK
        uuid branch_id FK
        string availability_type
        int weekday
        date specific_date
        time start_time
        time end_time
    }
    PATIENT {
        uuid id PK
        string first_name
        string last_name
        date date_of_birth
        string phone_number
        string preferred_language
        uuid home_branch_id FK
        string cliniko_patient_id
    }
    APPOINTMENT {
        uuid id PK
        uuid patient_id FK
        uuid doctor_id FK
        uuid branch_id FK
        uuid call_session_id FK
        uuid rescheduled_from_id FK
        datetime start_time
        datetime end_time
        string status
        string idempotency_key UK
        string cliniko_appointment_id
        int version
    }
    APPOINTMENT_HISTORY {
        uuid id PK
        uuid appointment_id FK
        uuid call_session_id FK
        string action
        json changes
        string performed_by_type
    }
    CALL_SESSION {
        uuid id PK
        uuid branch_id FK
        uuid patient_id FK
        uuid resumed_from_id FK
        string retell_call_id UK
        string direction
        string status
        string detected_language
        bool was_dropped
        json transcript
    }
    CONVERSATION_STATE {
        uuid id PK
        uuid call_session_id FK "OneToOne"
        json state
        int checkpoint_sequence
        int version
    }
    CALLBACK_REQUEST {
        uuid id PK
        uuid patient_id FK
        uuid branch_id FK
        uuid assigned_to_id FK
        uuid originating_call_session_id FK
        uuid resulting_call_session_id FK
        string phone_number
        string reason
        string status
    }
    STAFF_PROFILE {
        uuid id PK
        int user_id FK "OneToOne to auth.User"
        uuid branch_id FK
        string role
    }
    PMS_SYNC {
        uuid id PK
        int content_type_id FK
        uuid object_id
        string provider
        string direction
        string status
        string idempotency_key UK
    }
    AUDIT_LOG {
        uuid id PK
        int content_type_id FK
        uuid object_id
        string actor_type
        string actor_identifier
        string action
    }
    TOOL_EXECUTION_LOG {
        uuid id PK
        uuid call_session_id FK
        string tool_name
        string status
        int latency_ms
    }
```

## Why these shapes, specifically

- **`Appointment.rescheduled_from`** (self-FK): rescheduling never
  mutates `start_time` in place — it cancels the old row
  (`status=rescheduled`) and creates a new one, linked back. The full
  lineage of a booking survives any number of reschedules; see
  `apps.appointments.services.reschedule_service`.
- **`CallSession.resumed_from`** (self-FK): the same pattern for dropped
  calls — a follow-up call links back to the dropped one it's resuming,
  rather than merging/mutating call records.
- **`ConversationState` is 1:1 with `CallSession`**, not 1:many: it's a
  single mutable "latest checkpoint," not a history log —
  `AppointmentHistory`/`AuditLog` are the append-only history tables;
  this one is intentionally overwritten on every checkpoint (see
  `apps.call_sessions.state_store.checkpoint_to_db`).
- **`PMSSync`/`AuditLog` use a generic foreign key** (`content_type` +
  `object_id`) instead of separate `patient_id`/`appointment_id` nullable
  columns, because both need to reference *either* a `Patient` or an
  `Appointment` (and `AuditLog` really can reference anything) without
  adding a new column and a new outbox/audit code path every time a new
  syncable/auditable model is added.
- **No hard deletes anywhere**: every model inherits `BaseModel`'s soft
  delete. A patient or doctor record is never actually removed from the
  database — `is_active=False` / `is_deleted=True` — because appointment
  history, audit logs, and PMS sync records all hold foreign keys to
  them that must remain resolvable for as long as the clinic is
  obligated to retain medical records.

## Double-booking prevention (the constraint, not just app logic)

`Appointment` carries three layered guarantees — see
`apps/appointments/models.py` and
`apps/appointments/services/booking_service.py`:

1. `select_for_update()` on the `Doctor` row inside the booking
   transaction — the primary defense, serializes concurrent booking
   attempts for the same doctor.
2. A partial unique index: `UNIQUE (doctor_id, start_time) WHERE status
   IN ('requested', 'confirmed')`.
3. A Postgres `ExclusionConstraint` (needs the `btree_gist` extension,
   enabled by `apps.appointments.migrations.0001_enable_btree_gist`):
   `EXCLUDE USING gist (doctor_id WITH =, tstzrange(start_time, end_time)
   WITH &&) WHERE status active` — rejects *any* overlapping time range
   for the same doctor, not just exact-start-time collisions, at the
   database level regardless of application code.

Verified live against Postgres 16 during development — see the "Add
Django backend" commit message for the actual `\d appointment` output.
