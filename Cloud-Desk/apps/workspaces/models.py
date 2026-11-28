"""Workspace and membership models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class WorkspaceRole(models.TextChoices):
    OWNER = "owner", "Owner"
    ADMIN = "admin", "Admin"
    EDITOR = "editor", "Editor"
    VIEWER = "viewer", "Viewer"


class Workspace(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True)
    description = models.TextField(blank=True, default="")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_workspaces")
    quota_bytes = models.PositiveBigIntegerField(default=10 * 1024 * 1024 * 1024)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        indexes = [models.Index(fields=("owner", "is_active"))]

    def __str__(self) -> str:
        return self.name

    @property
    def used_bytes(self) -> int:
        usage = getattr(self, "storage_usage", None)
        return usage.current_file_bytes if usage else 0

    @property
    def available_bytes(self) -> int:
        return max(0, self.quota_bytes - self.used_bytes)


class WorkspaceMember(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="workspace_memberships")
    role = models.CharField(max_length=16, choices=WorkspaceRole.choices, default=WorkspaceRole.VIEWER)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workspace_invitations",
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("workspace", "user"), name="uniq_workspace_member")]
        indexes = [models.Index(fields=("user", "role"))]

    def __str__(self) -> str:
        return f"{self.user.email} in {self.workspace.name}"

    @property
    def can_write(self) -> bool:
        return self.role in {WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR}

    @property
    def can_manage(self) -> bool:
        return self.role in {WorkspaceRole.OWNER, WorkspaceRole.ADMIN}
