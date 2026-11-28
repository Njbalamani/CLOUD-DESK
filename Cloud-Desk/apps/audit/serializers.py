"""Audit log serializer."""

from rest_framework import serializers

from apps.audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True)
    workspace_name = serializers.CharField(source="workspace.name", read_only=True)
    file_name = serializers.CharField(source="file.name", read_only=True)

    class Meta:
        model = AuditLog
        fields = (
            "id",
            "actor",
            "actor_email",
            "workspace",
            "workspace_name",
            "file",
            "file_name",
            "action",
            "target_type",
            "target_id",
            "severity",
            "ip_address",
            "user_agent",
            "metadata",
            "created_at",
        )
        read_only_fields = fields
