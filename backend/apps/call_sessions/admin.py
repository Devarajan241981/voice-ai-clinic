from django.contrib import admin

from apps.call_sessions.models import CallbackRequest, CallSession, ConversationState


class ConversationStateInline(admin.StackedInline):
    model = ConversationState
    extra = 0
    readonly_fields = (
        "id",
        "checkpoint_sequence",
        "last_tool_called",
        "state",
        "created_at",
        "updated_at",
    )
    can_delete = False


@admin.register(CallSession)
class CallSessionAdmin(admin.ModelAdmin):
    list_display = (
        "retell_call_id",
        "branch",
        "patient",
        "direction",
        "status",
        "detected_language",
        "outcome",
        "started_at",
    )
    list_filter = ("status", "direction", "detected_language", "outcome", "branch", "was_dropped")
    search_fields = (
        "retell_call_id",
        "from_number",
        "to_number",
        "patient__first_name",
        "patient__last_name",
    )
    readonly_fields = ("id", "created_at", "updated_at")
    date_hierarchy = "started_at"
    inlines = [ConversationStateInline]
    ordering = ("-started_at",)


@admin.register(CallbackRequest)
class CallbackRequestAdmin(admin.ModelAdmin):
    list_display = (
        "phone_number",
        "patient",
        "branch",
        "reason",
        "status",
        "attempts",
        "created_at",
    )
    list_filter = ("status", "reason", "branch")
    search_fields = ("phone_number", "patient__first_name", "patient__last_name")
    readonly_fields = ("id", "created_at", "updated_at")
    ordering = ("-created_at",)
