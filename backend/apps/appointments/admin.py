from django.contrib import admin

from apps.appointments.models import Appointment, AppointmentHistory


class AppointmentHistoryInline(admin.TabularInline):
    model = AppointmentHistory
    extra = 0
    fields = ("action", "performed_by_type", "performed_by_identifier", "reason", "created_at")
    readonly_fields = fields
    can_delete = False
    ordering = ("-created_at",)


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "patient",
        "doctor",
        "branch",
        "start_time",
        "status",
        "booking_channel",
    )
    list_filter = ("status", "branch", "booking_channel", "is_follow_up")
    search_fields = (
        "patient__first_name",
        "patient__last_name",
        "patient__phone_number",
        "doctor__first_name",
        "doctor__last_name",
        "cliniko_appointment_id",
        "idempotency_key",
    )
    readonly_fields = ("id", "version", "created_at", "updated_at")
    date_hierarchy = "start_time"
    inlines = [AppointmentHistoryInline]
    ordering = ("-start_time",)


@admin.register(AppointmentHistory)
class AppointmentHistoryAdmin(admin.ModelAdmin):
    list_display = ("appointment", "action", "performed_by_type", "created_at")
    list_filter = ("action", "performed_by_type")
    readonly_fields = ("id", "created_at", "updated_at")
    ordering = ("-created_at",)
