"""Rebuild storage counters from persisted file and version records."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.core.analytics import recompute_usage
from apps.workspaces.models import Workspace


class Command(BaseCommand):
    help = "Recompute real storage usage for every workspace"

    def add_arguments(self, parser):
        parser.add_argument("--workspace", type=str, help="Limit to one workspace UUID")

    def handle(self, *args, **options):
        workspaces = Workspace.objects.all()
        if options["workspace"]:
            workspaces = workspaces.filter(pk=options["workspace"])
        count = 0
        for workspace in workspaces:
            usage = recompute_usage(workspace, notify=False)
            self.stdout.write(
                self.style.SUCCESS(
                    f"{workspace.name}: {usage.current_file_bytes} bytes current, "
                    f"{usage.version_bytes} bytes across versions"
                )
            )
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Updated {count} workspace(s)"))
