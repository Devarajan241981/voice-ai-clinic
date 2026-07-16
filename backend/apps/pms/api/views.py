from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.models import StaffRole
from apps.common.permissions import HasScopedRole
from apps.pms.models import PMSSync, SyncStatus
from apps.pms.serializers import PMSSyncSerializer
from apps.pms.tasks import sync_record_to_pms


class PMSSyncViewSet(viewsets.ReadOnlyModelViewSet):
    """Ops visibility into the Cliniko sync outbox, plus a manual-retry action for admins."""

    queryset = PMSSync.objects.select_related("content_type").order_by("-created_at")
    serializer_class = PMSSyncSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["provider", "direction", "status"]
    ordering_fields = ["created_at", "next_retry_at"]
    permission_classes = [HasScopedRole]
    allowed_roles = [StaffRole.ADMIN, StaffRole.BRANCH_MANAGER]

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        sync_job = self.get_object()
        sync_job.status = SyncStatus.PENDING
        sync_job.next_retry_at = None
        sync_job.save(update_fields=["status", "next_retry_at"])
        sync_record_to_pms.delay(str(sync_job.id))
        return Response(PMSSyncSerializer(sync_job).data)
