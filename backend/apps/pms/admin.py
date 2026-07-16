from django.contrib import admin

from apps.pms.models import PMSSync


@admin.register(PMSSync)
class PMSSyncAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "provider",
        "direction",
        "content_type",
        "object_id",
        "status",
        "attempts",
        "next_retry_at",
    )
    list_filter = ("provider", "direction", "status", "content_type")
    search_fields = ("remote_id", "idempotency_key", "object_id")
    readonly_fields = ("id", "created_at", "updated_at", "request_payload", "response_payload")
    ordering = ("-created_at",)

    actions = ["retry_selected"]

    @admin.action(description="Retry selected sync jobs now")
    def retry_selected(self, request, queryset):
        from apps.pms.models import SyncStatus
        from apps.pms.tasks import sync_record_to_pms

        for sync_job in queryset:
            sync_job.status = SyncStatus.PENDING
            sync_job.next_retry_at = None
            sync_job.save(update_fields=["status", "next_retry_at"])
            sync_record_to_pms.delay(str(sync_job.id))
