from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.call_sessions.models import CallbackRequest, CallbackStatus, CallSession
from apps.call_sessions.serializers import (
    CallbackRequestSerializer,
    CallSessionDetailSerializer,
    CallSessionSerializer,
)
from apps.common.models import StaffRole
from apps.common.permissions import HasScopedRole


class CallSessionViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only: `CallSession` rows are only ever written by the voice
    webhook layer (`apps.voice`) as calls happen in real time. Staff can
    observe call history/transcripts here but never edit them.
    """

    queryset = CallSession.objects.select_related("branch", "patient").order_by("-started_at")
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = [
        "branch",
        "status",
        "direction",
        "detected_language",
        "outcome",
        "was_dropped",
    ]
    ordering_fields = ["started_at", "duration_seconds"]
    permission_classes = [HasScopedRole]
    allowed_roles = [StaffRole.FRONT_DESK, StaffRole.BRANCH_MANAGER, StaffRole.ADMIN]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return CallSessionDetailSerializer
        return CallSessionSerializer


class CallbackRequestViewSet(viewsets.ModelViewSet):
    queryset = CallbackRequest.objects.select_related("patient", "branch", "assigned_to").order_by(
        "-created_at"
    )
    serializer_class = CallbackRequestSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["status", "reason", "branch", "assigned_to"]
    ordering_fields = ["created_at", "preferred_window_start"]
    permission_classes = [HasScopedRole]
    allowed_roles = [StaffRole.FRONT_DESK, StaffRole.BRANCH_MANAGER, StaffRole.ADMIN]
    http_method_names = ["get", "post", "patch", "head", "options"]

    @action(detail=True, methods=["post"])
    def mark_completed(self, request, pk=None):
        callback = self.get_object()
        callback.status = CallbackStatus.COMPLETED
        callback.last_attempted_at = timezone.now()
        callback.save(update_fields=["status", "last_attempted_at"])
        return Response(CallbackRequestSerializer(callback).data)

    @action(detail=True, methods=["post"])
    def assign_to_me(self, request, pk=None):
        from apps.common.models import StaffProfile

        callback = self.get_object()
        callback.assigned_to = StaffProfile.objects.filter(user=request.user).first()
        callback.status = CallbackStatus.SCHEDULED
        callback.save(update_fields=["assigned_to", "status"])
        return Response(CallbackRequestSerializer(callback).data)
