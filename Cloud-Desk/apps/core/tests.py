"""Platform health, audit and maintenance tests."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import RequestFactory
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.core.logging import JsonFormatter
from apps.core.tasks import purge_expired_shares_task, recompute_usage_task
from apps.core.test_utils import register, upload
from apps.files.models import File, StorageUsage
from apps.sharing.models import SharingLink
from apps.workspaces.models import Workspace


class PlatformTests(APITestCase):
    def setUp(self):
        self.client = APIClient()

    def tearDown(self):
        for path in Path(settings.PRIVATE_STORAGE_ROOT).glob("*"):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)

    def test_web_pages_render_with_named_routes(self):
        for path in ("/", "/login/", "/register/", "/health/"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
        register(self.client, "web@example.com")
        self.client.force_login(User.objects.get(email="web@example.com"))
        for path in (
            "/dashboard/",
            "/files/",
            "/shared/",
            "/workspace/",
            "/account/",
            "/notifications/",
            "/audit/",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
        dashboard = self.client.get("/dashboard/")
        self.assertContains(dashboard, 'aria-current="page"')

    def test_public_pages_have_no_third_party_scripts(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Private object storage")
        self.assertContains(response, "A calm workflow")
        for host in (b"cdn.jsdelivr.net", b"cdnjs.cloudflare.com", b"unpkg.com"):
            self.assertNotIn(host, response.content)
        csp = response["Content-Security-Policy"]
        nonce = csp.split("'nonce-", 1)[1].split("'", 1)[0]
        self.assertIn(f'nonce="{nonce}"', response.content.decode())
        self.assertNotIn("script-src 'self' 'unsafe-inline'", csp)

    def test_error_pages_render_with_branded_layout(self):
        request = RequestFactory().get("/missing/")
        for template in ("400.html", "403.html", "404.html", "500.html"):
            html = render_to_string(template, request=request)
            self.assertIn("CloudDesk", html)
            self.assertIn("auth-card", html)

    def test_json_log_formatter_outputs_structured_records(self):
        record = logging.LogRecord("clouddesk", logging.INFO, __file__, 1, "hello %s", ("world",), None)
        payload = json.loads(JsonFormatter().format(record))
        self.assertEqual(payload["level"], "INFO")
        self.assertEqual(payload["logger"], "clouddesk")
        self.assertEqual(payload["message"], "hello world")
        self.assertTrue(payload["timestamp"].endswith("Z"))

    def test_maintenance_tasks_are_scheduled(self):
        schedule = settings.CELERY_BEAT_SCHEDULE
        self.assertEqual(schedule["purge-expired-shares"]["task"], purge_expired_shares_task.name)
        self.assertEqual(schedule["recompute-storage-usage"]["task"], recompute_usage_task.name)

    def test_health_endpoint_reports_database(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_api_responses_include_security_headers(self):
        response = self.client.get("/api/v1/auth/profile/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["Referrer-Policy"], "same-origin")
        self.assertIn("geolocation=()", response["Permissions-Policy"])
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertEqual(response["Cross-Origin-Resource-Policy"], "same-origin")

    def test_audit_log_can_be_exported_as_csv(self):
        register(self.client, "audit@example.com")
        user = User.objects.get(email="audit@example.com")
        workspace = Workspace.objects.get(owner=user)
        AuditLog.objects.create(actor=user, workspace=workspace, action="file.uploaded", severity="info")
        response = self.client.get("/api/v1/audit/?export=csv")
        self.assertEqual(response.status_code, 200, response.content[:500])
        self.assertIn("clouddesk-audit.csv", response["Content-Disposition"])
        self.assertIn(b"file.uploaded", response.content)

    def test_recompute_usage_command_rebuilds_real_totals(self):
        register(self.client, "usage@example.com")
        workspace = Workspace.objects.get(owner__email="usage@example.com")
        upload(self.client, "ledger.txt", b"1234567890")
        StorageUsage.objects.filter(workspace=workspace).delete()
        call_command("recompute_usage")
        usage = StorageUsage.objects.get(workspace=workspace)
        self.assertEqual(usage.current_file_bytes, 10)
        self.assertEqual(usage.file_count, 1)

    def test_purge_expired_shares_command_revokes_stale_links(self):
        register(self.client, "expiry@example.com")
        data = upload(self.client, "expiring.txt", b"limited access")
        response = self.client.post(
            "/api/v1/sharing/links/",
            {"file_id": data["file"]["id"], "permission": "view", "expires_in_hours": -24},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        call_command("purge_expired_shares")
        link = SharingLink.objects.get(pk=response.data["id"])
        self.assertTrue(link.revoked)
        self.assertTrue(AuditLog.objects.filter(action="share.link_expired").exists())
        self.assertTrue(File.objects.filter(pk=data["file"]["id"]).exists())
