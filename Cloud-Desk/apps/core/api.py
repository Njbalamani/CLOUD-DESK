"""Helpers shared by API views."""

from __future__ import annotations

from django.db.models import Q

from apps.core.exceptions import NotFoundError
from apps.core.permissions import accessible_workspaces


def workspace_from_request(request, *, required: bool = True):

    workspace_id = request.query_params.get("workspace_id") or request.data.get("workspace_id")
    workspaces = accessible_workspaces(request.user)
    if workspace_id:
        workspace = workspaces.filter(pk=workspace_id).first()
        if not workspace:
            raise NotFoundError("Workspace not found")
        return workspace
    workspace = workspaces.first()
    if workspace or not required:
        return workspace
    raise NotFoundError("Create a workspace first")


def q_search(queryset, query, fields=("name", "metadata_record__title", "metadata_record__description")):
    if not query:
        return queryset
    condition = Q()
    for field in fields:
        condition |= Q(**{f"{field}__icontains": query})
    return queryset.filter(condition).distinct()
