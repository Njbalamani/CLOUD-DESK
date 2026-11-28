"""Server-rendered page entry points for the CloudDesk UI."""

from __future__ import annotations

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from apps.accounts.models import User
from apps.audit.context import log_action
from apps.files.services import create_workspace


def landing(request):
    return render(request, "landing.html")


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return JsonResponse({"status": "ok", "database": "ok"})
    except Exception as exc:
        return JsonResponse({"status": "error", "database": str(exc)}, status=503)


@require_http_methods(["GET", "POST"])
def login_page(request):
    if request.user.is_authenticated:
        return redirect("web:dashboard")
    error = ""
    if request.method == "POST":
        user = authenticate(
            request, email=request.POST.get("email", "").lower(), password=request.POST.get("password", "")
        )
        if user:
            login(request, user)
            log_action(user, "user.login_web", target_type="user", target_id=user.pk)
            return redirect(request.GET.get("next", "web:dashboard"))
        error = "Invalid email or password"
    return render(request, "accounts/login.html", {"error": error})


@require_http_methods(["GET", "POST"])
def register_page(request):
    if request.user.is_authenticated:
        return redirect("web:dashboard")
    error = ""
    if request.method == "POST":
        email = User.objects.normalize_email(request.POST.get("email", ""))
        password = request.POST.get("password", "")
        if User.objects.filter(email__iexact=email).exists():
            error = "An account with this email already exists"
        elif len(password) < 8:
            error = "Password must be at least 8 characters"
        else:
            user = User.objects.create_user(
                email=email,
                password=password,
                first_name=request.POST.get("first_name", ""),
                last_name=request.POST.get("last_name", ""),
            )
            workspace = create_workspace(user, name=request.POST.get("workspace_name", "My Workspace"))
            login(request, user)
            log_action(user, "user.registered_web", workspace=workspace, target_type="user", target_id=user.pk)
            return redirect("web:dashboard")
    return render(request, "accounts/register.html", {"error": error})


def logout_page(request):
    logout(request)
    return redirect("web:landing")


@login_required
def dashboard_page(request):
    return render(request, "workspace/dashboard.html")


@login_required
def explorer_page(request):
    return render(request, "workspace/explorer.html")


@login_required
def account_page(request):
    return render(request, "workspace/account.html")


@login_required
def shared_page(request):
    return render(request, "workspace/shared.html")


@login_required
def workspace_page(request):
    return render(request, "workspace/settings.html")


@login_required
def notifications_page(request):
    return render(request, "workspace/notifications.html")


@login_required
def audit_page(request):
    return render(request, "workspace/audit.html")


def share_page(request, token):
    return render(request, "workspace/share.html", {"share_token": token})
