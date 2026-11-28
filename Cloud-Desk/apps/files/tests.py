"""File management, permissions, versions and storage tests."""

from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.core.test_utils import register, upload
from apps.files.models import File, StorageUsage
from apps.workspaces.models import Workspace


class FileManagementTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        register(self.client, "files@example.com")
        self.workspace = Workspace.objects.get(owner__email="files@example.com")

    def tearDown(self):
        for path in Path(settings.PRIVATE_STORAGE_ROOT).glob("*"):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)

    def test_upload_and_download_with_private_storage(self):
        content = b"quarterly revenue grew by 12 percent"
        data = upload(self.client, "report.txt", content)
        file = File.objects.get(pk=data["file"]["id"])
        self.assertEqual(file.size_bytes, len(content))
        self.assertEqual(file.current_version.version_number, 1)
        with self.assertRaises(NotImplementedError):
            default_storage.url(file.storage_key)
        response = self.client.get(f"/api/v1/files/{file.pk}/download/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), content)

    def test_path_traversal_and_invalid_types_are_rejected(self):
        data = upload(self.client, "../../etc/passwords.txt", b"safe content")
        self.assertEqual(data["file"]["name"], "passwords.txt")
        response = self.client.post(
            "/api/v1/files/",
            {"file": SimpleUploadedFile("evil.exe", b"MZ")},
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)

    def test_file_signature_must_match_extension(self):
        response = self.client.post(
            "/api/v1/files/",
            {"file": SimpleUploadedFile("invoice.pdf", b"this is not a pdf")},
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(File.objects.filter(name="invoice.pdf").exists())

    def test_folder_lifecycle(self):
        created = self.client.post(
            "/api/v1/files/folders/",
            {"name": "Finance", "workspace_id": str(self.workspace.pk)},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        folder_id = created.data["id"]
        renamed = self.client.patch(f"/api/v1/files/folders/{folder_id}/", {"name": "FY26"}, format="json")
        self.assertEqual(renamed.data["name"], "FY26")
        child = self.client.post(
            "/api/v1/files/folders/",
            {"name": "Invoices", "parent_id": folder_id, "workspace_id": str(self.workspace.pk)},
            format="json",
        )
        self.assertEqual(child.status_code, 201)
        root = self.client.post(
            "/api/v1/files/folders/",
            {"name": "Archive", "workspace_id": str(self.workspace.pk)},
            format="json",
        )
        moved = self.client.patch(
            f"/api/v1/files/folders/{child.data['id']}/", {"parent_id": root.data["id"]}, format="json"
        )
        self.assertEqual(str(moved.data["parent"]), str(root.data["id"]))
        self.client.delete(f"/api/v1/files/folders/{folder_id}/")
        trash = self.client.get("/api/v1/files/trash/")
        self.assertIn(str(folder_id), [f["id"] for f in trash.data["folders"]])
        restored = self.client.post(
            "/api/v1/files/trash/restore/", {"item_type": "folder", "id": folder_id}, format="json"
        )
        self.assertEqual(restored.status_code, 200)

    def test_versions_and_restore(self):
        first = upload(self.client, "notes.txt", b"version one content")
        file_id = first["file"]["id"]
        second = upload(self.client, "notes.txt", b"version two content", file_id=file_id)
        self.assertEqual(second["version"]["version_number"], 2)
        versions = self.client.get(f"/api/v1/files/{file_id}/versions/")
        self.assertEqual(versions.data[0]["version_number"], 2)
        restore = self.client.post(f"/api/v1/files/{file_id}/versions/{versions.data[1]['id']}/restore/")
        self.assertEqual(restore.status_code, 201)
        self.assertEqual(restore.data["version_number"], 3)
        download = self.client.get(f"/api/v1/files/{file_id}/download/")
        self.assertEqual(b"".join(download.streaming_content), b"version one content")

    def test_storage_usage_reflects_real_files(self):
        upload(self.client, "a.txt", b"12345")
        upload(self.client, "b.txt", b"1234567890")
        usage = StorageUsage.objects.get(workspace=self.workspace)
        self.assertEqual(usage.current_file_bytes, 15)
        self.assertEqual(usage.file_count, 2)
        file = File.objects.get(name="a.txt")
        self.client.delete(f"/api/v1/files/{file.pk}/")
        usage.refresh_from_db()
        self.assertEqual(usage.current_file_bytes, 10)
        self.assertEqual(usage.file_count, 1)

    def test_cross_user_access_blocked_until_permission_granted(self):
        data = upload(self.client, "private.txt", b"secret financial forecast")
        file_id = data["file"]["id"]
        other = APIClient()
        register(other, "outsider@example.com")
        self.assertEqual(other.get(f"/api/v1/files/{file_id}/download/").status_code, 404)
        self.assertTrue(User.objects.filter(email="outsider@example.com").exists())
        grant = self.client.post(
            "/api/v1/sharing/permissions/",
            {"file_id": file_id, "email": "outsider@example.com", "permission": "view"},
            format="json",
        )
        self.assertEqual(grant.status_code, 201)
        response = other.get(f"/api/v1/files/{file_id}/download/")
        self.assertEqual(response.status_code, 200)
        shared = other.get("/api/v1/files/shared/")
        self.assertIn(file_id, [item["id"] for item in shared.data["results"]])
        permission_id = grant.data["id"]
        self.client.delete(f"/api/v1/sharing/permissions/{permission_id}/")
        self.assertEqual(other.get(f"/api/v1/files/{file_id}/download/").status_code, 404)
        self.assertNotIn(file_id, [item["id"] for item in other.get("/api/v1/files/shared/").data["results"]])

    def test_comments_require_access_and_are_audited(self):
        data = upload(self.client, "review.txt", b"draft for review")
        file_id = data["file"]["id"]
        created = self.client.post(
            f"/api/v1/files/{file_id}/comments/",
            {"body": "Please verify the figures."},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["body"], "Please verify the figures.")
        comments = self.client.get(f"/api/v1/files/{file_id}/comments/")
        self.assertEqual(len(comments.data), 1)
        self.assertTrue(AuditLog.objects.filter(action="file.comment_created").exists())
        other = APIClient()
        register(other, "comment-outsider@example.com")
        self.assertEqual(other.get(f"/api/v1/files/{file_id}/comments/").status_code, 404)
        self.assertEqual(
            other.post(f"/api/v1/files/{file_id}/comments/", {"body": "denied"}, format="json").status_code,
            404,
        )

    def test_favorite_toggle_and_list(self):
        file_id = upload(self.client, "favorite.txt", b"keep this close")["file"]["id"]
        self.assertFalse(self.client.get(f"/api/v1/files/{file_id}/favorite/").data["favorite"])
        added = self.client.post(f"/api/v1/files/{file_id}/favorite/")
        self.assertTrue(added.data["favorite"])
        favorites = self.client.get("/api/v1/files/favorites/")
        self.assertIn(file_id, [item["id"] for item in favorites.data["results"]])
        self.assertTrue(File.objects.get(pk=file_id).favorites.exists())
        removed = self.client.post(f"/api/v1/files/{file_id}/favorite/")
        self.assertFalse(removed.data["favorite"])
        self.assertEqual(self.client.get("/api/v1/files/favorites/").data["results"], [])

    def test_bulk_download_creates_zip(self):
        first = upload(self.client, "one.txt", b"first document")["file"]["id"]
        second = upload(self.client, "two.txt", b"second document")["file"]["id"]
        response = self.client.post("/api/v1/files/bulk-download/", {"ids": [first, second]}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            self.assertEqual(sorted(archive.namelist()), ["one.txt", "two.txt"])
            self.assertEqual(archive.read("one.txt"), b"first document")

    def test_bulk_move_and_trash(self):
        folder = self.client.post(
            "/api/v1/files/folders/",
            {"name": "Bulk", "workspace_id": str(self.workspace.pk)},
            format="json",
        ).data["id"]
        ids = [
            upload(self.client, "bulk-one.txt", b"one")["file"]["id"],
            upload(self.client, "bulk-two.txt", b"two")["file"]["id"],
        ]
        moved = self.client.post(
            "/api/v1/files/bulk/", {"ids": ids, "action": "move", "folder_id": folder}, format="json"
        )
        self.assertEqual(moved.data["updated"], 2)
        self.assertTrue(all(str(File.objects.get(pk=item).folder_id) == folder for item in ids))
        trashed = self.client.post("/api/v1/files/bulk/", {"ids": ids, "action": "trash"}, format="json")
        self.assertEqual(trashed.data["updated"], 2)
        self.assertTrue(all(File.objects.get(pk=item).is_deleted for item in ids))
