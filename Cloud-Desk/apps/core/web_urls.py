"""Web UI routes."""

from django.urls import path

from . import web_views

app_name = "web"

urlpatterns = [
    path("", web_views.landing, name="landing"),
    path("health/", web_views.health, name="health"),
    path("login/", web_views.login_page, name="login"),
    path("register/", web_views.register_page, name="register"),
    path("logout/", web_views.logout_page, name="logout"),
    path("dashboard/", web_views.dashboard_page, name="dashboard"),
    path("files/", web_views.explorer_page, name="explorer"),
    path("shared/", web_views.shared_page, name="shared"),
    path("workspace/", web_views.workspace_page, name="workspace"),
    path("account/", web_views.account_page, name="account"),
    path("notifications/", web_views.notifications_page, name="notifications"),
    path("audit/", web_views.audit_page, name="audit"),
    path("share/<str:token>/", web_views.share_page, name="share"),
]
