"""Convenience functions for creating in-app notifications."""

from __future__ import annotations

from apps.notifications.models import Notification, NotificationType


def notify(
    recipient,
    notification_type: str,
    title: str,
    message: str = "",
    *,
    workspace=None,
    file=None,
    payload: dict | None = None,
) -> Notification | None:
    if not recipient or not getattr(recipient, "pk", None):
        return None
    return Notification.objects.create(
        recipient=recipient,
        workspace=workspace,
        file=file,
        notification_type=notification_type,
        title=title,
        message=message,
        payload=payload or {},
    )


def notify_workspace_members(workspace, notification_type: str, title: str, message: str, **kwargs):
    recipients = [member.user for member in workspace.members.select_related("user").all()]
    return [notify(user, notification_type, title, message, workspace=workspace, **kwargs) for user in recipients]


__all__ = ["NotificationType", "notify", "notify_workspace_members"]
