from django.contrib import admin

from apps.patients.models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "phone_number",
        "preferred_language",
        "home_branch",
        "source",
        "is_active",
    )
    list_filter = ("preferred_language", "source", "home_branch", "is_active", "gender")
    search_fields = ("first_name", "last_name", "phone_number", "email", "cliniko_patient_id")
    readonly_fields = ("id", "created_at", "updated_at")
    ordering = ("last_name", "first_name")
