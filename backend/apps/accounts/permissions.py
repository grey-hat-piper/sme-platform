from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    """Owner-only system: only a valid passcode token gets in (fails closed)."""

    message = "Owner access required."

    def has_permission(self, request, view):
        return bool(getattr(request.user, "is_owner", False))
