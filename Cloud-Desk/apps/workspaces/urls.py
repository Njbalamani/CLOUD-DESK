"""Workspace API routes."""

from django.urls import path

from . import views

app_name = "workspaces_api"

urlpatterns = [
    path("", views.WorkspaceListCreateView.as_view(), name="workspace-list"),
    path("<uuid:pk>/", views.WorkspaceDetailView.as_view(), name="workspace-detail"),
    path("<uuid:workspace_id>/members/", views.MemberListCreateView.as_view(), name="member-list"),
    path("<uuid:workspace_id>/members/<uuid:pk>/", views.MemberDetailView.as_view(), name="member-detail"),
]
