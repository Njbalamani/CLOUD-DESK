"""Domain services for folders, files, uploads, versions and recovery."""

from __future__ import annotations

import hashlib
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit.context import log_action
from apps.core.exceptions import ConflictError, ForbiddenError, NotFoundError, QuotaExceededError
from apps.core.notifications import NotificationType, notify, notify_workspace_members
from apps.core.permissions import (
    can_delete_file,
    can_edit_file,
    can_manage_file,
    can_manage_workspace,
    can_view_file,
    can_write_workspace,
)
from apps.core.security import sanitize_filename, validate_upload
from apps.core.storage import build_storage_key, read_bytes, write_stream
from apps.files.models import File, FileMetadata, FileVersion, Folder, StorageUsage
from apps.workspaces.models import Workspace, WorkspaceMember, WorkspaceRole


def get_workspace_or_error(user, workspace_id) -> Workspace:
    workspace = Workspace.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        raise NotFoundError("Workspace not found")
    from apps.core.permissions import is_workspace_member

    if not is_workspace_member(user, workspace):
        raise ForbiddenError("You do not have access to this workspace")
    return workspace


def create_workspace(user, *, name: str, description: str = "", quota_bytes: int | None = None) -> Workspace:
    name = sanitize_filename(name)[:150]
    base_slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in name).strip("-") or "workspace"
    slug = base_slug
    suffix = 1
    while Workspace.objects.filter(slug=slug).exists():
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    with transaction.atomic():
        workspace = Workspace.objects.create(
            name=name,
            slug=slug,
            description=description,
            owner=user,
            quota_bytes=quota_bytes or settings.DEFAULT_WORKSPACE_QUOTA_BYTES,
        )
        WorkspaceMember.objects.create(workspace=workspace, user=user, role=WorkspaceRole.OWNER, invited_by=user)
        StorageUsage.objects.create(workspace=workspace)
    log_action(user, "workspace.created", workspace=workspace, target_type="workspace", target_id=workspace.pk)
    return workspace


def add_workspace_member(actor, workspace, user, role: str) -> WorkspaceMember:
    if not can_manage_workspace(actor, workspace):
        raise ForbiddenError("Only workspace admins can manage members")
    if role not in WorkspaceRole.values:
        raise ValidationError("Invalid workspace role")
    if role == WorkspaceRole.OWNER and workspace.owner_id != actor.pk:
        raise ForbiddenError("Only the workspace owner can assign the owner role")
    member, created = WorkspaceMember.objects.update_or_create(
        workspace=workspace, user=user, defaults={"role": role, "invited_by": actor}
    )
    log_action(
        actor,
        "workspace.member_added",
        workspace=workspace,
        target_type="user",
        target_id=user.pk,
        metadata={"role": role, "created": created},
    )
    notify(
        user,
        NotificationType.ACCESS,
        "Workspace access granted",
        f"You now have {role} access to {workspace.name}.",
        workspace=workspace,
    )
    return member


def get_folder_or_error(user, folder_id, workspace=None) -> Folder:
    folder = Folder.objects.select_related("workspace").filter(pk=folder_id).first()
    if not folder or folder.is_deleted:
        raise NotFoundError("Folder not found")
    if workspace and folder.workspace_id != workspace.pk:
        raise NotFoundError("Folder does not belong to this workspace")
    from apps.core.permissions import is_workspace_member

    if not is_workspace_member(user, folder.workspace):
        raise ForbiddenError("You do not have access to this folder")
    return folder


def _ensure_parent(user, workspace, parent_id):
    if not parent_id:
        return None
    parent = get_folder_or_error(user, parent_id, workspace=workspace)
    return parent


def _folder_name_available(workspace, parent, name, exclude=None):
    query = Folder.objects.filter(workspace=workspace, parent=parent, name__iexact=name, is_deleted=False)
    if exclude:
        query = query.exclude(pk=exclude.pk)
    return not query.exists()


def create_folder(user, workspace, *, name: str, parent_id=None) -> Folder:
    if not can_write_workspace(user, workspace):
        raise ForbiddenError("You cannot create folders in this workspace")
    name = sanitize_filename(name)
    parent = _ensure_parent(user, workspace, parent_id)
    if not _folder_name_available(workspace, parent, name):
        raise ConflictError("A folder with that name already exists here")
    folder = Folder.objects.create(workspace=workspace, parent=parent, name=name, created_by=user)
    StorageUsage.objects.get_or_create(workspace=workspace)
    log_action(user, "folder.created", workspace=workspace, target_type="folder", target_id=folder.pk)
    return folder


