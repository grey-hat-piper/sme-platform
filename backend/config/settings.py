import os
import sys
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# Local development: read .env (backend/.env, then repo-root .env). On Vercel the real environment variables win.
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key")
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
# Vercel injects these for each deployment; add them so the service accepts its own domains.
ALLOWED_HOSTS += [h for h in (os.environ.get("VERCEL_URL"), os.environ.get("VERCEL_PROJECT_PRODUCTION_URL"),
                              os.environ.get("VERCEL_BRANCH_URL")) if h]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "apps.core",
    "apps.accounts",
    "apps.finance",
    "apps.contracts",
    "apps.procurement",
    "apps.billing",
    "apps.sheets",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Supabase Postgres is the primary database; SQLite fallback is for local tests only.
def _database_from_url(url: str) -> dict:
    """Parse DATABASE_URL with readable errors (the value itself is never printed: it contains a password).
    The project standard is the Supabase TRANSACTION pooler, port 6543, via psycopg2."""
    from django.core.exceptions import ImproperlyConfigured

    url = url.strip()
    if not url.startswith(("postgresql://", "postgres://")):
        raise ImproperlyConfigured("DATABASE_URL must start with postgresql:// (Supabase > Connect > Transaction pooler).")
    if "[" in url or "]" in url:
        raise ImproperlyConfigured("DATABASE_URL still has [square brackets]: replace [YOUR-DATABASE-PASSWORD] with the real password, without brackets.")
    if url.count("@") != 1:
        raise ImproperlyConfigured("DATABASE_URL must contain exactly one '@'. Percent-encode special characters in the password (@ -> %40, / -> %2F, : -> %3A, # -> %23, % -> %25).")
    cfg = dj_database_url.parse(url, conn_max_age=0, engine="django.db.backends.postgresql")
    if str(cfg.get("PORT")) != "6543":
        raise ImproperlyConfigured(
            f"DATABASE_URL must use the Supabase transaction pooler on port 6543, but port {cfg.get('PORT') or 'none (defaults to 5432)'} "
            f"was found on host '{cfg.get('HOST')}'. Edit DATABASE_URL (in .env, or the shell) so it ends with ...pooler.supabase.com:6543/postgres")
    # Transaction pooler: a fresh connection per request, and no server-side cursors.
    cfg["CONN_MAX_AGE"] = 0
    cfg["DISABLE_SERVER_SIDE_CURSORS"] = True
    cfg["OPTIONS"] = {"sslmode": "require"}
    return cfg


_db_url = os.environ.get("DATABASE_URL")
if "test" in sys.argv:
    # Automated tests run on a throwaway in-memory database and never touch Supabase.
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
elif _db_url:
    DATABASES = {"default": _database_from_url(_db_url)}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TIME_ZONE = "Africa/Accra"
USE_TZ = True
STATIC_URL = "static/"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.PasscodeTokenAuthentication",
        "apps.accounts.authentication.SupabaseJWTAuthentication",
    ],
    "DEFAULT_THROTTLE_RATES": {"login": "10/min"},
    "DEFAULT_PERMISSION_CLASSES": ["apps.accounts.permissions.IsOwner"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

# Same-origin on Vercel, so CORS is only needed for a separately hosted frontend.
CORS_ALLOWED_ORIGINS = [o for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if o]

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_JWT_SECRET = os.environ.get("SUPABASE_JWT_SECRET", "")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")  # server-side only
SUPABASE_BUCKET = os.environ.get("SUPABASE_BUCKET", "sme-documents")  # must be a PRIVATE bucket
OWNER_EMAILS = [e.strip().lower() for e in os.environ.get("OWNER_EMAILS", "").split(",") if e.strip()]

OWNER_PASSCODE_HASH = os.environ.get("OWNER_PASSCODE_HASH", "")  # pbkdf2 hash; see apps/accounts/passcode.py
SESSION_TOKEN_HOURS = int(os.environ.get("SESSION_TOKEN_HOURS", "12"))
DEFAULT_CURRENCY = "GHS"
