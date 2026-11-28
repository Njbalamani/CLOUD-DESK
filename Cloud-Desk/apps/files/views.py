"""File, folder, version, preview, recovery and storage API endpoints."""

from __future__ import annotations

import io
import zipfile
from urllib.parse import quote

from django.db import transaction
from django.http import FileResponse, HttpResponse
from rest_framework.response import Response
from rest_framework.status import HTTP_201_CREATED, HTTP_204_NO_CONTENT
from rest_framework.views import APIView

from apps.audit.context import log_action
from apps.core.analytics import recompute_usage
from apps.core.api import q_search, workspace_from_request
from apps.core.exceptions import ForbiddenError, NotFoundError
from apps.core.pagination import CloudDeskPagination
from apps.core.permissions import (
    accessible_files,
    accessible_workspaces,
    can_delete_file,
    can_manage_file,
    is_workspace_member,
)
from apps.files.models import File, FileComment, FileFavorite, FileVersion, Folder
from apps.files.serializers import (
    FileCommentSerializer,
    FileMetadataSerializer,
    FileSerializer,
    FileVersionSerializer,
    FolderSerializer,
    StorageUsageSerializer,
)
from apps.files.services import (
    delete_file,
    delete_folder,
    get_file_or_error,
    get_folder_or_error,
    move_file,
    move_folder,
    purge_file,
    read_file,
    rename_file,
    rename_folder,
    restore_file,
    restore_folder,
    restore_version,
    update_metadata,
    upload_file,
)
from apps.sharing.services import files_shared_with


def _visible_file(user, file_id, *, include_deleted=False):
    if include_deleted:
        file = File.objects.filter(pk=file_id, is_deleted=True).first()
        if not file or not (can_manage_file(user, file) or file.uploaded_by_id == user.pk):
            raise ForbiddenError("You cannot recover this file")
        return file
    file = accessible_files(user).filter(pk=file_id).first()
    if not file:
        raise NotFoundError("File not found")
    return file


def _file_response(data: bytes, file: File, *, inline: bool = False) -> FileResponse:
    response = FileResponse(io.BytesIO(data), content_type=file.mime_type)
    disposition = "inline" if inline else "attachment"
    response["Content-Disposition"] = f'{disposition}; filename="{quote(file.name)}"'
    response["Content-Length"] = str(len(data))
    response["X-Content-Type-Options"] = "nosniff"
    return response


class FolderListCreateView(APIView):
    def get(self, request):
        workspace = workspace_from_request(request, required=False)
        folders = Folder.objects.filter(is_deleted=False, workspace__in=accessible_workspaces(request.user))
        if workspace:
            folders = folders.filter(workspace=workspace)
        parent_id = request.query_params.get("parent_id")
        folders = folders.filter(parent_id=parent_id) if parent_id else folders.filter(parent__isnull=True)
        serializer = FolderSerializer(folders.select_related("workspace"), many=True)
        return Response(serializer.data)

    def post(self, request):
        from apps.files.services import create_folder

        workspace = workspace_from_request(request)
        folder = create_folder(
            request.user,
            workspace,
            name=request.data.get("name", ""),
            parent_id=request.data.get("parent_id"),
        )
        return Response(FolderSerializer(folder).data, status=HTTP_201_CREATED)


class FolderDetailView(APIView):
    def get(self, request, pk):
        folder = get_folder_or_error(request.user, pk)
        return Response(FolderSerializer(folder).data)

    def patch(self, request, pk):
        folder = get_folder_or_error(request.user, pk)
        if "name" in request.data:
            folder = rename_folder(request.user, folder, request.data["name"])
        if "parent_id" in request.data:
            folder = move_folder(request.user, folder, request.data["parent_id"])
        return Response(FolderSerializer(folder).data)

    def delete(self, request, pk):
        folder = delete_folder(request.user, get_folder_or_error(request.user, pk))
        return Response(FolderSerializer(folder).data)


