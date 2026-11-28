"""Real storage accounting and dashboard aggregation."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from apps.core.exceptions import ForbiddenError
from apps.core.permissions import accessible_workspaces
from apps.files.models import File, Folder, StorageUsage
from apps.notifications.models import Notification, NotificationType
from apps.sharing.models import SharingLink
from apps.workspaces.models import Workspace

THRESHOLDS = (80, 90, 100)


def recompute_usage(workspace: Workspace, *, notify: bool = True) -> StorageUsage:
    """Rebuild storage counters from persisted file records."""
    with transaction.atomic():
        usage, _ = StorageUsage.objects.select_for_update().get_or_create(workspace=workspace)
        file_stats = File.objects.filter(workspace=workspace, is_deleted=False).aggregate(
            current_bytes=Sum("size_bytes"),
            version_bytes=Sum("versions__size_bytes"),
            count=Count("id", distinct=True),
        )
        folder_count = Folder.objects.filter(workspace=workspace, is_deleted=False).count()
        shared_count = (
            SharingLink.objects.filter(workspace=workspace, revoked=False, file__is_deleted=False)
            .exclude(expires_at__lte=timezone.now())
            .values("file_id")
            .distinct()
            .count()
        )
        usage.current_file_bytes = int(file_stats["current_bytes"] or 0)
        usage.version_bytes = int(file_stats["version_bytes"] or 0)
        usage.file_count = int(file_stats["count"] or 0)
        usage.folder_count = int(folder_count)
        usage.shared_file_count = int(shared_count)
        percent = usage.used_percent
        if notify and workspace.quota_bytes > 0:
            crossed = [t for t in THRESHOLDS if percent >= t and usage.last_alert_percent < t]
            if crossed:
                threshold = max(crossed)
                usage.last_alert_percent = threshold
                Notification.objects.create(
                    recipient=workspace.owner,
                    workspace=workspace,
                    notification_type=NotificationType.STORAGE_ALERT,
                    title=f"Storage usage reached {threshold}%",
                    message=(
                        f"{workspace.name} is using {percent:.1f}% of its "
                        f"{workspace.quota_bytes // (1024**3)} GB quota."
                    ),
                    payload={"percent": Decimal(str(percent)), "used_bytes": usage.current_file_bytes},
                )
        usage.save()
    return usage


def dashboard_data(user, workspace: Workspace | None = None) -> dict:
    workspaces = accessible_workspaces(user)
    if workspace is not None:
        if not workspaces.filter(pk=workspace.pk).exists():
            raise ForbiddenError("You do not have access to this workspace")
        selected = workspace
    else:
        selected = workspaces.first()
    if selected is None:
        return {
            "workspace": None,
            "totals": {
                "used_bytes": 0,
                "available_bytes": 0,
                "quota_bytes": 0,
                "file_count": 0,
                "folder_count": 0,
                "shared_count": 0,
                "used_percent": 0,
            },
            "file_types": [],
            "recent_uploads": [],
            "shared_documents": [],
            "workspaces": [],
        }
    usage = recompute_usage(selected, notify=False)
    files = File.objects.filter(workspace=selected, is_deleted=False)
    types = Counter(file.extension or "other" for file in files)
    recent = files.select_related("uploaded_by", "folder")[:8]
    shared_ids = (
        SharingLink.objects.filter(workspace=selected, revoked=False, file__is_deleted=False)
        .values_list("file_id", flat=True)
        .distinct()[:8]
    )
    return {
        "workspace": {"id": str(selected.pk), "name": selected.name, "slug": selected.slug},
        "totals": {
            "used_bytes": usage.current_file_bytes,
            "version_bytes": usage.version_bytes,
            "available_bytes": usage.available_bytes,
            "quota_bytes": selected.quota_bytes,
            "file_count": usage.file_count,
            "folder_count": usage.folder_count,
            "shared_count": usage.shared_file_count,
            "used_percent": round(usage.used_percent, 2),
        },
        "file_types": [{"extension": ext, "count": count} for ext, count in types.most_common()],
        "recent_uploads": [
            {
                "id": str(item.pk),
                "name": item.name,
                "size_bytes": item.size_bytes,
                "mime_type": item.mime_type,
                "uploaded_by": item.uploaded_by.email if item.uploaded_by else None,
                "created_at": item.created_at.isoformat(),
            }
            for item in recent
        ],
        "shared_documents": [
            {"id": str(item.pk), "name": item.name, "size_bytes": item.size_bytes}
            for item in files.filter(pk__in=list(shared_ids))
        ],
        "workspaces": [{"id": str(w.pk), "name": w.name, "slug": w.slug} for w in workspaces],
    }
