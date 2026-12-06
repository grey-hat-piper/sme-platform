"""Single-owner access: `Authorization: Bearer <token>` issued by /api/auth/login/ (see passcode.py)."""
from rest_framework.authentication import BaseAuthentication, get_authorization_header


class OwnerUser:
    """Principal for passcode login (single owner)."""

    is_authenticated = True
    is_anonymous = False
    is_owner = True
    id = "owner"

    def __str__(self):
        return "owner"


class PasscodeTokenAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        from . import passcode

        parts = get_authorization_header(request).split()
        if len(parts) != 2 or parts[0].lower() != b"bearer":
            return None
        if passcode.verify_token(parts[1].decode()):
            return OwnerUser(), None
        return None
