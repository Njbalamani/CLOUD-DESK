"""Audit API routes."""

from django.urls import path

from . import views

app_name = "audit_api"

urlpatterns = [path("", views.AuditLogListView.as_view(), name="audit-list")]
