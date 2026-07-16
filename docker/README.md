# Deployment

This stack was built and verified end-to-end on this machine: `docker
compose up -d --build` brings up postgres, redis, backend, worker, beat,
flower, and nginx; migrations run automatically; `/healthz/`, `/readyz/`,
the Django admin, Flower, and a real HMAC-signed webhook call all round-
tripped correctly through nginx before this doc was written.

## Architecture

```
                          ┌──────────┐
  Retell AI  ── HTTPS ──▶ │  nginx   │ ── proxies ──▶ ┌─────────┐
  (webhooks)              └──────────┘                │ backend │ (gunicorn, N replicas)
                                                        └────┬────┘
                                                             │ ORM
                              ┌──────────────────────────────┼───────────────┐
                              ▼                              ▼               ▼
                        ┌──────────┐                   ┌──────────┐   ┌───────────┐
                        │ postgres │                   │  redis   │   │  worker   │ (celery)
                        └──────────┘                   └────┬─────┘   └─────┬─────┘
                                                             │               │
                                                        ┌────┴────┐    ┌─────┴─────┐
                                                        │  beat   │    │  flower   │
                                                        │(scheduler)  │(monitoring)│
                                                        └─────────┘    └───────────┘
```

## Environment setup

```bash
cp .env.example .env
# fill in: DJANGO_SECRET_KEY, POSTGRES_PASSWORD, RETELL_*, CLINIKO_*, JWT_SIGNING_KEY
```

Generate strong secrets rather than hand-typing them:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # DJANGO_SECRET_KEY / JWT_SIGNING_KEY
```

`POSTGRES_PORT`/`REDIS_URL`'s port are **in-container** values — always
`5432`/`6379`. If a port is already in use on your host machine, change
`POSTGRES_HOST_PORT` / `REDIS_HOST_PORT` / `BACKEND_PORT` / `NGINX_PORT`
instead; these only affect the host-side mapping, never the app's own
connections. (This project's own local validation needed exactly this —
a native Postgres was already bound to 5432 on the host.)

## Local deployment

```bash
docker compose up -d --build
docker compose exec backend python manage.py seed_clinic_data
docker compose exec backend python manage.py setup_periodic_tasks
docker compose exec backend python manage.py createsuperuser
```

Then:
- App/API: `http://localhost:${NGINX_PORT:-8080}/api/v1/...`
- Django admin: `http://localhost:${NGINX_PORT:-8080}/admin/`
- Flower (Celery monitoring): `http://localhost:5555/`
- Health: `/healthz/` (liveness), `/readyz/` (DB + cache dependency check)

The `backend`/`worker`/`beat`/`flower` services bind-mount `./backend`
for hot reload — edit code on the host, Django's `runserver` picks it up
immediately.

## Production deployment (self-hosted / any VM)

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

`docker-compose.prod.yml` swaps every backend-derived image to the
`prod` build stage (gunicorn, non-root user, no source bind-mount),
removes the direct Postgres/Redis host port exposure, and sets
`restart: always`. Put a real TLS certificate at `docker/nginx/certs/`
and extend `docker/nginx/nginx.conf` with a `listen 443 ssl;` server
block (omitted here — certificate provisioning is provider-specific;
see the Render/Railway/AWS notes below for where TLS is usually handled
for you instead).

**First deploy only:**
```bash
docker compose exec backend python manage.py seed_clinic_data      # optional demo data
docker compose exec backend python manage.py setup_periodic_tasks  # registers the PMS-sync sweep
docker compose exec backend python manage.py createsuperuser
```

## Logging

Every process logs structured JSON to stdout (via `structlog` — see
`backend/config/settings/base.py`), which is exactly what every
container platform below expects: `docker compose logs -f backend`,
Render/Railway's built-in log viewers, and AWS CloudWatch Logs (via the
`awslogs` driver) all just work without extra configuration. Nothing
writes to a file inside the container.

## Monitoring

