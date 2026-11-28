"""Sharing API routes."""

from django.urls import path

from . import views

app_name = "sharing_api"

urlpatterns = [
    path("links/", views.SharingLinkListCreateView.as_view(), name="link-list"),
    path("links/<uuid:pk>/", views.SharingLinkDetailView.as_view(), name="link-detail"),
    path("permissions/", views.FilePermissionListCreateView.as_view(), name="permission-list"),
    path("permissions/<uuid:pk>/", views.FilePermissionDetailView.as_view(), name="permission-detail"),
    path("events/", views.SharingEventListView.as_view(), name="event-list"),
    path("public/<str:token>/", views.PublicShareView.as_view(), name="public-share"),
    path("public/<str:token>/preview/", views.PublicSharePreviewView.as_view(), name="public-preview"),
    path("public/<str:token>/download/", views.PublicShareDownloadView.as_view(), name="public-download"),
]
