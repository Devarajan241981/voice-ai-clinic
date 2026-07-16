from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets

from apps.common.models import StaffRole
from apps.common.permissions import HasScopedRole
from apps.patients.models import Patient
from apps.patients.serializers import PatientSerializer


class PatientViewSet(viewsets.ModelViewSet):
    """
    Staff-facing patient directory (front desk / admin dashboard). This is
    NOT how the voice AI reads or writes patient data — that always goes
    through `apps.voice.tools`, never this REST surface, per the "AI must
    never access the database directly" rule; this API exists purely for
    human staff.
    """

    queryset = Patient.objects.select_related("home_branch").order_by("last_name", "first_name")
    serializer_class = PatientSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["is_active", "preferred_language", "home_branch"]
    search_fields = ["first_name", "last_name", "phone_number", "email"]
    ordering_fields = ["last_name", "created_at"]
    permission_classes = [HasScopedRole]
    allowed_roles = [StaffRole.FRONT_DESK, StaffRole.BRANCH_MANAGER, StaffRole.ADMIN]

    def get_permissions(self):
        if self.action == "destroy":
            self.allowed_roles = [StaffRole.ADMIN]
        return super().get_permissions()

    def perform_destroy(self, instance: Patient) -> None:
        instance.soft_delete()
