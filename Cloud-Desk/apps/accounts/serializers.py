"""Account and workspace serializers."""

from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.accounts.models import User
from apps.workspaces.models import Workspace, WorkspaceMember, WorkspaceRole


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    workspace_name = serializers.CharField(write_only=True, required=False, default="My Workspace")

    class Meta:
        model = User
        fields = ("id", "email", "password", "first_name", "last_name", "workspace_name")
        extra_kwargs = {"first_name": {"required": False}, "last_name": {"required": False}}

    def validate_email(self, value):
        value = User.objects.normalize_email(value)
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists")
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        workspace_name = validated_data.pop("workspace_name")
        user = User.objects.create_user(**validated_data)
        return user, workspace_name


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        user = authenticate(email=attrs["email"].lower(), password=attrs["password"])
        if not user or not user.is_active:
            raise serializers.ValidationError("Invalid email or password")
        attrs["user"] = user
        return attrs


class UserSerializer(serializers.ModelSerializer):
    display_name = serializers.ReadOnlyField()
    is_admin = serializers.ReadOnlyField()

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "display_name",
            "is_admin",
            "bio",
            "phone_number",
            "time_zone",
            "email_verified",
            "date_joined",
            "created_at",
        )
        read_only_fields = ("id", "email", "date_joined", "created_at", "is_admin", "email_verified")


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        validate_password(value)
        return value


class WorkspaceSerializer(serializers.ModelSerializer):
    used_bytes = serializers.ReadOnlyField()
    available_bytes = serializers.ReadOnlyField()
    role = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = (
            "id",
            "name",
            "slug",
            "description",
            "owner",
            "quota_bytes",
            "used_bytes",
            "available_bytes",
            "role",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "slug", "owner", "used_bytes", "available_bytes", "role", "created_at", "updated_at")

    def get_role(self, obj):
        request = self.context.get("request")
        if not request:
            return None
        if request.user.is_superuser:
            return WorkspaceRole.OWNER
        member = WorkspaceMember.objects.filter(workspace=obj, user=request.user).first()
        return member.role if member else None


class WorkspaceMemberSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    display_name = serializers.CharField(source="user.display_name", read_only=True)

    class Meta:
        model = WorkspaceMember
        fields = (
            "id",
            "workspace",
            "user",
            "user_email",
            "display_name",
            "role",
            "invited_by",
            "joined_at",
            "updated_at",
        )
        read_only_fields = ("id", "workspace", "user_email", "display_name", "invited_by", "joined_at", "updated_at")
