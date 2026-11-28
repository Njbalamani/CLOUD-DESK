"""Sharing link security tests."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.core.test_utils import register, upload
from apps.sharing.models import SharingEvent, SharingLink


class SharingTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        register(self.client, "sharer@example.com")
        self.file_id = upload(self.client, "contract.txt", b"confidential contract terms")["file"]["id"]

    def _create_link(self, **extra):
        payload = {"file_id": self.file_id, "permission": "view", **extra}
        response = self.client.post("/api/v1/sharing/links/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def test_public_link_allows_read_only_access_and_tracks_activity(self):
        link = self._create_link(label="Client review")
        public = APIClient()
        response = public.get(f"/api/v1/sharing/public/{link['token']}/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["link"]["read_only"])
        self.assertIn("confidential", response.data["preview"])
        self.assertEqual(SharingEvent.objects.filter(link_id=link["id"], event_type="accessed").count(), 1)
        download = public.get(f"/api/v1/sharing/public/{link['token']}/download/")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(SharingEvent.objects.filter(link_id=link["id"], event_type="downloaded").count(), 1)

    def test_public_preview_streams_document_content(self):
        link = self._create_link()
        public = APIClient()
        response = public.get(f"/api/v1/sharing/public/{link['token']}/preview/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"confidential contract terms", response.content)

    def test_password_protected_link_requires_password(self):
        link = self._create_link(password="secret123")
        public = APIClient()
        denied = public.get(f"/api/v1/sharing/public/{link['token']}/")
        self.assertEqual(denied.status_code, 403)
        allowed = public.get(f"/api/v1/sharing/public/{link['token']}/", HTTP_X_SHARE_PASSWORD="secret123")
        self.assertEqual(allowed.status_code, 200)

    def test_expired_and_revoked_links_are_rejected(self):
        link = self._create_link()
        SharingLink.objects.filter(pk=link["id"]).update(expires_at=timezone.now() - timedelta(minutes=1))
        public = APIClient()
        self.assertEqual(public.get(f"/api/v1/sharing/public/{link['token']}/").status_code, 403)
        active = self._create_link(label="Revoked later")
        self.client.delete(f"/api/v1/sharing/links/{active['id']}/")
        self.assertEqual(public.get(f"/api/v1/sharing/public/{active['token']}/").status_code, 403)

    def test_download_limit_enforced(self):
        link = self._create_link(max_downloads=1)
        public = APIClient()
        self.assertEqual(public.get(f"/api/v1/sharing/public/{link['token']}/download/").status_code, 200)
        self.assertEqual(public.get(f"/api/v1/sharing/public/{link['token']}/download/").status_code, 403)

    def test_token_is_hashed_at_rest(self):
        link = self._create_link()
        record = SharingLink.objects.get(pk=link["id"])
        self.assertNotEqual(record.token_hash, link["token"])
        self.assertEqual(len(record.token_hash), 64)
