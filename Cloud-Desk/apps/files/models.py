"""File, folder, version, metadata and storage accounting models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.workspaces.models import Workspace


class Folder(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="folders")
    parent = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="children")
    name = models.CharField(max_length=255)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="folders_created"
    )
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="folders_deleted",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "parent", "name"),
                condition=Q(is_deleted=False),
                name="uniq_active_folder_path",
            ),
            models.CheckConstraint(condition=~Q(parent=models.F("id")), name="folder_cannot_parent_itself"),
        ]
        indexes = [models.Index(fields=("workspace", "parent", "is_deleted"))]

    def __str__(self) -> str:
        return self.name

    @property
    def path(self) -> str:
        names = [self.name]
        parent = self.parent
        seen = {self.pk}
        while parent and parent.pk not in seen:
            seen.add(parent.pk)
            names.append(parent.name)
            parent = parent.parent
        return "/".join(reversed(names))


class File(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="files")
    folder = models.ForeignKey(Folder, on_delete=models.CASCADE, null=True, blank=True, related_name="files")
    name = models.CharField(max_length=255)
    storage_key = models.CharField(max_length=512, unique=True)
    mime_type = models.CharField(max_length=150, default="application/octet-stream")
    extension = models.CharField(max_length=16, default="")
    size_bytes = models.PositiveBigIntegerField(default=0)
    checksum_sha256 = models.CharField(max_length=64, db_index=True)
    current_version = models.ForeignKey(
        "FileVersion", on_delete=models.SET_NULL, null=True, blank=True, related_name="current_for"
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="files_uploaded"
    )
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="files_deleted",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "folder", "name"),
                condition=Q(is_deleted=False),
                name="uniq_active_file_path",
            )
        ]
        indexes = [
            models.Index(fields=("workspace", "folder", "is_deleted")),
            models.Index(fields=("mime_type",)),
            models.Index(fields=("name",)),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_image(self) -> bool:
        return self.mime_type.startswith("image/")

    @property
    def is_pdf(self) -> bool:
        return self.mime_type == "application/pdf" or self.extension == ".pdf"

    @property
    def is_textual(self) -> bool:
        return self.mime_type.startswith("text/") or self.extension in {
            ".txt",
            ".md",
            ".csv",
            ".log",
            ".json",
            ".xml",
            ".yaml",
            ".yml",
        }


class FileVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    storage_key = models.CharField(max_length=512, unique=True)
    size_bytes = models.PositiveBigIntegerField(default=0)
    checksum_sha256 = models.CharField(max_length=64)
    mime_type = models.CharField(max_length=150, default="application/octet-stream")
    change_note = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="versions_uploaded"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-version_number",)
        constraints = [models.UniqueConstraint(fields=("file", "version_number"), name="uniq_file_version_number")]

    def __str__(self) -> str:
        return f"{self.file.name} v{self.version_number}"


class FileMetadata(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.OneToOneField(File, on_delete=models.CASCADE, related_name="metadata_record")
    title = models.CharField(max_length=300, blank=True, default="")
    description = models.TextField(blank=True, default="")
    language = models.CharField(max_length=16, blank=True, default="")
    page_count = models.PositiveIntegerField(null=True, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    tags = models.JSONField(default=list, blank=True)
    custom_metadata = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "file metadata"

    def __str__(self) -> str:
        return f"Metadata for {self.file.name}"


class FileComment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="file_comments"
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at",)
        indexes = [models.Index(fields=("file", "created_at"))]

    def __str__(self) -> str:
        return f"Comment on {self.file.name}"


class FileFavorite(models.Model):
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="favorites")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="file_favorites")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [models.UniqueConstraint(fields=("file", "user"), name="uniq_file_favorite")]

    def __str__(self) -> str:
        return f"{self.user.email} favorites {self.file.name}"


class StorageUsage(models.Model):
    workspace = models.OneToOneField(Workspace, on_delete=models.CASCADE, related_name="storage_usage")
    current_file_bytes = models.PositiveBigIntegerField(default=0)
    version_bytes = models.PositiveBigIntegerField(default=0)
    file_count = models.PositiveIntegerField(default=0)
    folder_count = models.PositiveIntegerField(default=0)
    shared_file_count = models.PositiveIntegerField(default=0)
    last_alert_percent = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "storage usages"

    def __str__(self) -> str:
        return f"{self.workspace.name}: {self.current_file_bytes} bytes"

    @property
    def available_bytes(self) -> int:
        return max(0, self.workspace.quota_bytes - self.current_file_bytes)

    @property
    def used_percent(self) -> float:
        if self.workspace.quota_bytes <= 0:
            return 0.0
        return min(100.0, self.current_file_bytes / self.workspace.quota_bytes * 100)
