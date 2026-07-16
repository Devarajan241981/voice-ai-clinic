from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets

from apps.branches.models import Branch, Department
from apps.branches.serializers import BranchSerializer, DepartmentSerializer
from apps.common.models import StaffRole
from apps.common.permissions import HasScopedRole


class BranchViewSet(viewsets.ModelViewSet):
    """Staff-facing CRUD for clinic branches. Read is open to any authenticated
    staff role; create/update/delete is restricted to admins."""

    queryset = Branch.objects.order_by("name")
    serializer_class = BranchSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["is_active", "city"]
    search_fields = ["name", "code", "city"]
    ordering_fields = ["name", "created_at"]
    permission_classes = [HasScopedRole]

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.allowed_roles = [StaffRole.ADMIN]
        return super().get_permissions()

    def perform_destroy(self, instance: Branch) -> None:
        instance.soft_delete()


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.order_by("name")
    serializer_class = DepartmentSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["is_active"]
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]
    permission_classes = [HasScopedRole]

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.allowed_roles = [StaffRole.ADMIN]
        return super().get_permissions()

    def perform_destroy(self, instance: Department) -> None:
        instance.soft_delete()
