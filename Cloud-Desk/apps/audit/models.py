"""Immutable audit trail of security-relevant actions."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.files.models import File
from apps.workspaces.models import Workspace


class AuditSeverity(models.TextChoices):
    INFO = "info", "Info"
    WARNING = "warning", "Warning"
    CRITICAL = "critical", "Critical"


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    workspace = models.ForeignKey(
        Workspace, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs"
    )
    file = models.ForeignKey(File, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs")
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=80, blank=True, default="")
    target_id = models.CharField(max_length=80, blank=True, default="")
    severity = models.CharField(max_length=16, choices=AuditSeverity.choices, default=AuditSeverity.INFO)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name_plural = "audit logs"
        indexes = [
            models.Index(fields=("actor", "action", "created_at")),
            models.Index(fields=("workspace", "created_at")),
        ]

    def __str__(self) -> str:
        actor = self.actor.email if self.actor else "anonymous"
        return f"{self.action} by {actor}"
