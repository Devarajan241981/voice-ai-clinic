# Apollo Hospitals — AI Voice Receptionist

An AI voice receptionist for a real two-branch clinic (Apollo Hospitals,
Jubilee Hills and HITEC City, Hyderabad) that answers inbound calls and
handles appointment booking, rescheduling, cancellation, availability
lookup, branch/doctor lookup, returning-patient recognition, callback
logging, dropped-call recovery, cross-branch scheduling, and double-
booking conflict resolution — in English, Hindi, and natural
code-switched mixes of both.

Built as a deployable production system, not a prototype: 9,100+ lines
of Django backend across 9 apps, a Postgres double-booking guarantee
enforced at the database level (verified live, not just in application
code), a Retell AI integration with a full prompt-engineering layer, a
conversation-simulation evaluation harness, and a Docker Compose stack
that was actually built and health-checked end to end — see
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for exactly what's real
vs. simulated in this build, stated plainly.

## Quickstart

```bash
cp .env.example .env    # fill in DJANGO_SECRET_KEY, POSTGRES_PASSWORD at minimum
docker compose up -d --build
docker compose exec backend python manage.py seed_clinic_data
docker compose exec backend python manage.py setup_periodic_tasks
docker compose exec backend python manage.py createsuperuser
```

Then: admin at `http://localhost:8080/admin/`, API at
`http://localhost:8080/api/v1/`, health at `/healthz/` and `/readyz/`,
Celery monitoring at `http://localhost:5555/`. Full deployment options
(local, production, Render, Railway, AWS) are in
[`docker/README.md`](docker/README.md).

Running the test suite:
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest   # 112 tests: 80 backend unit/integration + 32 eval-harness
ruff check backend/ eval/
black backend/ eval/
```

## What's actually implemented

| Requirement | Where |
|---|---|
| Appointment booking / reschedule / cancellation | `apps.appointments.services.{booking,reschedule,cancellation}_service`, tools in `apps.voice.tools.appointments` |
| Availability lookup, earliest slot | `apps.appointments.services.slot_finder`, `voice/prompt/earliest_slot_policy.md` |
| Branch / doctor lookup | `apps.voice.tools.directory`, `voice/prompt/{branch,doctor}_search_policy.md` |
| Returning patient handling | `apps.patients.services.find_or_disambiguate`, `get_previous_visit` tool |
| Callback handling | `apps.call_sessions.services.log_callback`, `CallbackRequest` model |
| Dropped call recovery | `resume_call` tool, `ConversationState` checkpointing, `docs/ARCHITECTURE.md`'s sequence diagram |
| Cross-branch scheduling | `find_slots` branch fallback — see `eval/english/scenario_cross_branch.py` |
| Conflict resolution / no double booking | select_for_update + partial unique index + Postgres `ExclusionConstraint` — see `docs/DATABASE.md` |
| English / Hindi / code-switching | `voice/prompt/{language,code_switching}_policy.md` — no translation dictionaries, model-native |
| Natural-language time parsing | `apps.voice.services.time_parser` ("tomorrow", "Thursday morning", "around 4", "any weekday", ...) |

## Repository layout

```
backend/          Django project (config/ + 9 apps under apps/)
voice/            Retell integration: LLM/agent config, tool schemas,
                  prompt engineering layer, webhook contract docs
eval/             Conversation-simulation evaluation harness
docker/           Dockerfile, nginx, postgres/redis notes, deploy docs
docs/             Architecture, database, API reference, PMS setup, demo script
```

## Documentation index

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — layering, SOLID in
  practice, booking + dropped-call sequence diagrams, what's real vs.
  simulated
- [`docs/DATABASE.md`](docs/DATABASE.md) — full ER diagram, schema
  rationale, the double-booking constraint explained
- [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md) — the staff REST API
  (JWT-authenticated; separate from the voice tool webhooks)
- [`docs/PMS_SETUP.md`](docs/PMS_SETUP.md) — connecting a real Cliniko
  account
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) — no video is included;
  this is a recording script, half of it runnable today with no external
  credentials
- [`voice/retell/README.md`](voice/retell/README.md) — conversation flow,
  latency optimization, interrupt handling, production deployment
  checklist
- [`voice/prompt/README.md`](voice/prompt/README.md) — the 20-file prompt
  engineering layer and how it's assembled into the live LLM config
- [`voice/webhooks/README.md`](voice/webhooks/README.md) — webhook
  contract + signature verification, with a runnable curl example
- [`docker/README.md`](docker/README.md) — local/production/Render/
  Railway/AWS deployment, logging, monitoring
- [`docker/postgres/README.md`](docker/postgres/README.md) — backups,
  connection pooling, the `btree_gist` extension

## Known limitations

- **No live Retell or Cliniko trial account** was available while
  building this — the integrations are complete, real code (signature
  verification, tool dispatch, sync outbox), verified as far as they can
  be without live credentials (`provision_agent.py --dry-run`, mocked
  Cliniko client tests). Field names in `apps/pms/cliniko/client.py`
  should be re-confirmed against a live Cliniko trial before go-live —
  see `docs/PMS_SETUP.md`.
- **Branch contact details are illustrative** (realistic Hyderabad
  addresses/format, not verified against Apollo Hospitals' actual
  registered numbers) — replace via the Django admin or
  `manage.py seed_clinic_data` before production use.
- **No demo video** — see `docs/DEMO_SCRIPT.md` for why and what to do
  instead.
