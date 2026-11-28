"""Notification serializer."""

from rest_framework import serializers

from apps.notifications.models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    workspace_name = serializers.CharField(source="workspace.name", read_only=True)
    file_name = serializers.CharField(source="file.name", read_only=True)

    class Meta:
        model = Notification
        fields = (
            "id",
            "recipient",
            "workspace",
            "workspace_name",
            "file",
            "file_name",
            "notification_type",
            "title",
            "message",
            "payload",
            "is_read",
            "read_at",
            "created_at",
        )
        read_only_fields = fields
