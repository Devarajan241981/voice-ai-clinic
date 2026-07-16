from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets

from apps.common.models import StaffRole
from apps.common.permissions import HasScopedRole
from apps.doctors.models import Doctor, DoctorAvailability
from apps.doctors.serializers import (
    DoctorAvailabilitySerializer,
    DoctorDetailSerializer,
    DoctorSerializer,
)


class DoctorViewSet(viewsets.ModelViewSet):
    queryset = Doctor.objects.select_related("department").order_by("last_name", "first_name")
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["department", "is_active", "is_accepting_new_patients"]
    search_fields = ["first_name", "last_name", "registration_number"]
    ordering_fields = ["last_name", "years_of_experience", "created_at"]
    permission_classes = [HasScopedRole]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return DoctorDetailSerializer
        return DoctorSerializer

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.allowed_roles = [StaffRole.ADMIN, StaffRole.BRANCH_MANAGER]
        return super().get_permissions()

    def perform_destroy(self, instance: Doctor) -> None:
        instance.soft_delete()


class DoctorAvailabilityViewSet(viewsets.ModelViewSet):
    queryset = DoctorAvailability.objects.select_related("doctor", "branch").order_by(
        "doctor_id", "weekday", "start_time"
    )
    serializer_class = DoctorAvailabilitySerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["doctor", "branch", "availability_type", "weekday", "is_active"]
    permission_classes = [HasScopedRole]

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.allowed_roles = [StaffRole.ADMIN, StaffRole.BRANCH_MANAGER]
        return super().get_permissions()

    def perform_destroy(self, instance: DoctorAvailability) -> None:
        instance.soft_delete()
