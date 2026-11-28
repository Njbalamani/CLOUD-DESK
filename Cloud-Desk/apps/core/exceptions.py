"""Consistent API errors."""

from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler


class CloudDeskError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, status_code: int | None = None, code: str | None = None, details=None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        self.details = details or {}


class ForbiddenError(CloudDeskError):
    status_code = 403
    code = "forbidden"


class NotFoundError(CloudDeskError):
    status_code = 404
    code = "not_found"


class ConflictError(CloudDeskError):
    status_code = 409
    code = "conflict"


class QuotaExceededError(CloudDeskError):
    status_code = 413
    code = "quota_exceeded"


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        details = getattr(exc, "message_dict", None) or {"detail": exc.messages}
        return Response(
            {"error": {"code": "validation_error", "message": "Invalid input", "details": details}},
            status=400,
        )
    if isinstance(exc, CloudDeskError):
        payload = {"error": {"code": exc.code, "message": exc.message}}
        if exc.details:
            payload["error"]["details"] = exc.details
        return Response(payload, status=exc.status_code)
    return exception_handler(exc, context)