class FileListCreateView(APIView):
    def get(self, request):
        workspace = workspace_from_request(request, required=False)
        files = accessible_files(request.user).select_related(
            "workspace", "folder", "uploaded_by", "current_version", "metadata_record"
        )
        if workspace:
            files = files.filter(workspace=workspace)
        folder_id = request.query_params.get("folder_id")
        if folder_id:
            files = files.filter(folder_id=folder_id)
        file_type = request.query_params.get("file_type")
        if file_type:
            files = files.filter(extension__in=[f".{ext.lstrip('.').lower()}" for ext in file_type.split(",")])
        files = q_search(files, request.query_params.get("search"))
        paginator = CloudDeskPagination()
        page = paginator.paginate_queryset(files, request)
        return paginator.paginated_response(FileSerializer(page or [], many=True, context={"request": request}).data)

    def post(self, request):
        workspace = workspace_from_request(request)
        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response({"file": ["This field is required"]}, status=400)
        existing_file = None
        if request.data.get("file_id"):
            existing_file = get_file_or_error(request.user, request.data["file_id"])
        file, version, created = upload_file(
            request.user,
            workspace,
            uploaded,
            folder_id=request.data.get("folder_id"),
            name=request.data.get("name"),
            existing_file=existing_file,
            change_note=request.data.get("change_note", ""),
        )
        return Response(
            {
                "file": FileSerializer(file, context={"request": request}).data,
                "version": FileVersionSerializer(version).data,
                "created": created,
            },
            status=HTTP_201_CREATED,
        )


class FileDetailView(APIView):
    def get(self, request, pk):
        return Response(FileSerializer(_visible_file(request.user, pk), context={"request": request}).data)

    def patch(self, request, pk):
        file = _visible_file(request.user, pk)
        if "name" in request.data:
            file = rename_file(request.user, file, request.data["name"])
        if "folder_id" in request.data:
            file = move_file(request.user, file, request.data["folder_id"])
        return Response(FileSerializer(file, context={"request": request}).data)

    def delete(self, request, pk):
        file = _visible_file(request.user, pk)
        if not can_delete_file(request.user, file):
            raise ForbiddenError("You cannot delete this file")
        delete_file(request.user, file)
        return Response(status=HTTP_204_NO_CONTENT)


class FileDownloadView(APIView):
    def get(self, request, pk):
        file = _visible_file(request.user, pk)
        return _file_response(read_file(file, request.user, reason="downloaded"), file)


class FilePreviewView(APIView):
    def get(self, request, pk):
        file = _visible_file(request.user, pk)
        data = read_file(file, request.user, reason="previewed")
        if file.is_pdf or file.is_image:
            return _file_response(data, file, inline=True)
        if file.is_textual:
            return HttpResponse(data, content_type=file.mime_type or "text/plain")
        return _file_response(data, file, inline=True)


class FileVersionListView(APIView):
    def get(self, request, pk):
        file = _visible_file(request.user, pk)
        versions = file.versions.select_related("created_by")
        return Response(FileVersionSerializer(versions, many=True).data)


class FileVersionRestoreView(APIView):
    def post(self, request, pk, version_id):
        file = _visible_file(request.user, pk)
        version = FileVersion.objects.filter(pk=version_id, file=file).first()
        if not version:
            raise NotFoundError("Version not found")
        restored = restore_version(request.user, file, version)
        return Response(FileVersionSerializer(restored).data, status=HTTP_201_CREATED)


class FileCommentListCreateView(APIView):
    def get(self, request, pk):
        file = _visible_file(request.user, pk)
        comments = file.comments.select_related("author").order_by("created_at")
        return Response(FileCommentSerializer(comments, many=True).data)

    def post(self, request, pk):
        file = _visible_file(request.user, pk)
        body = str(request.data.get("body", "")).strip()
        if not body or len(body) > 5000:
            return Response({"body": "Comment must contain 1 to 5000 characters"}, status=400)
        comment = FileComment.objects.create(file=file, author=request.user, body=body)
        log_action(
            request.user,
            "file.comment_created",
            workspace=file.workspace,
            file=file,
            target_type="file_comment",
            target_id=comment.pk,
        )
        return Response(FileCommentSerializer(comment).data, status=HTTP_201_CREATED)


