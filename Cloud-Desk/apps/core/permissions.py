"""Central authorization policy for workspaces, folders and files."""

from __future__ import annotations

from django.db.models import Q
from django.utils import timezone

from apps.workspaces.models import WorkspaceMember, WorkspaceRole

PERMISSION_RANK = {"view": 1, "comment": 2, "edit": 3, "manage": 4}

ROLE_RANK = {
    WorkspaceRole.VIEWER: 1,
    WorkspaceRole.EDITOR: 3,
    WorkspaceRole.ADMIN: 4,
    WorkspaceRole.OWNER: 5,
}


def get_membership(user, workspace):
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return WorkspaceMember(user=user, workspace=workspace, role=WorkspaceRole.OWNER)
    return WorkspaceMember.objects.filter(user=user, workspace=workspace, workspace__is_active=True).first()


def is_workspace_member(user, workspace) -> bool:
    return get_membership(user, workspace) is not None


def can_write_workspace(user, workspace) -> bool:
    membership = get_membership(user, workspace)
    return bool(membership and ROLE_RANK[membership.role] >= ROLE_RANK[WorkspaceRole.EDITOR])


def can_manage_workspace(user, workspace) -> bool:
    membership = get_membership(user, workspace)
    return bool(membership and ROLE_RANK[membership.role] >= ROLE_RANK[WorkspaceRole.ADMIN])


def effective_file_permission(user, file) -> str | None:
    """Return the strongest permission granted to ``user`` for ``file``."""
    if not user or not user.is_authenticated:
        return None
    granted = None
    explicit = file.permissions.filter(user=user, revoked=False).first()
    if explicit and explicit.is_active:
        granted = explicit.permission
    membership = get_membership(user, file.workspace)
    if membership:
        role_permission = {
            WorkspaceRole.VIEWER: "view",
            WorkspaceRole.EDITOR: "edit",
            WorkspaceRole.ADMIN: "manage",
            WorkspaceRole.OWNER: "manage",
        }[membership.role]
        if file.uploaded_by_id == user.pk and membership.role == WorkspaceRole.VIEWER:
            role_permission = "edit"
        if granted is None or PERMISSION_RANK[role_permission] > PERMISSION_RANK[granted]:
            granted = role_permission
    return granted


def has_file_permission(user, file, required: str) -> bool:
    granted = effective_file_permission(user, file)
    return bool(granted and PERMISSION_RANK[granted] >= PERMISSION_RANK[required])


def can_view_file(user, file) -> bool:
    return has_file_permission(user, file, "view")


def can_edit_file(user, file) -> bool:
    return has_file_permission(user, file, "edit")


def can_manage_file(user, file) -> bool:
    return has_file_permission(user, file, "manage")


def can_delete_file(user, file) -> bool:
    return can_manage_file(user, file) or (
        can_edit_file(user, file) and file.uploaded_by_id == getattr(user, "pk", None)
    )


def accessible_files(user):
    """Queryset of non-deleted files the user is allowed to read."""
    from apps.files.models import File

    if not user or not user.is_authenticated:
        return File.objects.none()
    if user.is_superuser:
        return File.objects.filter(is_deleted=False)
    membership_workspaces = None
    from apps.workspaces.models import Workspace

    membership_workspaces = Workspace.objects.filter(members__user=user, is_active=True).values("id")
    query = (
        Q(workspace_id__in=membership_workspaces)
        | Q(permissions__user=user, permissions__revoked=False, permissions__expires_at__isnull=True)
        | Q(
            permissions__user=user,
            permissions__revoked=False,
            permissions__expires_at__gt=timezone.now(),
        )
    )
    return File.objects.filter(query, is_deleted=False).distinct()


def accessible_workspaces(user):
    from apps.workspaces.models import Workspace

    if not user or not user.is_authenticated:
        return Workspace.objects.none()
    if user.is_superuser:
        return Workspace.objects.filter(is_active=True)
    return Workspace.objects.filter(members__user=user, is_active=True).distinct()