def rename_folder(user, folder, name: str) -> Folder:
    if not can_write_workspace(user, folder.workspace):
        raise ForbiddenError("You cannot rename folders in this workspace")
    name = sanitize_filename(name)
    if folder.parent and folder.parent.id == folder.id:
        raise ValidationError("Invalid folder hierarchy")
    if not _folder_name_available(folder.workspace, folder.parent, name, exclude=folder):
        raise ConflictError("A folder with that name already exists here")
    old_name = folder.name
    folder.name = name
    folder.save(update_fields=["name", "updated_at"])
    log_action(
        user,
        "folder.renamed",
        workspace=folder.workspace,
        target_type="folder",
        target_id=folder.pk,
        metadata={"from": old_name, "to": name},
    )
    return folder


def _is_descendant(folder, candidate_parent) -> bool:
    current = candidate_parent
    seen = set()
    while current and current.pk not in seen:
        if current.pk == folder.pk:
            return True
        seen.add(current.pk)
        current = current.parent
    return False


def move_folder(user, folder, target_parent_id) -> Folder:
    if not can_write_workspace(user, folder.workspace):
        raise ForbiddenError("You cannot move folders in this workspace")
    target = _ensure_parent(user, folder.workspace, target_parent_id)
    if target and (target.pk == folder.pk or _is_descendant(folder, target)):
        raise ValidationError("A folder cannot be moved inside itself")
    if not _folder_name_available(folder.workspace, target, folder.name, exclude=folder):
        raise ConflictError("A folder with that name already exists in the destination")
    folder.parent = target
    folder.save(update_fields=["parent", "updated_at"])
    log_action(user, "folder.moved", workspace=folder.workspace, target_type="folder", target_id=folder.pk)
    return folder


@transaction.atomic
def delete_folder(user, folder) -> Folder:
    if not can_write_workspace(user, folder.workspace):
        raise ForbiddenError("You cannot delete folders in this workspace")
    folder.is_deleted = True
    folder.deleted_at = timezone.now()
    folder.deleted_by = user
    folder.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at"])
    log_action(user, "folder.deleted", workspace=folder.workspace, target_type="folder", target_id=folder.pk)
    return folder


@transaction.atomic
def restore_folder(user, folder) -> Folder:
    if not can_write_workspace(user, folder.workspace):
        raise ForbiddenError("You cannot restore folders in this workspace")
    if _is_descendant(folder, folder.parent):
        raise ValidationError("Cannot restore a folder into its own subtree")
    if not _folder_name_available(folder.workspace, folder.parent, folder.name, exclude=folder):
        raise ConflictError("Another active folder uses that name")
    folder.is_deleted = False
    folder.deleted_at = None
    folder.deleted_by = None
    folder.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at"])
    log_action(user, "folder.restored", workspace=folder.workspace, target_type="folder", target_id=folder.pk)
    return folder


def get_file_or_error(user, file_id, *, include_deleted=False) -> File:
    file = File.objects.select_related("workspace", "folder", "current_version").filter(pk=file_id).first()
    if not file or (file.is_deleted and not include_deleted):
        raise NotFoundError("File not found")
    return file


def _check_quota(workspace, additional_bytes: int) -> None:
    from apps.core.analytics import recompute_usage

    usage = recompute_usage(workspace, notify=False)
    if usage.current_file_bytes + additional_bytes > workspace.quota_bytes:
        raise QuotaExceededError(
            "Workspace storage quota exceeded",
            details={
                "used_bytes": usage.current_file_bytes,
                "additional_bytes": additional_bytes,
                "quota_bytes": workspace.quota_bytes,
            },
        )


def _name_available(workspace, folder, name, exclude=None):
    query = File.objects.filter(workspace=workspace, folder=folder, name__iexact=name, is_deleted=False)
    if exclude:
        query = query.exclude(pk=exclude.pk)
    return not query.exists()


def _dispatch_extraction(file: File, version: FileVersion) -> None:
    supported = file.is_textual or file.is_pdf or file.mime_type.startswith("image/")
    supported = supported or file.extension in {".docx", ".doc", ".rtf", ".xlsx", ".xls", ".pptx", ".ppt"}
    if not supported:
        return
    from apps.files.tasks import process_document_extraction

    args = (str(file.pk), str(version.pk))
    if settings.CELERY_TASK_ALWAYS_EAGER:
        process_document_extraction(*args)
    else:
        process_document_extraction.delay(*args)


