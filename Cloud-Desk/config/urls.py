"""Root URL configuration for CloudDesk."""

from __future__ import annotations

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class APIRootView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "name": "CloudDesk API",
                "version": "1.0.0",
                "endpoints": {
                    "auth": "/api/v1/auth/",
                    "workspaces": "/api/v1/workspaces/",
                    "files": "/api/v1/files/",
                    "sharing": "/api/v1/sharing/",
                    "ai": "/api/v1/ai/",
                    "analytics": "/api/v1/analytics/",
                    "notifications": "/api/v1/notifications/",
                    "audit": "/api/v1/audit/",
                },
            }
        )


api_patterns = [
    path("", APIRootView.as_view(), name="api-root"),
    path("auth/", include("apps.accounts.urls")),
    path("workspaces/", include("apps.workspaces.urls")),
    path("files/", include("apps.files.urls")),
    path("sharing/", include("apps.sharing.urls")),
    path("ai/", include("apps.ai.urls")),
    path("analytics/", include("apps.core.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("audit/", include("apps.audit.urls")),
]

web_patterns = [
    path("", include("apps.core.web_urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_patterns)),
    path("", include(web_patterns)),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
