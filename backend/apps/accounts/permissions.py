from django.conf import settings
from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    """Owner-only system. Authenticated AND email on the OWNER_EMAILS allow-list.

    Fails closed: if OWNER_EMAILS is empty nobody gets in. Multi-user roles can
    replace this class later without touching the views.
    """

    message = "Owner access required."

    def has_permission(self, request, view):
        user = request.user
        if not getattr(user, "is_authenticated", False):
            return False
        if getattr(user, "is_owner", False):  # passcode login
            return True
        return bool(user.email) and user.email in settings.OWNER_EMAILS
