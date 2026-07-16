from rest_framework import serializers

from apps.branches.serializers import DepartmentSerializer
from apps.doctors.models import Doctor, DoctorAvailability


class DoctorAvailabilitySerializer(serializers.ModelSerializer):
    class Meta:
        model = DoctorAvailability
        fields = [
            "id",
            "doctor",
            "branch",
            "availability_type",
            "weekday",
            "specific_date",
            "start_time",
            "end_time",
            "slot_duration_minutes",
            "effective_from",
            "effective_to",
            "is_active",
            "notes",
        ]
        read_only_fields = ["id"]

    def validate(self, attrs: dict) -> dict:
        start_time = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end_time = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start_time and end_time and start_time >= end_time:
            raise serializers.ValidationError({"end_time": "end_time must be after start_time."})

        availability_type = attrs.get(
            "availability_type", getattr(self.instance, "availability_type", None)
        )
        weekday = attrs.get("weekday", getattr(self.instance, "weekday", None))
        specific_date = attrs.get("specific_date", getattr(self.instance, "specific_date", None))
        if availability_type == "recurring" and (weekday is None or specific_date is not None):
            raise serializers.ValidationError(
                "Recurring availability requires a weekday and no specific_date."
            )
        if availability_type in {"one_off", "blocked"} and (
            specific_date is None or weekday is not None
        ):
            raise serializers.ValidationError(
                "One-off/blocked availability requires a specific_date and no weekday."
            )
        return attrs


class DoctorSerializer(serializers.ModelSerializer):
    department_detail = DepartmentSerializer(source="department", read_only=True)
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = Doctor
        fields = [
            "id",
            "first_name",
            "last_name",
            "full_name",
            "slug",
            "department",
            "department_detail",
            "registration_number",
            "designation",
            "qualifications",
            "years_of_experience",
            "gender",
            "languages_spoken",
            "bio",
            "consultation_duration_minutes",
            "consultation_fee",
            "is_accepting_new_patients",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "created_at", "updated_at"]


class DoctorDetailSerializer(DoctorSerializer):
    availabilities = DoctorAvailabilitySerializer(many=True, read_only=True)

    class Meta(DoctorSerializer.Meta):
        fields = [*DoctorSerializer.Meta.fields, "availabilities"]
