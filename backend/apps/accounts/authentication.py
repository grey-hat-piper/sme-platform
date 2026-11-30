"""Server-side verification of Supabase Auth JWTs.

The frontend signs in with Supabase Auth and sends the access token as
`Authorization: Bearer <jwt>`. Django never trusts the client: it verifies the
signature itself (asymmetric JWKS for current projects, HS256 secret for legacy
ones) and checks issuer/audience/expiry.
"""
from functools import lru_cache

import jwt
from django.conf import settings
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication, get_authorization_header


class SupabaseUser:
    """Lightweight authenticated principal (no local user table needed yet)."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, claims: dict):
        self.id = claims["sub"]
        self.email = (claims.get("email") or "").lower()
        self.claims = claims

    def __str__(self):
        return self.email or self.id


@lru_cache(maxsize=1)
def _jwks_client():
    return jwt.PyJWKClient(f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json")


def decode_token(token: str) -> dict:
    options = {"require": ["exp", "sub"]}
    kwargs = dict(audience="authenticated", issuer=f"{settings.SUPABASE_URL}/auth/v1", options=options)
    header = jwt.get_unverified_header(token)
    if header.get("alg") == "HS256":
        if not settings.SUPABASE_JWT_SECRET:
            raise exceptions.AuthenticationFailed("HS256 token but SUPABASE_JWT_SECRET is not configured.")
        return jwt.decode(token, settings.SUPABASE_JWT_SECRET, algorithms=["HS256"], **kwargs)
    key = _jwks_client().get_signing_key_from_jwt(token).key
    return jwt.decode(token, key, algorithms=["RS256", "ES256"], **kwargs)


class SupabaseJWTAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise exceptions.AuthenticationFailed("Invalid Authorization header.")
        try:
            claims = decode_token(parts[1].decode())
        except jwt.PyJWTError as exc:
            raise exceptions.AuthenticationFailed(f"Invalid token: {exc}")
        return SupabaseUser(claims), claims


class OwnerUser:
    """Principal for passcode login (single owner)."""

    is_authenticated = True
    is_anonymous = False
    is_owner = True
    id = "owner"
    email = "owner"

    def __str__(self):
        return "owner"


class PasscodeTokenAuthentication(BaseAuthentication):
    """`Authorization: Bearer <token>` issued by /api/auth/login/. Tokens that are not ours are passed on
    to the next authenticator (Supabase JWT)."""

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
