from rest_framework import serializers

from apps.patients.models import Patient


class PatientSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = Patient
        fields = [
            "id",
            "first_name",
            "last_name",
            "full_name",
            "date_of_birth",
            "gender",
            "phone_number",
            "alternate_phone_number",
            "email",
            "preferred_language",
            "address_line1",
            "address_line2",
            "city",
            "state",
            "postal_code",
            "home_branch",
            "emergency_contact_name",
            "emergency_contact_phone",
            "source",
            "notes",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "source", "created_at", "updated_at"]
