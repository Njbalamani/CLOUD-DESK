"""Dashboard and analytics API endpoints."""

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.analytics import dashboard_data
from apps.core.api import workspace_from_request
from apps.core.exceptions import ForbiddenError
from apps.core.permissions import is_workspace_member


class DashboardView(APIView):
    def get(self, request):
        workspace = workspace_from_request(request, required=False)
        if workspace and not is_workspace_member(request.user, workspace):
            raise ForbiddenError("You cannot view this workspace dashboard")
        return Response(dashboard_data(request.user, workspace))


class StorageAnalyticsView(APIView):
    def get(self, request):
        return Response(dashboard_data(request.user)["totals"])
