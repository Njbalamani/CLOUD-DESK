"""Notification inbox API endpoints."""

from __future__ import annotations

from django.utils import timezone
from rest_framework.response import Response
from rest_framework.status import HTTP_204_NO_CONTENT
from rest_framework.views import APIView

from apps.core.pagination import CloudDeskPagination
from apps.notifications.models import Notification
from apps.notifications.serializers import NotificationSerializer


class NotificationListView(APIView):
    def get(self, request):
        notifications = Notification.objects.filter(recipient=request.user).select_related("workspace", "file")
        unread_only = request.query_params.get("unread") in {"1", "true", "yes"}
        if unread_only:
            notifications = notifications.filter(is_read=False)
        unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        paginator = CloudDeskPagination()
        page = paginator.paginate_queryset(notifications, request)
        response = paginator.paginated_response(NotificationSerializer(page or [], many=True).data)
        response.data["unread_count"] = unread_count
        return response


class NotificationDetailView(APIView):
    def patch(self, request, pk):
        notification = Notification.objects.filter(pk=pk, recipient=request.user).first()
        if not notification:
            return Response(status=HTTP_404)
        notification.is_read = bool(request.data.get("is_read", True))
        notification.read_at = timezone.now() if notification.is_read else None
        notification.save(update_fields=["is_read", "read_at"])
        return Response(NotificationSerializer(notification).data)

    def delete(self, request, pk):
        Notification.objects.filter(pk=pk, recipient=request.user).delete()
        return Response(status=HTTP_204_NO_CONTENT)


HTTP_404 = 404


class MarkAllReadView(APIView):
    def post(self, request):
        updated = Notification.objects.filter(recipient=request.user, is_read=False).update(
            is_read=True, read_at=timezone.now()
        )
        return Response({"updated": updated})
