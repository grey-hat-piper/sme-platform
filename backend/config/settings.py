import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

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
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Supabase Postgres is the primary database; SQLite fallback is for local tests only.
_db_url = os.environ.get("DATABASE_URL")
DATABASES = {
    "default": dj_database_url.parse(_db_url, conn_max_age=60)
    if _db_url
    else {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}
}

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