@transaction.atomic
def upload_file(
    user,
    workspace,
    uploaded,
    *,
    folder_id=None,
    name=None,
    existing_file=None,
    change_note: str = "",
) -> tuple[File, FileVersion, bool]:
    """Upload a new file or a new version of an existing file.

    Returns ``(file, version, created)``.
    """
    if not can_write_workspace(user, workspace):
        raise ForbiddenError("You cannot upload to this workspace")
    metadata = validate_upload(uploaded, name)
    folder = _ensure_parent(user, workspace, folder_id)
    file = existing_file
    created = file is None
    if file:
        if file.workspace_id != workspace.pk or file.is_deleted:
            raise NotFoundError("File not found in this workspace")
        if not can_edit_file(user, file):
            raise ForbiddenError("You cannot upload a new version of this file")
        display_name = metadata["name"]
    else:
        display_name = metadata["name"]
        if not _name_available(workspace, folder, display_name):
            raise ConflictError("A file with that name already exists here")
    _check_quota(workspace, metadata["size"] if created else max(0, metadata["size"] - file.size_bytes))
    file_pk = file.pk if file else uuid.uuid4()
    version_pk = uuid.uuid4()
    storage_key = build_storage_key(workspace.pk, file_pk, version_pk, metadata["extension"])
    try:
        saved_key, size, checksum = write_stream(uploaded, storage_key)
    except Exception:
        raise
    with transaction.atomic():
        if created:
            file = File.objects.create(
                id=file_pk,
                workspace=workspace,
                folder=folder,
                name=display_name,
                storage_key=saved_key,
                mime_type=metadata["mime_type"],
                extension=metadata["extension"],
                size_bytes=size,
                checksum_sha256=checksum,
                uploaded_by=user,
            )
            FileMetadata.objects.create(file=file, title=display_name)
        last = file.versions.order_by("-version_number").first()
        version = FileVersion.objects.create(
            id=version_pk,
            file=file,
            version_number=(last.version_number + 1) if last else 1,
            storage_key=saved_key,
            size_bytes=size,
            checksum_sha256=checksum,
            mime_type=metadata["mime_type"],
            change_note=change_note,
            created_by=user,
        )
        file.storage_key = saved_key
        file.mime_type = metadata["mime_type"]
        file.extension = metadata["extension"]
        file.size_bytes = size
        file.checksum_sha256 = checksum
        file.current_version = version
        file.name = display_name
        file.save(
            update_fields=[
                "storage_key",
                "mime_type",
                "extension",
                "size_bytes",
                "checksum_sha256",
                "current_version",
                "name",
                "updated_at",
            ]
        )
    from apps.core.analytics import recompute_usage

    recompute_usage(workspace)
    action = "file.uploaded" if created else "file.version_uploaded"
    log_action(
        user,
        action,
        workspace=workspace,
        file=file,
        target_type="file",
        target_id=file.pk,
        metadata={"version": version.version_number, "size_bytes": size},
    )
    if created:
        notify_workspace_members(
            workspace,
            NotificationType.UPLOAD,
            "New document uploaded",
            f"{user.display_name} uploaded {file.name}.",
            file=file,
        )
    else:
        notify_workspace_members(
            workspace,
            NotificationType.DOCUMENT_UPDATED,
            "Document updated",
            f"{user.display_name} uploaded version {version.version_number} of {file.name}.",
            file=file,
        )
    _dispatch_extraction(file, version)
    return file, version, created


def read_file(file: File, user=None, *, reason="download") -> bytes:
    if user and not can_view_file(user, file):
        raise ForbiddenError("You do not have permission to view this file")
    data = read_bytes(file.storage_key)
    log_action(
        user,
        f"file.{reason}",
        workspace=file.workspace,
        file=file,
        target_type="file",
        target_id=file.pk,
        metadata={"size_bytes": len(data)},
    )
    return data


@transaction.atomic
def rename_file(user, file, name: str) -> File:
    if not can_edit_file(user, file):
        raise ForbiddenError("You cannot rename this file")
    name = sanitize_filename(name)
    if not _name_available(file.workspace, file.folder, name, exclude=file):
        raise ConflictError("A file with that name already exists here")
    old = file.name
    file.name = name
    file.save(update_fields=["name", "updated_at"])
    metadata, _ = FileMetadata.objects.get_or_create(file=file)
    if not metadata.title or metadata.title == old:
        metadata.title = name
        metadata.save(update_fields=["title", "updated_at"])
    log_action(
        user,
        "file.renamed",
        workspace=file.workspace,
        file=file,
        target_type="file",
        target_id=file.pk,
        metadata={"from": old, "to": name},
    )
    return file


