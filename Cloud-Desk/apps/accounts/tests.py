"""Authentication and workspace isolation tests."""

from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.core.test_utils import register
from apps.workspaces.models import Workspace, WorkspaceMember


class AccountTests(APITestCase):
    def test_registration_creates_private_workspace_and_token(self):
        data = register(APIClient(), "alice@example.com")
        user = User.objects.get(email="alice@example.com")
        self.assertTrue(data["token"])
        self.assertEqual(Workspace.objects.filter(owner=user).count(), 1)
        member = WorkspaceMember.objects.get(user=user)
        self.assertEqual(member.role, "owner")

    def test_login_returns_token(self):
        client = APIClient()
        register(client, "bob@example.com")
        client.credentials()
        response = client.post(
            "/api/v1/auth/login/",
            {"email": "bob@example.com", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.data)

    def test_token_rotation_invalidates_previous_token(self):
        client = APIClient()
        original = register(client, "rotate@example.com")["token"]
        rotated = client.post("/api/v1/auth/token/rotate/")
        self.assertEqual(rotated.status_code, 200)
        self.assertNotEqual(rotated.data["token"], original)
        client.credentials(HTTP_AUTHORIZATION=f"Token {original}")
        self.assertEqual(client.get("/api/v1/auth/profile/").status_code, 401)
        client.credentials(HTTP_AUTHORIZATION=f"Token {rotated.data['token']}")
        self.assertEqual(client.get("/api/v1/auth/profile/").status_code, 200)

    def test_personal_data_export_includes_owned_records(self):
        client = APIClient()
        register(client, "export@example.com")
        response = client.get("/api/v1/auth/data/export/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("clouddesk-data-export.json", response["Content-Disposition"])
        payload = response.json()
        self.assertEqual(payload["user"]["email"], "export@example.com")
        self.assertEqual(len(payload["workspaces"]), 1)
        self.assertTrue(AuditLog.objects.filter(action="user.data_exported").exists())

    def test_user_cannot_list_another_workspace(self):
        owner = APIClient()
        register(owner, "owner@example.com")
        other = APIClient()
        register(other, "other@example.com")
        workspace = Workspace.objects.get(owner__email="owner@example.com")
        response = other.get(f"/api/v1/workspaces/{workspace.pk}/")
        self.assertEqual(response.status_code, 404)
