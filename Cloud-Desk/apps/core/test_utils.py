"""Shared test helpers."""

from __future__ import annotations

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient


def register(client: APIClient, email: str, password: str = "StrongPass123!") -> dict:
    response = client.post(
        "/api/v1/auth/register/",
        {"email": email, "password": password, "workspace_name": f"{email.split('@')[0]} space"},
        format="json",
    )
    assert response.status_code == 201, response.data
    client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
    return response.data


def authenticate(client: APIClient, email: str, password: str = "StrongPass123!") -> dict:
    client.credentials(HTTP_AUTHORIZATION=f"Token {register(client, email, password)['token']}")
    return client


def upload(client: APIClient, name: str, content: bytes, **extra) -> dict:
    uploaded = SimpleUploadedFile(name, content, content_type="application/octet-stream")
    payload = {"file": uploaded, **extra}
    response = client.post("/api/v1/files/", payload, format="multipart")
    assert response.status_code == 201, response.data
    return response.data