@transaction.atomic
def move_file(user, file, folder_id) -> File:
    if not can_edit_file(user, file):
        raise ForbiddenError("You cannot move this file")
    folder = _ensure_parent(user, file.workspace, folder_id)
    if not _name_available(file.workspace, folder, file.name, exclude=file):
        raise ConflictError("A file with that name already exists in the destination")
    file.folder = folder
    file.save(update_fields=["folder", "updated_at"])
    log_action(user, "file.moved", workspace=file.workspace, file=file, target_type="file", target_id=file.pk)
    return file


@transaction.atomic
def delete_file(user, file) -> File:
    if not can_delete_file(user, file):
        raise ForbiddenError("You cannot delete this file")
    file.is_deleted = True
    file.deleted_at = timezone.now()
    file.deleted_by = user
    file.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at"])
    from apps.core.analytics import recompute_usage

    recompute_usage(file.workspace)
    log_action(user, "file.deleted", workspace=file.workspace, file=file, target_type="file", target_id=file.pk)
    return file


@transaction.atomic
def restore_file(user, file) -> File:
    if not can_manage_file(user, file):
        raise ForbiddenError("Only managers can restore deleted files")
    if not _name_available(file.workspace, file.folder, file.name, exclude=file):
        raise ConflictError("Another active file uses that name")
    file.is_deleted = False
    file.deleted_at = None
    file.deleted_by = None
    file.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at"])
    from apps.core.analytics import recompute_usage

    recompute_usage(file.workspace)
    log_action(user, "file.restored", workspace=file.workspace, file=file, target_type="file", target_id=file.pk)
    return file


def purge_file(user, file) -> None:
    if not can_manage_file(user, file):
        raise ForbiddenError("Only managers can permanently delete files")
    if not file.is_deleted:
        raise ConflictError("Move the file to trash before purging it")
    from django.core.files.storage import default_storage

    keys = list(file.versions.values_list("storage_key", flat=True))
    for key in keys:
        default_storage.delete(key)
    file_pk = file.pk
    workspace = file.workspace
    log_action(
        user,
        "file.purged",
        workspace=workspace,
        file=file,
        target_type="file",
        target_id=file_pk,
        metadata={"deleted_objects": len(keys)},
    )
    file.delete()
    from apps.core.analytics import recompute_usage

    recompute_usage(workspace)


@transaction.atomic
def restore_version(user, file, version) -> FileVersion:
    if not can_edit_file(user, file):
        raise ForbiddenError("You cannot restore versions of this file")
    if version.file_id != file.pk:
        raise NotFoundError("Version does not belong to this file")
    data = read_bytes(version.storage_key)
    from django.core.files.base import ContentFile

    max_number = file.versions.aggregate(max_number=Max("version_number"))["max_number"] or 0
    new_version_pk = uuid.uuid4()
    key = build_storage_key(file.workspace_id, file.pk, new_version_pk, file.extension)
    from django.core.files.storage import default_storage

    saved_key = default_storage.save(key, ContentFile(data))
    restored = FileVersion.objects.create(
        id=new_version_pk,
        file=file,
        version_number=max_number + 1,
        storage_key=saved_key,
        size_bytes=len(data),
        checksum_sha256=hashlib.sha256(data).hexdigest(),
        mime_type=version.mime_type,
        change_note=f"Restored from version {version.version_number}",
        created_by=user,
    )
    file.storage_key = saved_key
    file.size_bytes = len(data)
    file.checksum_sha256 = restored.checksum_sha256
    file.current_version = restored
    file.save(update_fields=["storage_key", "size_bytes", "checksum_sha256", "current_version", "updated_at"])
    from apps.core.analytics import recompute_usage

    recompute_usage(file.workspace)
    log_action(
        user,
        "file.version_restored",
        workspace=file.workspace,
        file=file,
        target_type="file_version",
        target_id=restored.pk,
        metadata={"restored_from": version.version_number},
    )
    return restored


@transaction.atomic
def update_metadata(user, file, *, title=None, description=None, tags=None, custom_metadata=None) -> FileMetadata:
    if not can_edit_file(user, file):
        raise ForbiddenError("You cannot edit this file's metadata")
    metadata, _ = FileMetadata.objects.get_or_create(file=file)
    if title is not None:
        metadata.title = sanitize_filename(title)[:300]
    if description is not None:
        metadata.description = description[:5000]
    if tags is not None:
        metadata.tags = tags
    if custom_metadata is not None:
        metadata.custom_metadata = custom_metadata
    metadata.save()
    log_action(
        user,
        "file.metadata_updated",
        workspace=file.workspace,
        file=file,
        target_type="file_metadata",
        target_id=metadata.pk,
    )
    return metadata
