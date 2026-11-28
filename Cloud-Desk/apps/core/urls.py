"""Analytics API routes."""

from django.urls import path

from . import analytics_views

app_name = "analytics_api"

urlpatterns = [
    path("dashboard/", analytics_views.DashboardView.as_view(), name="dashboard"),
    path("storage/", analytics_views.StorageAnalyticsView.as_view(), name="storage-analytics"),
]
