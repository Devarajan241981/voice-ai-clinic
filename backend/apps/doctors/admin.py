from django.contrib import admin

from apps.doctors.models import Doctor, DoctorAvailability


class DoctorAvailabilityInline(admin.TabularInline):
    model = DoctorAvailability
    extra = 0
    fields = (
        "branch",
        "availability_type",
        "weekday",
        "specific_date",
        "start_time",
        "end_time",
        "slot_duration_minutes",
        "is_active",
    )


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "department",
        "designation",
        "registration_number",
        "is_accepting_new_patients",
        "is_active",
    )
    list_filter = ("department", "is_active", "is_accepting_new_patients", "languages_spoken")
    search_fields = ("first_name", "last_name", "registration_number", "designation")
    readonly_fields = ("id", "slug", "created_at", "updated_at")
    inlines = [DoctorAvailabilityInline]
    ordering = ("last_name", "first_name")


@admin.register(DoctorAvailability)
class DoctorAvailabilityAdmin(admin.ModelAdmin):
    list_display = (
        "doctor",
        "branch",
        "availability_type",
        "weekday",
        "specific_date",
        "start_time",
        "end_time",
        "is_active",
    )
    list_filter = ("branch", "availability_type", "weekday", "is_active")
    search_fields = ("doctor__first_name", "doctor__last_name")
    readonly_fields = ("id", "created_at", "updated_at")
