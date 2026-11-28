"""Controlled sharing links, explicit file permissions and sharing activity."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone

from apps.files.models import File
from apps.workspaces.models import Workspace


class PermissionLevel(models.TextChoices):
    VIEW = "view", "View"
    COMMENT = "comment", "Comment"
    EDIT = "edit", "Edit"
    MANAGE = "manage", "Manage"


class SharingLink(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="sharing_links")
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="sharing_links")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="sharing_links_created"
    )
    label = models.CharField(max_length=150, blank=True, default="")
    token_hash = models.CharField(max_length=128, unique=True, db_index=True)
    permission = models.CharField(max_length=16, choices=PermissionLevel.choices, default=PermissionLevel.VIEW)
    password_hash = models.CharField(max_length=256, blank=True, default="")
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    max_views = models.PositiveIntegerField(default=0)
    max_downloads = models.PositiveIntegerField(default=0)
    view_count = models.PositiveIntegerField(default=0)
    download_count = models.PositiveIntegerField(default=0)
    revoked = models.BooleanField(default=False)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_accessed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("file", "revoked", "expires_at"))]

    def __str__(self) -> str:
        return self.label or f"Link for {self.file.name}"

    @property
    def is_expired(self) -> bool:
        return bool(self.expires_at and self.expires_at <= timezone.now())

    @property
    def is_valid(self) -> bool:
        if self.revoked or self.is_expired or self.file.is_deleted:
            return False
        if self.max_views and self.view_count >= self.max_views:
            return False
        if self.max_downloads and self.download_count >= self.max_downloads:
            return False
        return True

    @property
    def read_only(self) -> bool:
        return self.permission == PermissionLevel.VIEW

    def check_password(self, raw_password: str | None) -> bool:
        if not self.password_hash:
            return True
        if not raw_password:
            return False
        return check_password(raw_password, self.password_hash)

    def set_password(self, raw_password: str | None) -> None:
        self.password_hash = make_password(raw_password) if raw_password else ""

    def revoke(self) -> None:
        self.revoked = True
        self.revoked_at = timezone.now()
        self.save(
            update_fields=["revoked", "revoked_at", "updated_at"]
            if hasattr(self, "updated_at")
            else ["revoked", "revoked_at"]
        )


class FilePermission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="permissions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="file_permissions")
    permission = models.CharField(max_length=16, choices=PermissionLevel.choices, default=PermissionLevel.VIEW)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="file_permissions_granted",
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [models.UniqueConstraint(fields=("file", "user"), name="uniq_file_user_permission")]
        indexes = [models.Index(fields=("user", "revoked"))]

    def __str__(self) -> str:
        return f"{self.user.email}: {self.permission} on {self.file.name}"

    @property
    def is_active(self) -> bool:
        if self.revoked:
            return False
        return not (self.expires_at and self.expires_at <= timezone.now())


class SharingEvent(models.Model):
    class EventType(models.TextChoices):
        CREATED = "created", "Created"
        ACCESSED = "accessed", "Accessed"
        DOWNLOADED = "downloaded", "Downloaded"
        REVOKED = "revoked", "Revoked"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    link = models.ForeignKey(SharingLink, on_delete=models.CASCADE, null=True, blank=True, related_name="events")
    file = models.ForeignKey(File, on_delete=models.CASCADE, null=True, blank=True, related_name="sharing_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    event_type = models.CharField(max_length=16, choices=EventType.choices)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("link", "event_type"))]

    def __str__(self) -> str:
        return f"{self.event_type} on {self.file.name}"