class FileCommentDetailView(APIView):
    def delete(self, request, pk, comment_id):
        file = _visible_file(request.user, pk)
        comment = FileComment.objects.filter(pk=comment_id, file=file).first()
        if not comment:
            raise NotFoundError("Comment not found")
        if comment.author_id != request.user.pk and not can_manage_file(request.user, file):
            raise ForbiddenError("You cannot delete this comment")
        log_action(
            request.user,
            "file.comment_deleted",
            workspace=file.workspace,
            file=file,
            target_type="file_comment",
            target_id=comment.pk,
            severity="warning",
        )
        comment.delete()
        return Response(status=HTTP_204_NO_CONTENT)


class FileMetadataView(APIView):
    def get(self, request, pk):
        file = _visible_file(request.user, pk)
        metadata, _ = file.metadata_record, None
        from apps.files.models import FileMetadata

        metadata = getattr(file, "metadata_record", None) or FileMetadata.objects.create(file=file)
        return Response(FileMetadataSerializer(metadata).data)

    def patch(self, request, pk):
        file = _visible_file(request.user, pk)
        metadata = update_metadata(
            request.user,
            file,
            title=request.data.get("title"),
            description=request.data.get("description"),
            tags=request.data.get("tags"),
            custom_metadata=request.data.get("custom_metadata"),
        )
        return Response(FileMetadataSerializer(metadata).data)


class FavoriteListView(APIView):
    def get(self, request):
        files = File.objects.filter(favorites__user=request.user, is_deleted=False).select_related(
            "workspace", "folder", "uploaded_by"
        )
        files = q_search(files, request.query_params.get("search"))
        paginator = CloudDeskPagination()
        page = paginator.paginate_queryset(files, request)
        return paginator.paginated_response(FileSerializer(page or [], many=True, context={"request": request}).data)


class FavoriteToggleView(APIView):
    def get(self, request, pk):
        file = _visible_file(request.user, pk)
        favorite = FileFavorite.objects.filter(file=file, user=request.user).exists()
        return Response({"favorite": favorite})

    def post(self, request, pk):
        file = _visible_file(request.user, pk)
        favorite = FileFavorite.objects.filter(file=file, user=request.user).first()
        if favorite:
            favorite.delete()
            created = False
        else:
            FileFavorite.objects.create(file=file, user=request.user)
            created = True
        log_action(
            request.user,
            "file.favorite_toggled",
            workspace=file.workspace,
            file=file,
            target_type="file",
            target_id=file.pk,
            metadata={"favorite": created},
        )
        return Response({"favorite": created})


class BulkDownloadView(APIView):
    def post(self, request):
        ids = list(dict.fromkeys(request.data.get("ids") or []))
        if not ids or len(ids) > 50:
            return Response({"ids": "Provide between 1 and 50 file IDs"}, status=400)
        files = [_visible_file(request.user, file_id) for file_id in ids]
        if sum(file.size_bytes for file in files) > 200 * 1024 * 1024:
            return Response({"detail": "Bulk download is limited to 200 MB"}, status=400)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file in files:
                archive.writestr(file.name, read_file(file, request.user, reason="bulk_downloaded"))
        response = HttpResponse(buffer.getvalue(), content_type="application/zip")
        response["Content-Disposition"] = 'attachment; filename="clouddesk-files.zip"'
        return response


