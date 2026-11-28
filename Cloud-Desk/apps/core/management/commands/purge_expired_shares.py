"""Revoke sharing grants whose validity window has ended."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.audit.context import log_action
from apps.sharing.models import FilePermission, SharingLink


class Command(BaseCommand):
    help = "Mark expired sharing links and file permissions as revoked"

    def handle(self, *args, **options):
        now = timezone.now()
        links = SharingLink.objects.filter(revoked=False, expires_at__lte=now)
        grants = FilePermission.objects.filter(revoked=False, expires_at__lte=now)
        revoked_links = 0
        revoked_grants = 0
        for link in links:
            link.revoked = True
            link.revoked_at = now
            link.save(update_fields=["revoked", "revoked_at"])
            log_action(
                None,
                "share.link_expired",
                workspace=link.workspace,
                file=link.file,
                target_type="sharing_link",
                target_id=link.pk,
                severity="warning",
            )
            revoked_links += 1
        for grant in grants:
            grant.revoked = True
            grant.save(update_fields=["revoked", "updated_at"])
            log_action(
                None,
                "share.permission_expired",
                workspace=grant.file.workspace,
                file=grant.file,
                target_type="file_permission",
                target_id=grant.pk,
                severity="warning",
            )
            revoked_grants += 1
        self.stdout.write(
            self.style.SUCCESS(f"Revoked {revoked_links} expired link(s) and {revoked_grants} expired permission(s)")
        )
