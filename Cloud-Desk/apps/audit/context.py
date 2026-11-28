"""Structured audit logging helpers with request context."""

from __future__ import annotations

from contextvars import ContextVar

from apps.audit.models import AuditLog, AuditSeverity

_request_context: ContextVar[dict | None] = ContextVar("clouddesk_request_context", default=None)


def set_request_context(request) -> None:
    user_agent = request.META.get("HTTP_USER_AGENT", "")
    x_forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = x_forwarded.split(",")[0].strip() if x_forwarded else request.META.get("REMOTE_ADDR")
    _request_context.set({"ip_address": ip or None, "user_agent": user_agent[:500]})


def clear_request_context() -> None:
    _request_context.set({})


def log_action(
    actor,
    action: str,
    *,
    workspace=None,
    file=None,
    target_type: str = "",
    target_id="",
    severity: str = AuditSeverity.INFO,
    metadata: dict | None = None,
    ip_address=None,
    user_agent: str = "",
) -> AuditLog:
    context = _request_context.get() or {}
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        workspace=workspace,
        file=file,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id else "",
        severity=severity,
        ip_address=ip_address or context.get("ip_address"),
        user_agent=user_agent or context.get("user_agent", ""),
        metadata=metadata or {},
    )
