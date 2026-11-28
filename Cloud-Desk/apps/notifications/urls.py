"""Notification API routes."""

from django.urls import path

from . import views

app_name = "notifications_api"

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="notification-list"),
    path("read-all/", views.MarkAllReadView.as_view(), name="mark-all-read"),
    path("<uuid:pk>/", views.NotificationDetailView.as_view(), name="notification-detail"),
]
