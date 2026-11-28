"""File and storage administration."""

from django.contrib import admin

from .models import File, FileComment, FileFavorite, FileMetadata, FileVersion, Folder, StorageUsage


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ("name", "workspace", "parent", "is_deleted", "created_at")
    list_filter = ("is_deleted",)
    search_fields = ("name", "workspace__name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(File)
class FileAdmin(admin.ModelAdmin):
    list_display = ("name", "workspace", "folder", "size_bytes", "mime_type", "is_deleted", "updated_at")
    list_filter = ("is_deleted", "extension", "mime_type")
    search_fields = ("name", "checksum_sha256", "workspace__name")
    readonly_fields = ("storage_key", "checksum_sha256", "created_at", "updated_at")


@admin.register(FileVersion)
class FileVersionAdmin(admin.ModelAdmin):
    list_display = ("file", "version_number", "size_bytes", "created_by", "created_at")
    search_fields = ("file__name", "checksum_sha256")
    readonly_fields = ("storage_key", "checksum_sha256", "created_at")


@admin.register(FileMetadata)
class FileMetadataAdmin(admin.ModelAdmin):
    list_display = ("file", "title", "language", "page_count", "updated_at")
    search_fields = ("file__name", "title", "description")


@admin.register(FileComment)
class FileCommentAdmin(admin.ModelAdmin):
    list_display = ("file", "author", "created_at")
    search_fields = ("file__name", "body", "author__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(FileFavorite)
class FileFavoriteAdmin(admin.ModelAdmin):
    list_display = ("file", "user", "created_at")
    search_fields = ("file__name", "user__email")
    readonly_fields = ("created_at",)


@admin.register(StorageUsage)
class StorageUsageAdmin(admin.ModelAdmin):
    list_display = ("workspace", "current_file_bytes", "version_bytes", "file_count", "folder_count", "updated_at")
    readonly_fields = ("updated_at",)
