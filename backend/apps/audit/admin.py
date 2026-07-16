from django.contrib import admin

from apps.audit.models import AuditLog, ToolExecutionLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("actor_type", "actor_identifier", "action", "ip_address", "created_at")
    list_filter = ("actor_type", "action")
    search_fields = ("actor_identifier", "action", "request_id", "ip_address")
    readonly_fields = [f.name for f in AuditLog._meta.fields]
    ordering = ("-created_at",)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(ToolExecutionLog)
class ToolExecutionLogAdmin(admin.ModelAdmin):
    list_display = ("tool_name", "call_session", "status", "latency_ms", "created_at")
    list_filter = ("tool_name", "status")
    search_fields = ("call_session__retell_call_id", "idempotency_key", "retell_invocation_id")
    readonly_fields = [f.name for f in ToolExecutionLog._meta.fields]
    ordering = ("-created_at",)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
