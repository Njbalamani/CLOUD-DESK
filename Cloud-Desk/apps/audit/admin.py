"""Read-only audit administration."""

from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "actor", "severity", "workspace", "file")
    list_filter = ("severity", "action")
    search_fields = ("action", "actor__email", "target_id")
    date_hierarchy = "created_at"
    readonly_fields = (
        "actor",
        "workspace",
        "file",
        "action",
        "target_type",
        "target_id",
        "severity",
        "ip_address",
        "user_agent",
        "metadata",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
