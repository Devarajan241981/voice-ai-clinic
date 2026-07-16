# syntax=docker/dockerfile:1
# Multi-stage build for the Django backend — shared by the `backend`,
# `worker`, and `beat` services in docker-compose. `dev` gives hot-reload
# for local work; `prod` is a slim, non-root runtime image for everything
# else (Render/Railway/AWS/self-hosted).

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r /app/requirements.txt

COPY backend /app/backend
COPY docker/backend/entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

WORKDIR /app/backend

# ---------------------------------------------------------------------------
FROM base AS dev

# Dev-only tooling not needed at runtime in prod (django-extensions, etc.)
# is already covered by requirements.txt — this stage just changes CMD and
# keeps the image "as installed" for docker-compose bind mounts to layer on.
ENV DJANGO_SETTINGS_MODULE=config.settings.dev
EXPOSE 8000
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

# ---------------------------------------------------------------------------
FROM base AS prod

ENV DJANGO_SETTINGS_MODULE=config.settings.prod

RUN addgroup --system app && adduser --system --ingroup app app \
    && mkdir -p /app/backend/staticfiles /app/backend/mediafiles \
    && chown -R app:app /app

USER app

EXPOSE 8000
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "4", \
     "--threads", "2", \
     "--timeout", "60", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
