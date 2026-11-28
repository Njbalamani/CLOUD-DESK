"""Attach request metadata to the audit context for the duration of a request."""

from apps.audit.context import clear_request_context, set_request_context


class AuditContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        set_request_context(request)
        try:
            return self.get_response(request)
        finally:
            clear_request_context()
