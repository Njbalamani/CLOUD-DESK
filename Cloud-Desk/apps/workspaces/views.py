"""Workspace and membership API endpoints."""

from __future__ import annotations

from rest_framework.response import Response
from rest_framework.status import HTTP_201_CREATED, HTTP_204_NO_CONTENT
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.serializers import WorkspaceMemberSerializer, WorkspaceSerializer
from apps.core.exceptions import ForbiddenError, NotFoundError
from apps.core.pagination import CloudDeskPagination
from apps.core.permissions import can_manage_workspace, is_workspace_member
from apps.files.services import add_workspace_member, create_workspace
from apps.workspaces.models import Workspace, WorkspaceMember


class WorkspaceListCreateView(APIView):
    def get(self, request):
        from apps.core.permissions import accessible_workspaces

        workspaces = accessible_workspaces(request.user)
        paginator = CloudDeskPagination()
        page = paginator.paginate_queryset(workspaces, request)
        serializer = WorkspaceSerializer(page or [], many=True, context={"request": request})
        return paginator.paginated_response(serializer.data)

    def post(self, request):
        serializer = WorkspaceSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        workspace = create_workspace(
            request.user,
            name=serializer.validated_data["name"],
            description=serializer.validated_data.get("description", ""),
            quota_bytes=serializer.validated_data.get("quota_bytes"),
        )
        return Response(WorkspaceSerializer(workspace, context={"request": request}).data, status=HTTP_201_CREATED)


class WorkspaceDetailView(APIView):
    def get_object(self, request, pk):
        workspace = Workspace.objects.filter(pk=pk, is_active=True).first()
        if not workspace or not is_workspace_member(request.user, workspace):
            raise NotFoundError("Workspace not found")
        return workspace

    def get(self, request, pk):
        workspace = self.get_object(request, pk)
        return Response(WorkspaceSerializer(workspace, context={"request": request}).data)

    def patch(self, request, pk):
        workspace = self.get_object(request, pk)
        if not can_manage_workspace(request.user, workspace):
            raise ForbiddenError("Only workspace admins can update this workspace")
        allowed = {"name", "description", "quota_bytes"}
        for field, value in request.data.items():
            if field in allowed:
                setattr(workspace, field, value)
        workspace.save()
        return Response(WorkspaceSerializer(workspace, context={"request": request}).data)


class MemberListCreateView(APIView):
    def get(self, request, workspace_id):
        workspace = WorkspaceDetailView().get_object(request, workspace_id)
        members = workspace.members.select_related("user", "invited_by")
        paginator = CloudDeskPagination()
        page = paginator.paginate_queryset(members, request)
        return paginator.paginated_response(WorkspaceMemberSerializer(page or [], many=True).data)

    def post(self, request, workspace_id):
        workspace = WorkspaceDetailView().get_object(request, workspace_id)
        user = User.objects.filter(email=request.data.get("email", "")).first()
        if not user:
            raise NotFoundError("User not found")
        member = add_workspace_member(request.user, workspace, user, request.data.get("role", "viewer"))
        return Response(WorkspaceMemberSerializer(member).data, status=HTTP_201_CREATED)


class MemberDetailView(APIView):
    def get_object(self, request, workspace_id, pk):
        workspace = WorkspaceDetailView().get_object(request, workspace_id)
        member = WorkspaceMember.objects.filter(pk=pk, workspace=workspace).first()
        if not member:
            raise NotFoundError("Member not found")
        return member

    def patch(self, request, workspace_id, pk):
        member = self.get_object(request, workspace_id, pk)
        role = request.data.get("role")
        if not role:
            raise ForbiddenError("A role is required")
        member = add_workspace_member(request.user, member.workspace, member.user, role)
        return Response(WorkspaceMemberSerializer(member).data)

    def delete(self, request, workspace_id, pk):
        member = self.get_object(request, workspace_id, pk)
        if not can_manage_workspace(request.user, member.workspace):
            raise ForbiddenError("Only workspace admins can remove members")
        if member.user_id == member.workspace.owner_id:
            raise ForbiddenError("The workspace owner cannot be removed")
        member.delete()
        return Response(status=HTTP_204_NO_CONTENT)
