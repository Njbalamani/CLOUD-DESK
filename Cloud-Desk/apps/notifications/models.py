"""User notifications."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.files.models import File
from apps.workspaces.models import Workspace


class NotificationType(models.TextChoices):
    SHARED = "shared", "File shared"
    UPLOAD = "upload", "Upload complete"
    STORAGE_ALERT = "storage_alert", "Storage limit alert"
    DOCUMENT_UPDATED = "document_updated", "Document updated"
    ACCESS = "access", "Access event"
    AI_READY = "ai_ready", "AI analysis ready"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications"
    )
    file = models.ForeignKey(File, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications")
    notification_type = models.CharField(max_length=24, choices=NotificationType.choices)
    title = models.CharField(max_length=180)
    message = models.TextField(blank=True, default="")
    payload = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("recipient", "is_read", "created_at"))]

    def __str__(self) -> str:
        return self.title

    def mark_read(self) -> None:
        from django.utils import timezone

        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=["is_read", "read_at"])
