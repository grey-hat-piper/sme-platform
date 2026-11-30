import time

from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from . import passcode


class LoginThrottle(SimpleRateThrottle):
    """Per-IP limit on login attempts (rate set in settings). Best-effort on serverless: the counter is per instance."""

    scope = "login"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def login(request):
    code = str(request.data.get("passcode", ""))
    if not code or not passcode.check_passcode(code):
        time.sleep(1)  # slow down guessing
        return Response({"detail": "Incorrect passcode."}, status=401)
    return Response({"token": passcode.issue_token()})
