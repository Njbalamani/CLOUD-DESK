"""Template context shared by all CloudDesk pages."""

from django.conf import settings


def clouddesk_settings(request):
    return {
        "app_name": "CloudDesk",
        "max_upload_mb": settings.MAX_UPLOAD_BYTES // (1024 * 1024),
        "csp_nonce": getattr(request, "csp_nonce", ""),
    }
