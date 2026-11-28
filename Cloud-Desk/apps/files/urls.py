"""File management API routes."""

from django.urls import path

from . import views

app_name = "files_api"

urlpatterns = [
    path("folders/", views.FolderListCreateView.as_view(), name="folder-list"),
    path("folders/<uuid:pk>/", views.FolderDetailView.as_view(), name="folder-detail"),
    path("", views.FileListCreateView.as_view(), name="file-list"),
    path("search/", views.FileSearchView.as_view(), name="file-search"),
    path("recent/", views.RecentFilesView.as_view(), name="file-recent"),
    path("shared/", views.SharedWithMeView.as_view(), name="file-shared"),
    path("favorites/", views.FavoriteListView.as_view(), name="file-favorites"),
    path("bulk-download/", views.BulkDownloadView.as_view(), name="file-bulk-download"),
    path("bulk/", views.BulkOperationView.as_view(), name="file-bulk-operation"),
    path("trash/", views.TrashView.as_view(), name="trash"),
    path("trash/restore/", views.RestoreItemView.as_view(), name="restore-item"),
    path("storage/", views.StorageUsageView.as_view(), name="storage-usage"),
    path("<uuid:pk>/", views.FileDetailView.as_view(), name="file-detail"),
    path("<uuid:pk>/download/", views.FileDownloadView.as_view(), name="file-download"),
    path("<uuid:pk>/preview/", views.FilePreviewView.as_view(), name="file-preview"),
    path("<uuid:pk>/favorite/", views.FavoriteToggleView.as_view(), name="file-favorite"),
    path("<uuid:pk>/comments/", views.FileCommentListCreateView.as_view(), name="file-comments"),
    path("<uuid:pk>/comments/<uuid:comment_id>/", views.FileCommentDetailView.as_view(), name="file-comment-detail"),
    path("<uuid:pk>/metadata/", views.FileMetadataView.as_view(), name="file-metadata"),
    path("<uuid:pk>/versions/", views.FileVersionListView.as_view(), name="file-versions"),
    path(
        "<uuid:pk>/versions/<uuid:version_id>/restore/",
        views.FileVersionRestoreView.as_view(),
        name="file-version-restore",
    ),
    path("<uuid:pk>/purge/", views.PurgeFileView.as_view(), name="file-purge"),
    path("<uuid:pk>/audit-download/", views.AuditDownloadView.as_view(), name="file-audit-download"),
]
