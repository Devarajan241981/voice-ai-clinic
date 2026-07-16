from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.appointments.models import Appointment, PerformedByType
from apps.appointments.serializers import (
    AppointmentHistorySerializer,
    AppointmentSerializer,
    BookAppointmentRequestSerializer,
    CancelAppointmentRequestSerializer,
    RescheduleAppointmentRequestSerializer,
)
from apps.appointments.services.booking_service import book_appointment
from apps.appointments.services.cancellation_service import cancel_appointment
from apps.appointments.services.reschedule_service import reschedule_appointment
from apps.branches.models import Branch
from apps.common.models import StaffRole
from apps.common.permissions import HasScopedRole
from apps.doctors.models import Doctor
from apps.patients.models import Patient


class AppointmentViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read is a plain `ReadOnlyModelViewSet` — every state-changing operation
    (booking, rescheduling, cancelling) is a dedicated action that delegates
    to `apps.appointments.services`, never to a generic `update()`. This is
    the "business rules live in services, not controllers" boundary made
    concrete: there is no code path in this view that mutates an
    `Appointment` directly.
    """

    queryset = Appointment.objects.select_related("patient", "doctor", "branch").order_by(
        "-start_time"
    )
    serializer_class = AppointmentSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["patient", "doctor", "branch", "status", "booking_channel"]
    ordering_fields = ["start_time", "created_at"]
    permission_classes = [HasScopedRole]
    allowed_roles = [
        StaffRole.FRONT_DESK,
        StaffRole.BRANCH_MANAGER,
        StaffRole.ADMIN,
        StaffRole.DOCTOR,
    ]

    @action(detail=False, methods=["post"])
    def book(self, request):
        payload = BookAppointmentRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        appointment = book_appointment(
            patient=get_object_or_404(Patient, pk=data["patient_id"]),
            doctor=get_object_or_404(Doctor, pk=data["doctor_id"]),
            branch=get_object_or_404(Branch, pk=data["branch_id"]),
            start_time=data["start_time"],
            end_time=data["end_time"],
            reason_for_visit=data.get("reason_for_visit", ""),
            is_follow_up=data.get("is_follow_up", False),
            booking_channel="front_desk",
            performed_by_type=PerformedByType.STAFF,
            performed_by_identifier=request.user.get_username(),
        )
        return Response(AppointmentSerializer(appointment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def reschedule(self, request, pk=None):
        appointment = self.get_object()
        payload = RescheduleAppointmentRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        new_appointment = reschedule_appointment(
            appointment=appointment,
            new_start_time=data["new_start_time"],
            new_end_time=data["new_end_time"],
            reason=data.get("reason", ""),
            performed_by_type=PerformedByType.STAFF,
            performed_by_identifier=request.user.get_username(),
        )
        return Response(AppointmentSerializer(new_appointment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        appointment = self.get_object()
        payload = CancelAppointmentRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        cancelled = cancel_appointment(
            appointment=appointment,
            reason=data.get("reason", ""),
            cancelled_by=data["cancelled_by"],
            performed_by_type=PerformedByType.STAFF,
            performed_by_identifier=request.user.get_username(),
        )
        return Response(AppointmentSerializer(cancelled).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        appointment = self.get_object()
        entries = appointment.history.order_by("-created_at")
        return Response(AppointmentHistorySerializer(entries, many=True).data)
