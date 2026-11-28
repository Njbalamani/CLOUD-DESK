"""Authentication and profile API endpoints."""

from __future__ import annotations

import json

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.status import HTTP_201_CREATED, HTTP_204_NO_CONTENT
from rest_framework.views import APIView

from apps.accounts.serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    RegisterSerializer,
    UserSerializer,
    WorkspaceSerializer,
)
from apps.audit.context import log_action
from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.core.permissions import accessible_files, accessible_workspaces
from apps.files.models import FileComment
from apps.files.serializers import FileCommentSerializer, FileSerializer
from apps.files.services import create_workspace
from apps.notifications.models import Notification
from apps.notifications.serializers import NotificationSerializer
from apps.sharing.services import files_shared_with


def token_for(user) -> str:
    token, _ = Token.objects.get_or_create(user=user)
    return token.key


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, workspace_name = serializer.create(serializer.validated_data)
        workspace = create_workspace(user, name=workspace_name)
        log_action(user, "user.registered", workspace=workspace, target_type="user", target_id=user.pk)
        return Response(
            {
                "user": UserSerializer(user).data,
                "token": token_for(user),
                "workspace": {"id": str(workspace.pk), "name": workspace.name},
            },
            status=HTTP_201_CREATED,
        )


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        log_action(user, "user.login", target_type="user", target_id=user.pk)
        return Response({"user": UserSerializer(user).data, "token": token_for(user)})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        log_action(request.user, "user.logout", target_type="user", target_id=request.user.pk)
        return Response(status=HTTP_204_NO_CONTENT)


class TokenRotateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        token = Token.objects.create(user=request.user)
        log_action(request.user, "user.token_rotated", target_type="user", target_id=request.user.pk)
        return Response({"token": token.key})


class DataExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        workspaces = accessible_workspaces(request.user)
        files = accessible_files(request.user)
        payload = {
            "exported_at": timezone.now().isoformat(),
            "user": UserSerializer(request.user).data,
            "workspaces": WorkspaceSerializer(workspaces, many=True, context={"request": request}).data,
            "files": FileSerializer(files, many=True, context={"request": request}).data,
            "shared_files": FileSerializer(
                files_shared_with(request.user), many=True, context={"request": request}
            ).data,
            "comments": FileCommentSerializer(
                FileComment.objects.filter(author=request.user).select_related("file", "author"), many=True
            ).data,
            "notifications": NotificationSerializer(
                Notification.objects.filter(recipient=request.user), many=True
            ).data,
            "audit_logs": AuditLogSerializer(AuditLog.objects.filter(actor=request.user), many=True).data,
        }
        response = HttpResponse(json.dumps(payload, indent=2, default=str), content_type="application/json")
        response["Content-Disposition"] = 'attachment; filename="clouddesk-data-export.json"'
        log_action(request.user, "user.data_exported", target_type="user", target_id=request.user.pk)
        return response


class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["old_password"]):
            return Response({"old_password": ["Incorrect password"]}, status=400)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        Token.objects.filter(user=request.user).delete()
        return Response({"detail": "Password changed. Please log in again."})
