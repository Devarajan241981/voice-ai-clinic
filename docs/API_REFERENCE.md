# API reference

Two entirely separate API surfaces, by design:

- **Staff REST API** (`/api/v1/...` below) — JWT-authenticated, used by
  front-desk/branch-manager/admin staff dashboards. Humans only.
- **Voice tool webhooks** (`/api/v1/voice/webhooks/...`) — HMAC-signed,
  called exclusively by Retell during a live call. The AI never touches
  the staff API. See `voice/webhooks/README.md` and `voice/tool_schemas/`
  for that surface's contract instead — it's documented there because
  each endpoint's shape is defined by its tool schema, not by a
  DRF serializer.

Base URL: `https://<your-domain>/api/v1/`. Health checks live outside
the versioned prefix: `GET /healthz/`, `GET /readyz/`.

## Authentication

```
POST /api/v1/auth/token/          {"username": "...", "password": "..."}  -> {"access": "...", "refresh": "..."}
POST /api/v1/auth/token/refresh/  {"refresh": "..."}                       -> {"access": "..."}
POST /api/v1/auth/token/verify/   {"token": "..."}                         -> 200 or 401
```

Access tokens embed a `role` claim (`front_desk` | `doctor` |
`branch_manager` | `admin`, from `StaffProfile.role` — see
`apps.common.tokens`). Send `Authorization: Bearer <access>` on every
other request. Tokens expire per `JWT_ACCESS_TOKEN_LIFETIME_MINUTES` /
`JWT_REFRESH_TOKEN_LIFETIME_DAYS` in `.env`.

## Conventions

- **Pagination**: list endpoints return
  `{"count", "num_pages", "current_page", "next", "previous", "results"}`
  (`apps.common.pagination.StandardResultsSetPagination`, 25/page,
  `?page_size=` up to 100).
- **Errors**: every non-2xx response is
  `{"error": {"code": "SLOT_UNAVAILABLE", "message": "...", "details": {}}}`
  — see `apps.common.exceptions` for the full code list
  (`VALIDATION_FAILED`, `NOT_FOUND`, `CONFLICT`, `DOUBLE_BOOKING`,
  `SLOT_UNAVAILABLE`, `CANCELLATION_NOT_ALLOWED`, `PERMISSION_DENIED`,
  `EXTERNAL_SERVICE_ERROR`, `INTERNAL_ERROR`).
- **Filtering**: list endpoints accept `?field=value` for each field
  listed in that resource's `filterset_fields` below, plus
  `?search=` where a resource lists `search_fields`, plus `?ordering=field`
  where `ordering_fields` is listed.
- **RBAC**: enforced per-endpoint via `apps.common.permissions.HasScopedRole`
  reading the JWT's `role` claim — noted per endpoint below.

## Branches — `/api/v1/branches/`

| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/branches/` | any authenticated | filter: `is_active`, `city`; search: `name`, `code`, `city` |
| POST | `/branches/` | `admin` | |
| GET | `/branches/{id}/` | any authenticated | |
| PATCH | `/branches/{id}/` | `admin` | |
| DELETE | `/branches/{id}/` | `admin` | soft delete |
| GET/POST | `/branches/departments/` | any / `admin` | |
| GET/PATCH/DELETE | `/branches/departments/{id}/` | any / `admin` / `admin` | |

## Doctors — `/api/v1/doctors/`

| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/doctors/` | any authenticated | filter: `department`, `is_active`, `is_accepting_new_patients`; search: `first_name`, `last_name`, `registration_number` |
| POST | `/doctors/` | `admin`, `branch_manager` | |
| GET | `/doctors/{id}/` | any authenticated | includes nested `availabilities` |
| PATCH/DELETE | `/doctors/{id}/` | `admin`, `branch_manager` | |
| GET/POST | `/doctors/availability/` | any / `admin`, `branch_manager` | filter: `doctor`, `branch`, `availability_type`, `weekday`, `is_active` |
| PATCH/DELETE | `/doctors/availability/{id}/` | `admin`, `branch_manager` | |

## Patients — `/api/v1/patients/`

| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/patients/` | `front_desk`, `branch_manager`, `admin` | filter: `is_active`, `preferred_language`, `home_branch`; search: `first_name`, `last_name`, `phone_number`, `email` |
| POST/GET/PATCH | `/patients/`, `/patients/{id}/` | `front_desk`, `branch_manager`, `admin` | |
| DELETE | `/patients/{id}/` | `admin` only | soft delete |

Not how the voice AI creates patients — that's `create_patient` on the
tool-webhook surface. This is the staff dashboard's view of the same
`Patient` table.

## Appointments — `/api/v1/appointments/`

Read-only `ModelViewSet` — every mutation is a dedicated action that
calls into `apps.appointments.services`, never a generic `PATCH`. Roles
for all of the below: `front_desk`, `branch_manager`, `admin`, `doctor`.

| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `/appointments/` | | filter: `patient`, `doctor`, `branch`, `status`, `booking_channel`; order: `start_time`, `created_at` |
| GET | `/appointments/{id}/` | | |
| POST | `/appointments/book/` | `patient_id, doctor_id, branch_id, start_time, end_time?, reason_for_visit?, is_follow_up?` | 201 + appointment, or 409 `SLOT_UNAVAILABLE`/`DOUBLE_BOOKING` |
| POST | `/appointments/{id}/reschedule/` | `new_start_time, new_end_time?, reason?` | 201 + **new** appointment (old one marked `rescheduled`) |
| POST | `/appointments/{id}/cancel/` | `reason?, cancelled_by?` | 200 + appointment |
| GET | `/appointments/{id}/history/` | | full `AppointmentHistory` audit trail |

## Call sessions — `/api/v1/call-sessions/`

Read-only — these rows are written exclusively by the voice webhook
layer as calls happen. Roles: `front_desk`, `branch_manager`, `admin`.

| Method | Path | Notes |
|---|---|---|
| GET | `/call-sessions/` | filter: `branch`, `status`, `direction`, `detected_language`, `outcome`, `was_dropped` |
| GET | `/call-sessions/{id}/` | includes full `transcript` + `conversation_state` |
| GET/POST/PATCH | `/call-sessions/callbacks/`, `.../{id}/` | filter: `status`, `reason`, `branch`, `assigned_to` |
| POST | `/call-sessions/callbacks/{id}/mark_completed/` | |
| POST | `/call-sessions/callbacks/{id}/assign_to_me/` | assigns to the calling staff user's `StaffProfile` |

## PMS sync — `/api/v1/pms/sync/`

Read-only + manual retry. Roles: `admin`, `branch_manager`.

| Method | Path | Notes |
|---|---|---|
| GET | `/pms/sync/` | filter: `provider`, `direction`, `status`; order: `created_at`, `next_retry_at` |
| POST | `/pms/sync/{id}/retry/` | resets to `pending` and re-enqueues immediately |

## Example: booking an appointment as staff

```bash
TOKEN=$(curl -s -X POST http://localhost:8080/api/v1/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "frontdesk1", "password": "..."}' | jq -r .access)

curl -X POST http://localhost:8080/api/v1/appointments/book/ \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "patient_id": "b6c1a2e4-1234-4a5b-9c3d-0f1e2d3c4b5a",
    "doctor_id": "1a2b3c4d-5678-4e9f-8a1b-2c3d4e5f6a7b",
    "branch_id": "9f8e7d6c-5b4a-4321-8c9d-0e1f2a3b4c5d",
    "start_time": "2026-07-23T09:30:00+05:30",
    "reason_for_visit": "Front-desk walk-in"
  }'
```
