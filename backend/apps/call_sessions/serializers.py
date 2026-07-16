from rest_framework import serializers

from apps.call_sessions.models import CallbackRequest, CallSession, ConversationState


class ConversationStateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConversationState
        fields = ["id", "state", "checkpoint_sequence", "last_tool_called", "updated_at"]
        read_only_fields = fields


class CallSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CallSession
        fields = [
            "id",
            "retell_call_id",
            "branch",
            "patient",
            "direction",
            "from_number",
            "to_number",
            "status",
            "detected_language",
            "outcome",
            "started_at",
            "ended_at",
            "duration_seconds",
            "disconnection_reason",
            "was_dropped",
            "resumed_from",
            "recording_url",
            "turn_count",
            "asr_latency_ms_avg",
            "llm_latency_ms_avg",
            "tts_latency_ms_avg",
        ]
        read_only_fields = fields


class CallSessionDetailSerializer(CallSessionSerializer):
    conversation_state = ConversationStateSerializer(read_only=True)

    class Meta(CallSessionSerializer.Meta):
        fields = [*CallSessionSerializer.Meta.fields, "transcript", "conversation_state"]
        read_only_fields = fields


class CallbackRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = CallbackRequest
        fields = [
            "id",
            "patient",
            "phone_number",
            "branch",
            "reason",
            "notes",
            "preferred_window_start",
            "preferred_window_end",
            "status",
            "attempts",
            "last_attempted_at",
            "assigned_to",
            "created_at",
        ]
        read_only_fields = ["id", "attempts", "last_attempted_at", "created_at"]
