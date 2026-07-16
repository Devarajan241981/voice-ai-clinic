from rest_framework import serializers

from apps.appointments.models import Appointment, AppointmentHistory, CancelledByType
from apps.doctors.serializers import DoctorSerializer
from apps.patients.serializers import PatientSerializer


class AppointmentHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = AppointmentHistory
        fields = [
            "id",
            "action",
            "changes",
            "performed_by_type",
            "performed_by_identifier",
            "reason",
            "created_at",
        ]
        read_only_fields = fields


class AppointmentSerializer(serializers.ModelSerializer):
    patient_detail = PatientSerializer(source="patient", read_only=True)
    doctor_detail = DoctorSerializer(source="doctor", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "patient",
            "patient_detail",
            "doctor",
            "doctor_detail",
            "branch",
            "start_time",
            "end_time",
            "status",
            "reason_for_visit",
            "is_follow_up",
            "booking_channel",
            "cancelled_at",
            "cancellation_reason",
            "cancelled_by",
            "notes",
            "version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "cancelled_at",
            "cancellation_reason",
            "cancelled_by",
            "version",
            "created_at",
            "updated_at",
        ]


class BookAppointmentRequestSerializer(serializers.Serializer):
    patient_id = serializers.UUIDField()
    doctor_id = serializers.UUIDField()
    branch_id = serializers.UUIDField()
    start_time = serializers.DateTimeField()
    end_time = serializers.DateTimeField()
    reason_for_visit = serializers.CharField(max_length=500, required=False, allow_blank=True)
    is_follow_up = serializers.BooleanField(required=False, default=False)


class RescheduleAppointmentRequestSerializer(serializers.Serializer):
    new_start_time = serializers.DateTimeField()
    new_end_time = serializers.DateTimeField()
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)


class CancelAppointmentRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)
    cancelled_by = serializers.ChoiceField(
        choices=CancelledByType.choices, default=CancelledByType.STAFF
    )
