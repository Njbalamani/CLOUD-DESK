"""Read-only audit trail endpoints."""

import csv
import io

from django.http import HttpResponse
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.core.pagination import CloudDeskPagination
from apps.core.permissions import accessible_workspaces


class AuditLogListView(APIView):
    def get(self, request):
        logs = AuditLog.objects.filter(workspace__in=accessible_workspaces(request.user)) | AuditLog.objects.filter(
            actor=request.user
        )
        action = request.query_params.get("action")
        if action:
            logs = logs.filter(action__icontains=action)
        severity = request.query_params.get("severity")
        if severity:
            logs = logs.filter(severity=severity)
        logs = logs.select_related("actor", "workspace", "file").distinct().order_by("-created_at")
        if request.query_params.get("export") == "csv":
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(
                [
                    "created_at",
                    "actor",
                    "action",
                    "severity",
                    "workspace",
                    "file",
                    "ip_address",
                    "target_id",
                    "metadata",
                ]
            )
            for log in logs[:5000]:
                writer.writerow(
                    [
                        log.created_at.isoformat(),
                        log.actor.email if log.actor else "",
                        log.action,
                        log.severity,
                        log.workspace.name if log.workspace else "",
                        log.file.name if log.file else "",
                        log.ip_address or "",
                        log.target_id or "",
                        log.metadata,
                    ]
                )
            response = HttpResponse(output.getvalue(), content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = 'attachment; filename="clouddesk-audit.csv"'
            return response
        paginator = CloudDeskPagination()
        page = paginator.paginate_queryset(logs, request)
        return paginator.paginated_response(AuditLogSerializer(page or [], many=True).data)
