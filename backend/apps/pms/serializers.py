from rest_framework import serializers

from apps.pms.models import PMSSync


class PMSSyncSerializer(serializers.ModelSerializer):
    target_model = serializers.CharField(source="content_type.model", read_only=True)

    class Meta:
        model = PMSSync
        fields = [
            "id",
            "provider",
            "direction",
            "target_model",
            "object_id",
            "remote_id",
            "status",
            "attempts",
            "max_attempts",
            "last_attempted_at",
            "next_retry_at",
            "last_error",
            "created_at",
        ]
        read_only_fields = fields
