from django.contrib import admin

from apps.branches.models import Branch, Department


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "city", "phone_number", "is_active", "created_at")
    list_filter = ("is_active", "city", "operates_on_weekends")
    search_fields = ("name", "code", "city", "phone_number", "retell_phone_number")
    readonly_fields = ("id", "slug", "created_at", "updated_at")
    ordering = ("name",)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "cliniko_appointment_type_id", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    readonly_fields = ("id", "slug", "created_at", "updated_at")
    ordering = ("name",)