class BulkOperationView(APIView):
    @transaction.atomic
    def post(self, request):
        ids = list(dict.fromkeys(request.data.get("ids") or []))
        action = request.data.get("action")
        if not ids or len(ids) > 100 or action not in {"trash", "move"}:
            return Response({"detail": "Provide 1-100 IDs and action 'trash' or 'move'"}, status=400)
        files = [_visible_file(request.user, file_id) for file_id in ids]
        if action == "trash":
            for file in files:
                if not can_delete_file(request.user, file):
                    raise ForbiddenError(f"You cannot delete {file.name}")
                delete_file(request.user, file)
        else:
            folder_id = request.data.get("folder_id") or None
            for file in files:
                move_file(request.user, file, folder_id)
        return Response({"updated": len(files), "action": action})


class FileSearchView(APIView):
    def get(self, request):
        files = accessible_files(request.user).select_related("workspace", "folder", "metadata_record")
        files = q_search(files, request.query_params.get("q", ""))
        paginator = CloudDeskPagination()
        page = paginator.paginate_queryset(files, request)
        return paginator.paginated_response(FileSerializer(page or [], many=True, context={"request": request}).data)


class SharedWithMeView(APIView):
    def get(self, request):
        files = files_shared_with(request.user).select_related("workspace", "folder", "uploaded_by")
        files = q_search(files, request.query_params.get("search"))
        paginator = CloudDeskPagination()
        page = paginator.paginate_queryset(files, request)
        return paginator.paginated_response(FileSerializer(page or [], many=True, context={"request": request}).data)


class RecentFilesView(APIView):
    def get(self, request):
        workspace = workspace_from_request(request, required=False)
        files = accessible_files(request.user).select_related("workspace", "folder")[:20]
        if workspace:
            files = (
                accessible_files(request.user).filter(workspace=workspace).select_related("workspace", "folder")[:20]
            )
        return Response(FileSerializer(files, many=True, context={"request": request}).data)


class TrashView(APIView):
    def get(self, request):
        workspace = workspace_from_request(request, required=False)
        workspaces = accessible_workspaces(request.user)
        files = File.objects.filter(is_deleted=True, workspace__in=workspaces)
        folders = Folder.objects.filter(is_deleted=True, workspace__in=workspaces)
        if workspace:
            files = files.filter(workspace=workspace)
            folders = folders.filter(workspace=workspace)
        return Response(
            {
                "files": FileSerializer(
                    files.select_related("workspace"), many=True, context={"request": request}
                ).data,
                "folders": FolderSerializer(folders.select_related("workspace"), many=True).data,
            }
        )


class RestoreItemView(APIView):
    def post(self, request):
        item_type = request.data.get("item_type", "file")
        item_id = request.data.get("id")
        if item_type == "folder":
            folder = Folder.objects.filter(pk=item_id, is_deleted=True).first()
            if not folder or not is_workspace_member(request.user, folder.workspace):
                raise NotFoundError("Folder not found")
            return Response(FolderSerializer(restore_folder(request.user, folder)).data)
        file = _visible_file(request.user, item_id, include_deleted=True)
        return Response(FileSerializer(restore_file(request.user, file), context={"request": request}).data)


class PurgeFileView(APIView):
    def delete(self, request, pk):
        file = _visible_file(request.user, pk, include_deleted=True)
        purge_file(request.user, file)
        return Response(status=HTTP_204_NO_CONTENT)


class StorageUsageView(APIView):
    def get(self, request):
        workspace = workspace_from_request(request)
        if not is_workspace_member(request.user, workspace):
            raise ForbiddenError("You cannot view storage usage")
        usage = recompute_usage(workspace, notify=False)
        return Response(StorageUsageSerializer(usage).data)


class AuditDownloadView(APIView):
    def post(self, request, pk):
        file = _visible_file(request.user, pk)
        log_action(
            request.user,
            "file.download_audit",
            workspace=file.workspace,
            file=file,
            target_type="file",
            target_id=file.pk,
            metadata=request.data.get("metadata", {}),
        )
        return Response({"detail": "Download recorded"})
