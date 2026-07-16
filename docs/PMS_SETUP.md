# Cliniko PMS integration setup

This project syncs patients and appointments to [Cliniko](https://www.cliniko.com/)
via a transactional-outbox pattern (`apps.pms`) — local writes commit
immediately and a `PMSSync` row is enqueued for async, retryable delivery
to Cliniko, so a slow or unreachable PMS never adds latency to a live
phone call. The client itself (`apps.pms.cliniko.client.ClinikoClient`)
was written against Cliniko's documented v1 API conventions; this guide
covers everything you need to configure before flipping `CLINIKO_SYNC_ENABLED=true`.

## 1. Get a Cliniko account and API key

1. Sign up for a [Cliniko trial](https://www.cliniko.com/) (no card
   required for the trial period).
2. In Cliniko: **My Info → API Keys → Generate new API key**. Copy it —
   this is `CLINIKO_API_KEY`.
3. Note your **shard** — visible in your Cliniko URL, e.g.
   `https://api.au4.cliniko.com` means your shard is `au4`. Set
   `CLINIKO_SHARD` accordingly (common values: `au1`-`au4`, `uk1`, `ca1`).

## 2. Set up businesses (branches)

Cliniko's "Businesses" map 1:1 to this project's `Branch` model.

1. In Cliniko: **Settings → Businesses** — create one per real clinic
   branch (Jubilee Hills, HITEC City).
2. Each business has an ID visible in its settings URL
   (`.../businesses/<id>/edit`). Set:
   - `CLINIKO_BUSINESS_ID_JUBILEE_HILLS`
   - `CLINIKO_BUSINESS_ID_HITEC_CITY`
   - or set `Branch.cliniko_business_id` directly per row in the Django
     admin, which takes precedence if the env var is unset (see
     `apps.pms.services._sync_appointment`).

## 3. Set up practitioners (doctors)

1. In Cliniko: **Settings → Practitioners** — create one per doctor
   seeded by `manage.py seed_clinic_data` (or your real doctor roster).
2. For each, copy the practitioner ID from the edit URL and set it on
   the matching `Doctor.cliniko_practitioner_id` field in the Django
   admin.

## 4. Set up appointment types (departments)

This is the field this project's own code will loudly refuse to sync
without (see `apps.pms.services._validate_appointment_syncable` —
appointments fail fast with a clear `PMSSync.last_error` rather than
silently sending Cliniko a blank appointment type).

1. In Cliniko: **Settings → Appointment Types** — create one per
   department (Cardiology Consultation, Orthopaedics Consultation, ...).
2. Copy each appointment type's ID and set it on the matching
   `Department.cliniko_appointment_type_id` field in the Django admin.

## 5. Enable syncing

```bash
# .env
CLINIKO_SYNC_ENABLED=true
```

Then trigger a sync manually to verify the whole chain end to end:

```bash
docker compose exec backend python manage.py shell -c "
from apps.patients.models import Patient
from apps.pms.services import enqueue_sync
from apps.pms.tasks import sync_record_to_pms
patient = Patient.objects.first()
job = enqueue_sync(patient)
sync_record_to_pms(str(job.id))
job.refresh_from_db()
print(job.status, job.remote_id, job.last_error)
"
```

Check the result in the Django admin at **PMS → PMS syncs**, or in
Cliniko directly to confirm the patient record actually appeared.

## Verifying the API contract

`ClinikoClient` was written from Cliniko's documented API reference
without a live trial account available while building this project (see
the module's own docstring). Before relying on it in production:

1. Run the manual sync above against your real trial account.
2. If any field name or endpoint path differs from what's implemented,
   the fix is isolated to `apps/pms/cliniko/client.py` (HTTP layer) and
   `apps/pms/cliniko/mappers.py` (payload shaping) — the rest of the
   sync pipeline (outbox, retry/backoff, `PMSSync` bookkeeping) does not
   need to change.
3. Cliniko's own [API reference](https://developer.cliniko.com/api) and
   Postman collection are the sources of truth for exact field names.

## Webhooks (optional, for two-way sync)

This project currently only pushes local → Cliniko. If you also want
Cliniko-side changes (a booking made by a human receptionist directly in
Cliniko) reflected back, Cliniko supports outbound webhooks
(**Settings → API → Webhooks**) you'd point at a new endpoint alongside
the existing Retell ones — `CLINIKO_WEBHOOK_SIGNING_SECRET` is already
present in `.env.example` for this, but the receiving view is not yet
implemented, since this project's scope is voice-driven booking, not
full bidirectional PMS sync.
