# Postgres notes

Plain `postgres:16` (official image) — no custom Dockerfile needed.

## Extensions

`btree_gist` is enabled by a Django migration
(`backend/apps/appointments/migrations/0001_enable_btree_gist.py`), not by
an init script here — it's part of the schema, so it lives with the
schema. It's a *trusted* extension as of Postgres 13+, so the app's own
database role (the owner of `POSTGRES_DB`) can install it without
superuser privileges; nothing extra to configure in this image.

## Backups

Not handled by docker-compose — this is a stateful production database,
and `docker-compose down -v` deleting patient/appointment data would be a
disaster. Use your hosting provider's managed backup feature:

- **Render/Railway managed Postgres**: automatic daily backups + point-in-time recovery, enabled by default on paid tiers.
- **AWS RDS**: enable automated backups (`--backup-retention-period`) and consider a read replica once call volume justifies it.
- **Self-hosted**: schedule `pg_dump` to object storage (S3-compatible) via a cron job outside this compose stack — do not rely on the `postgres_data` Docker volume as your only copy.

## Connection pooling

The Django app pools connections at the ORM level (see
`backend/config/settings/base.py`'s `DATABASES.OPTIONS.pool`) via
psycopg3's native pool — no PgBouncer needed at this scale. If you
outgrow it (many backend replicas each holding `max_size` connections),
add PgBouncer in transaction-pooling mode between the app and Postgres
rather than raising Postgres's `max_connections` indefinitely.
