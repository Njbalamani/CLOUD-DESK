"""Sharing link, direct permission and public access endpoints."""

from __future__ import annotations

import io
from urllib.parse import quote

from django.http import FileResponse, HttpResponse
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.status import HTTP_201_CREATED, HTTP_204_NO_CONTENT
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api import workspace_from_request
from apps.core.exceptions import NotFoundError
from apps.core.permissions import can_manage_file
from apps.core.storage import read_bytes
from apps.files.models import File
from apps.sharing.models import FilePermission, SharingEvent, SharingLink
from apps.sharing.serializers import FilePermissionSerializer, SharingEventSerializer, SharingLinkSerializer
from apps.sharing.services import (
    create_sharing_link,
    grant_permission,
    record_link_download,
    resolve_link,
    revoke_link,
    revoke_permission,
)


def _managed_link(user, pk):
    link = SharingLink.objects.select_related("file", "workspace").filter(pk=pk).first()
    if not link or not can_manage_file(user, link.file):
        raise NotFoundError("Sharing link not found")
    return link


def _share_password(request):
    return request.headers.get("X-Share-Password") or request.data.get("password")


def _share_context(request):
    x_forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return {
        "ip": x_forwarded.split(",")[0].strip() if x_forwarded else request.META.get("REMOTE_ADDR"),
        "user_agent": request.META.get("HTTP_USER_AGENT", ""),
        "actor": request.user if request.user.is_authenticated else None,
    }


class SharingLinkListCreateView(APIView):
    def get(self, request):
        file_id = request.query_params.get("file_id")
        links = SharingLink.objects.select_related("file", "workspace")
        if file_id:
            links = links.filter(file_id=file_id)
        else:
            workspace = workspace_from_request(request, required=False)
            links = links.filter(workspace=workspace) if workspace else links.none()
        links = links.filter(file__permissions__user=request.user) | links.filter(
            file__workspace__members__user=request.user
        )
        return Response(SharingLinkSerializer(links.distinct(), many=True).data)

    def post(self, request):
        file_id = request.data.get("file_id")
        file = File.objects.filter(pk=file_id, is_deleted=False).first()
        if not file:
            raise NotFoundError("File not found")
        link, raw_token = create_sharing_link(
            request.user,
            file,
            label=request.data.get("label", ""),
            permission=request.data.get("permission", "view"),
            password=request.data.get("password"),
            expires_in_hours=request.data.get("expires_in_hours"),
            max_views=request.data.get("max_views", 0),
            max_downloads=request.data.get("max_downloads", 0),
        )
        payload = SharingLinkSerializer(link).data
        payload["token"] = raw_token
        return Response(payload, status=HTTP_201_CREATED)


class SharingLinkDetailView(APIView):
    def get(self, request, pk):
        return Response(SharingLinkSerializer(_managed_link(request.user, pk)).data)

    def delete(self, request, pk):
        link = revoke_link(request.user, _managed_link(request.user, pk))
        return Response(SharingLinkSerializer(link).data)


class FilePermissionListCreateView(APIView):
    def get(self, request):
        file_id = request.query_params.get("file_id")
        grants = FilePermission.objects.select_related("user", "file")
        if file_id:
            grants = grants.filter(file_id=file_id)
        else:
            grants = grants.filter(user=request.user)
        return Response(FilePermissionSerializer(grants, many=True).data)

    def post(self, request):
        file = File.objects.filter(pk=request.data.get("file_id"), is_deleted=False).first()
        if not file:
            raise NotFoundError("File not found")
        user = User.objects.filter(email=request.data.get("email", "")).first()
        if not user:
            raise NotFoundError("User not found")
        grant = grant_permission(
            request.user,
            file,
            user,
            permission=request.data.get("permission", "view"),
            expires_in_hours=request.data.get("expires_in_hours"),
        )
        return Response(FilePermissionSerializer(grant).data, status=HTTP_201_CREATED)


class FilePermissionDetailView(APIView):
    def delete(self, request, pk):
        grant = FilePermission.objects.filter(pk=pk).first()
        if not grant:
            raise NotFoundError("Permission not found")
        revoke_permission(request.user, grant)
        return Response(status=HTTP_204_NO_CONTENT)


class PublicShareView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, token):
        context = _share_context(request)
        link = resolve_link(token, password=_share_password(request), **context)
        file = link.file
        preview = ""
        if file.is_textual:
            try:
                preview = read_bytes(file.storage_key).decode("utf-8", errors="replace")[:5000]
            except OSError:
                preview = ""
        return Response(
            {
                "file": {
                    "id": str(file.pk),
                    "name": file.name,
                    "mime_type": file.mime_type,
                    "size_bytes": file.size_bytes,
                    "extension": file.extension,
                    "created_at": file.created_at.isoformat(),
                },
                "link": {
                    "permission": link.permission,
                    "read_only": link.read_only,
                    "expires_at": link.expires_at.isoformat() if link.expires_at else None,
                    "max_downloads": link.max_downloads,
                    "download_count": link.download_count,
                },
                "preview": preview,
                "download_url": f"/api/v1/public/shares/{token}/download",
            }
        )


class PublicSharePreviewView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, token):
        context = _share_context(request)
        link = resolve_link(token, password=_share_password(request), **context)
        file = link.file
        data = read_bytes(file.storage_key)
        if file.is_textual:
            return HttpResponse(data, content_type=file.mime_type or "text/plain")
        if file.is_pdf or file.is_image:
            response = FileResponse(io.BytesIO(data), content_type=file.mime_type)
            response["Content-Disposition"] = f'inline; filename="{quote(file.name)}"'
            response["X-Content-Type-Options"] = "nosniff"
            return response
        return HttpResponse(
            "This file type has no inline preview. Use Download instead.",
            content_type="text/plain",
            status=400,
        )


class PublicShareDownloadView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, token):
        context = _share_context(request)
        link = resolve_link(token, password=_share_password(request), **context)
        record_link_download(link, **context)
        data = read_bytes(link.file.storage_key)
        response = FileResponse(io.BytesIO(data), content_type=link.file.mime_type)
        response["Content-Disposition"] = f'attachment; filename="{quote(link.file.name)}"'
        response["Content-Length"] = str(len(data))
        response["X-Content-Type-Options"] = "nosniff"
        return response


class SharingEventListView(APIView):
    def get(self, request):
        file_id = request.query_params.get("file_id")
        events = SharingEvent.objects.select_related("link", "file", "actor")
        if file_id:
            events = events.filter(file_id=file_id, file__permissions__user=request.user)
        else:
            events = events.filter(link__created_by=request.user)
        return Response(SharingEventSerializer(events[:100], many=True).data)
