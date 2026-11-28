"""Controlled link and direct user permission services."""

from __future__ import annotations

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.context import log_action
from apps.core.exceptions import ForbiddenError, NotFoundError
from apps.core.notifications import NotificationType, notify
from apps.core.permissions import can_manage_file, can_view_file
from apps.core.security import hash_token, secure_token
from apps.files.models import File
from apps.sharing.models import FilePermission, PermissionLevel, SharingEvent, SharingLink


@transaction.atomic
def create_sharing_link(
    user,
    file: File,
    *,
    label: str = "",
    permission: str = PermissionLevel.VIEW,
    password: str | None = None,
    expires_in_hours: int | None = None,
    max_views: int = 0,
    max_downloads: int = 0,
) -> tuple[SharingLink, str]:
    if not can_manage_file(user, file):
        raise ForbiddenError("Only file managers can create sharing links")
    if permission not in PermissionLevel.values:
        raise ValidationError("Invalid sharing permission")
    raw_token = secure_token()
    link = SharingLink(
        file=file,
        workspace=file.workspace,
        created_by=user,
        label=(label or f"Link to {file.name}")[:150],
        token_hash=hash_token(raw_token),
        permission=permission,
        max_views=max(0, int(max_views or 0)),
        max_downloads=max(0, int(max_downloads or 0)),
    )
    link.set_password(password)
    if expires_in_hours:
        link.expires_at = timezone.now() + timedelta(hours=int(expires_in_hours))
    link.save()
    log_action(
        user,
        "share.link_created",
        workspace=file.workspace,
        file=file,
        target_type="sharing_link",
        target_id=link.pk,
        metadata={"permission": permission, "expires_at": str(link.expires_at)},
    )
    notify(
        file.uploaded_by,
        NotificationType.SHARED,
        "Sharing link created",
        f"A controlled link was created for {file.name}.",
        workspace=file.workspace,
        file=file,
        payload={"link_id": str(link.pk), "permission": permission},
    )
    return link, raw_token


def _record_event(link, event_type, actor=None, ip=None, user_agent="", **metadata):
    return SharingEvent.objects.create(
        link=link,
        file=link.file if link else None,
        actor=actor,
        event_type=event_type,
        ip_address=ip,
        user_agent=(user_agent or "")[:500],
        metadata=metadata,
    )


@transaction.atomic
def resolve_link(
    raw_token: str,
    *,
    password: str | None = None,
    actor=None,
    ip=None,
    user_agent="",
    allow_expired: bool = False,
) -> SharingLink:
    link = (
        SharingLink.objects.select_for_update()
        .select_related("file", "workspace")
        .filter(token_hash=hash_token(raw_token))
        .first()
    )
    if not link:
        _record_event(None, SharingEvent.EventType.FAILED, actor, ip, user_agent, reason="invalid_token")
        raise NotFoundError("Sharing link not found")
    valid = link.is_valid or (allow_expired and link.is_expired and not link.revoked)
    if not valid:
        _record_event(link, SharingEvent.EventType.FAILED, actor, ip, user_agent, reason="expired_or_revoked")
        raise ForbiddenError("This sharing link is expired, revoked or exhausted")
    if not link.check_password(password):
        _record_event(link, SharingEvent.EventType.FAILED, actor, ip, user_agent, reason="bad_password")
        raise ForbiddenError("Incorrect sharing link password")
    link.view_count += 1
    link.last_accessed_at = timezone.now()
    link.save(update_fields=["view_count", "last_accessed_at"])
    _record_event(link, SharingEvent.EventType.ACCESSED, actor, ip, user_agent)
    log_action(
        actor,
        "share.link_accessed",
        workspace=link.workspace,
        file=link.file,
        target_type="sharing_link",
        target_id=link.pk,
        severity="info",
    )
    return link


@transaction.atomic
def record_link_download(link: SharingLink, *, actor=None, ip=None, user_agent="") -> None:
    locked = SharingLink.objects.select_for_update().get(pk=link.pk)
    if not locked.is_valid:
        _record_event(locked, SharingEvent.EventType.FAILED, actor, ip, user_agent, reason="download_not_allowed")
        raise ForbiddenError("This sharing link can no longer be used")
    locked.download_count += 1
    locked.save(update_fields=["download_count"])
    _record_event(locked, SharingEvent.EventType.DOWNLOADED, actor, ip, user_agent)
    log_action(
        actor,
        "share.link_downloaded",
        workspace=locked.workspace,
        file=locked.file,
        target_type="sharing_link",
        target_id=locked.pk,
    )


@transaction.atomic
def revoke_link(user, link: SharingLink) -> SharingLink:
    if not can_manage_file(user, link.file):
        raise ForbiddenError("Only file managers can revoke sharing links")
    link.revoked = True
    link.revoked_at = timezone.now()
    link.save(update_fields=["revoked", "revoked_at"])
    _record_event(link, SharingEvent.EventType.REVOKED, actor=user, metadata={"revoked_by": str(user.pk)})
    log_action(
        user,
        "share.link_revoked",
        workspace=link.workspace,
        file=link.file,
        target_type="sharing_link",
        target_id=link.pk,
        severity="warning",
    )
    return link


@transaction.atomic
def grant_permission(
    user,
    file: File,
    target_user,
    permission: str = PermissionLevel.VIEW,
    *,
    expires_in_hours: int | None = None,
) -> FilePermission:
    if not can_manage_file(user, file):
        raise ForbiddenError("Only file managers can grant permissions")
    if permission not in PermissionLevel.values:
        raise ValidationError("Invalid permission level")
    if target_user.pk == user.pk:
        raise ValidationError("You already own your access to this file")
    expires_at = None
    if expires_in_hours:
        expires_at = timezone.now() + timedelta(hours=int(expires_in_hours))
    grant, _ = FilePermission.objects.update_or_create(
        file=file,
        user=target_user,
        defaults={
            "permission": permission,
            "granted_by": user,
            "expires_at": expires_at,
            "revoked": False,
        },
    )
    log_action(
        user,
        "share.permission_granted",
        workspace=file.workspace,
        file=file,
        target_type="file_permission",
        target_id=grant.pk,
        metadata={"permission": permission},
    )
    notify(
        target_user,
        NotificationType.SHARED,
        "A document was shared with you",
        f"{user.display_name} shared {file.name} with you ({permission} access).",
        workspace=file.workspace,
        file=file,
        payload={"permission": permission},
    )
    return grant


@transaction.atomic
def revoke_permission(user, grant: FilePermission) -> FilePermission:
    if not can_manage_file(user, grant.file):
        raise ForbiddenError("Only file managers can revoke permissions")
    grant.revoked = True
    grant.save(update_fields=["revoked", "updated_at"])
    log_action(
        user,
        "share.permission_revoked",
        workspace=grant.file.workspace,
        file=grant.file,
        target_type="file_permission",
        target_id=grant.pk,
        severity="warning",
    )
    return grant


def files_shared_with(user):
    if not user or not user.is_authenticated:
        return File.objects.none()
    return File.objects.filter(permissions__user=user, permissions__revoked=False, is_deleted=False).distinct()


def link_for_file(user, file):
    if not can_view_file(user, file):
        raise ForbiddenError("You cannot view this file")
    return SharingLink.objects.filter(file=file).first()
