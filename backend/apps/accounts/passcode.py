"""Owner passcode login. Only a salted PBKDF2 hash (env OWNER_PASSCODE_HASH) is stored; the passcode itself is never
in the code or repository. Successful login returns a signed, expiring token."""
import hashlib
import hmac
import secrets

from django.conf import settings
from django.core import signing

SALT = "sme-owner-session"
ITERATIONS = 600_000


def make_hash(passcode: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", passcode.encode(), salt.encode(), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


def check_passcode(passcode: str) -> bool:
    stored = settings.OWNER_PASSCODE_HASH
    try:
        algo, iters, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", passcode.encode(), salt.encode(), int(iters)).hex()
        return hmac.compare_digest(candidate, digest)
    except (ValueError, AttributeError):
        return False  # not configured or malformed: fail closed


def issue_token() -> str:
    return signing.dumps({"owner": True}, salt=SALT)


def verify_token(token: str) -> bool:
    try:
        return bool(signing.loads(token, salt=SALT, max_age=settings.SESSION_TOKEN_HOURS * 3600).get("owner"))
    except signing.BadSignature:
        return False
