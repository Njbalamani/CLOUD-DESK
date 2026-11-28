"""Account API routes."""

from django.urls import path

from . import views

app_name = "accounts_api"

urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("token/rotate/", views.TokenRotateView.as_view(), name="token-rotate"),
    path("data/export/", views.DataExportView.as_view(), name="data-export"),
    path("password/change/", views.ChangePasswordView.as_view(), name="change-password"),
]
