"""Sharing administration."""

from django.contrib import admin

from .models import FilePermission, SharingEvent, SharingLink


@admin.register(SharingLink)
class SharingLinkAdmin(admin.ModelAdmin):
    list_display = ("file", "permission", "expires_at", "view_count", "download_count", "revoked", "created_at")
    list_filter = ("permission", "revoked")
    search_fields = ("file__name", "label", "token_hash")
    readonly_fields = ("token_hash", "created_at", "last_accessed_at")


@admin.register(FilePermission)
class FilePermissionAdmin(admin.ModelAdmin):
    list_display = ("file", "user", "permission", "revoked", "expires_at")
    list_filter = ("permission", "revoked")
    search_fields = ("file__name", "user__email")


@admin.register(SharingEvent)
class SharingEventAdmin(admin.ModelAdmin):
    list_display = ("file", "link", "event_type", "actor", "ip_address", "created_at")
    list_filter = ("event_type",)
    search_fields = ("file__name", "actor__email", "ip_address")
    readonly_fields = ("created_at",)
