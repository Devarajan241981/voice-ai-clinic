from __future__ import annotations

import structlog
from django.core.cache import cache
from django.db import connection
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

logger = structlog.get_logger(__name__)


class HealthCheckView(APIView):
    """Liveness probe — process is up and can serve HTTP. No dependency checks."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request: Request) -> Response:
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class ReadinessCheckView(APIView):
    """
    Readiness probe — checks the dependencies the app cannot function
    without: PostgreSQL and Redis. Used by the Docker/orchestrator health
    check and by the load balancer before routing traffic to a container.
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request: Request) -> Response:
        checks = {"database": self._check_database(), "cache": self._check_cache()}
        healthy = all(checks.values())
        return Response(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    @staticmethod
    def _check_database() -> bool:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            return True
        except Exception:
            logger.exception("readiness_check_database_failed")
            return False

    @staticmethod
    def _check_cache() -> bool:
        try:
            probe_key = "readiness:probe"
            cache.set(probe_key, "1", timeout=5)
            return cache.get(probe_key) == "1"
        except Exception:
            logger.exception("readiness_check_cache_failed")
            return False
