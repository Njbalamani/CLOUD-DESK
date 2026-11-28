"""Serializers for sharing links, permissions and access events."""

from __future__ import annotations

from rest_framework import serializers

from apps.sharing.models import FilePermission, SharingEvent, SharingLink


class SharingLinkSerializer(serializers.ModelSerializer):
    is_valid = serializers.ReadOnlyField()
    is_expired = serializers.ReadOnlyField()
    read_only = serializers.ReadOnlyField()
    file_name = serializers.CharField(source="file.name", read_only=True)

    class Meta:
        model = SharingLink
        fields = (
            "id",
            "file",
            "file_name",
            "workspace",
            "label",
            "permission",
            "read_only",
            "is_valid",
            "is_expired",
            "expires_at",
            "max_views",
            "max_downloads",
            "view_count",
            "download_count",
            "revoked",
            "revoked_at",
            "created_at",
            "last_accessed_at",
        )
        read_only_fields = fields


class FilePermissionSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    is_active = serializers.ReadOnlyField()

    class Meta:
        model = FilePermission
        fields = (
            "id",
            "file",
            "user",
            "user_email",
            "permission",
            "is_active",
            "expires_at",
            "revoked",
            "granted_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class SharingEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SharingEvent
        fields = (
            "id",
            "link",
            "file",
            "actor",
            "event_type",
            "ip_address",
            "metadata",
            "created_at",
        )
        read_only_fields = fields
