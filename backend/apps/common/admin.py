from django.contrib import admin

from apps.common.models import StaffProfile


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "branch", "created_at")
    list_filter = ("role", "branch")
    search_fields = ("user__username", "user__email", "user__first_name", "user__last_name")
    autocomplete_fields = ("user", "branch")
    readonly_fields = ("id", "created_at", "updated_at")
