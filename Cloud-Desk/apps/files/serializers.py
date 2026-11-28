"""Serializers for folders, files, versions and storage accounting."""

from __future__ import annotations

from rest_framework import serializers

from apps.files.models import File, FileComment, FileMetadata, FileVersion, Folder, StorageUsage


class FolderSerializer(serializers.ModelSerializer):
    path = serializers.ReadOnlyField()
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Folder
        fields = (
            "id",
            "workspace",
            "parent",
            "name",
            "path",
            "item_count",
            "is_deleted",
            "deleted_at",
            "created_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_item_count(self, obj):
        return obj.files.filter(is_deleted=False).count() + obj.children.filter(is_deleted=False).count()


class FileMetadataSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileMetadata
        fields = (
            "title",
            "description",
            "language",
            "page_count",
            "width",
            "height",
            "tags",
            "custom_metadata",
            "updated_at",
        )
        read_only_fields = ("updated_at",)


class FileSerializer(serializers.ModelSerializer):
    uploaded_by_email = serializers.EmailField(source="uploaded_by.email", read_only=True)
    metadata_record = FileMetadataSerializer(read_only=True)
    version_count = serializers.SerializerMethodField()
    is_favorite = serializers.SerializerMethodField()
    is_image = serializers.ReadOnlyField()
    is_pdf = serializers.ReadOnlyField()
    is_textual = serializers.ReadOnlyField()

    class Meta:
        model = File
        fields = (
            "id",
            "workspace",
            "folder",
            "name",
            "extension",
            "mime_type",
            "size_bytes",
            "checksum_sha256",
            "current_version",
            "uploaded_by",
            "uploaded_by_email",
            "metadata_record",
            "version_count",
            "is_favorite",
            "is_image",
            "is_pdf",
            "is_textual",
            "is_deleted",
            "deleted_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_version_count(self, obj):
        return obj.versions.count()

    def get_is_favorite(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        return obj.favorites.filter(user=request.user).exists()


class FileVersionSerializer(serializers.ModelSerializer):
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)

    class Meta:
        model = FileVersion
        fields = (
            "id",
            "file",
            "version_number",
            "size_bytes",
            "checksum_sha256",
            "mime_type",
            "change_note",
            "created_by",
            "created_by_email",
            "created_at",
        )
        read_only_fields = fields


class FileCommentSerializer(serializers.ModelSerializer):
    author_email = serializers.EmailField(source="author.email", read_only=True)
    author_name = serializers.CharField(source="author.display_name", read_only=True)

    class Meta:
        model = FileComment
        fields = (
            "id",
            "file",
            "author",
            "author_email",
            "author_name",
            "body",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class StorageUsageSerializer(serializers.ModelSerializer):
    available_bytes = serializers.ReadOnlyField()
    used_percent = serializers.ReadOnlyField()

    class Meta:
        model = StorageUsage
        fields = (
            "workspace",
            "current_file_bytes",
            "version_bytes",
            "file_count",
            "folder_count",
            "shared_file_count",
            "available_bytes",
            "used_percent",
            "updated_at",
        )
        read_only_fields = fields
