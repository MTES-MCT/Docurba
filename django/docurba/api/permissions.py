from django.contrib.auth.models import User
from django.http import HttpRequest
from rest_framework.permissions import BasePermission


def is_authenticated_with_profile(user: User | None) -> bool:
    return user and user.is_authenticated and hasattr(user, "profile")


def is_verified(user: User | None) -> bool:
    return is_authenticated_with_profile(user) and user.profile.verified


class IsVerified(BasePermission):
    """Allows access only to verified users."""

    def has_permission(self, request: HttpRequest, view) -> bool:  # noqa: ANN001, ARG002
        return is_verified(request.user)