- **Health checks**: every service in `docker-compose.yml` has a real
  `healthcheck:` — Postgres (`pg_isready`), Redis (`redis-cli ping`),
  backend (`curl /readyz/`, which itself checks DB + cache), worker
  (`celery inspect ping`), nginx (`wget /nginx-healthz/`). Container
  orchestrators (Docker's own `restart: unless-stopped`, Render/Railway's
  health-gated rollouts, AWS ECS's target-group health checks) all read
  these directly.
- **Celery task monitoring**: Flower (`flower` service, port `5555`) —
  live task/worker state, plus a Prometheus-compatible `/metrics`
  endpoint out of the box (flower pulls in `prometheus-client`) if you
  want to scrape it into an existing Prometheus/Grafana stack.
- **Error tracking**: Sentry is wired in `backend/config/settings/prod.py`
  — set `SENTRY_DSN` and every unhandled exception (web, worker, and
  beat) reports there with request/task context attached.
- **Business-level visibility**: the `PMSSync`, `ToolExecutionLog`, and
  `AuditLog` models are all queryable from the Django admin — "is Cliniko
  sync falling behind," "which tool calls are failing," and "who did
  what" are admin-list-view questions, not log-grepping exercises.

## Render deployment

1. Create a **Postgres** and a **Redis** instance from Render's managed
   add-ons (enables automatic backups on paid tiers — see
   `docker/postgres/README.md`).
2. Create a **Web Service** from this repo: build command
   `docker build -f docker/Dockerfile --target prod .`, or point Render
   at the Dockerfile directly (Render auto-detects it). Set the start
   command to the image's default `CMD` (leave blank).
3. Create a **Background Worker** service from the same repo/image with
   start command `celery -A config worker -l info -Q pms_sync,call_sessions,voice,celery`.
4. Create a second **Background Worker** for beat: `celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler`.
5. Set every variable from `.env.example` in Render's environment group
   (shared across all three services), pointing `POSTGRES_HOST`/`REDIS_URL`
   at the managed instances Render gives you.
6. Render terminates TLS and fronts your service with its own edge —
   nginx is not needed on Render; point `RETELL_TOOL_WEBHOOK_BASE_URL` at
   the `https://<service>.onrender.com` URL Render assigns.

## Railway deployment

1. `railway init` in the repo root, then add **Postgres** and **Redis**
   plugins from Railway's marketplace — Railway injects their connection
   details as env vars automatically (map them to this project's
   `POSTGRES_*`/`REDIS_URL` names in the service's variable settings).
2. Add a service from this repo using `docker/Dockerfile` (Railway reads
   `Dockerfile` builds natively); set the target build stage to `prod`
   in Railway's build settings.
3. Add two more services from the same repo for `worker` and `beat`,
   overriding the start command as in the Render steps above.
4. Railway also terminates TLS and provides a public HTTPS domain per
   service — no nginx needed; set `RETELL_TOOL_WEBHOOK_BASE_URL`
   accordingly.

## AWS deployment (ECS Fargate outline)

For a clinic's real production traffic (not just a demo), ECS Fargate is
the natural next step up from a single VM:

1. **RDS for PostgreSQL** (multi-AZ once volume justifies it) and
   **ElastiCache for Redis** — replace the `postgres`/`redis` services
   entirely; point `POSTGRES_HOST`/`REDIS_URL` at their endpoints.
2. **ECR**: `docker build -f docker/Dockerfile --target prod -t <repo>:latest . && docker push`.
3. **ECS Fargate services**, one task definition per role (`backend`,
   `worker`, `beat`), each running the same image with a different
   container command — mirrors the `docker-compose.prod.yml` command
   overrides directly.
4. **Application Load Balancer** in front of the `backend` service's
   target group, health check path `/readyz/`, ACM-issued TLS certificate
   — this replaces nginx's job (TLS termination + routing) at the
   infrastructure layer, so the `nginx` container is not deployed on ECS.
5. **CloudWatch Logs** via the `awslogs` log driver on each task
   definition — no code changes needed, since everything already logs
   JSON to stdout.
6. **Secrets Manager** or **SSM Parameter Store** for `.env` values,
   referenced from the task definition rather than baked into the image.
7. **EventBridge Scheduler** (or just let the `beat` service run
   continuously as its own always-on Fargate task, which is simpler and
   is what this project assumes) drives the periodic PMS-sync sweep.

## Rolling back

Every service here is stateless except Postgres/Redis — rolling back a
bad deploy is "redeploy the previous image tag," full stop. Never
`docker compose down -v` in production (`-v` deletes the Postgres/Redis
volumes — see the very first line of `docker/postgres/README.md`).
