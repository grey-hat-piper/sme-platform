"""Supabase Storage helper. Bucket must be PRIVATE; files are reached only through short-lived signed URLs
issued by Django after the owner check. Needs SUPABASE_SERVICE_ROLE_KEY (server-side only, never in the frontend)."""
import json
import re
import urllib.request
import uuid
from urllib.parse import quote

from django.conf import settings

ALLOWED_EXT = {"pdf", "png", "jpg", "jpeg", "xlsx", "xls", "csv", "doc", "docx", "txt"}
MAX_BYTES = 15 * 1024 * 1024


class StorageError(Exception):
    pass


def build_path(prefix: str, filename: str) -> str:
    base, _, ext = filename.rpartition(".")
    ext = ext.lower()
    if ext not in ALLOWED_EXT:
        raise StorageError(f"File type .{ext} is not allowed.")
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", base).strip("-")[:60] or "file"
    return f"{prefix}/{uuid.uuid4().hex[:12]}-{safe}.{ext}"


def _call(method: str, path: str, body: dict | None = None) -> dict:
    if not (settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY):
        raise StorageError("Storage is not configured (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY).")
    key = settings.SUPABASE_SERVICE_ROLE_KEY
    req = urllib.request.Request(
        f"{settings.SUPABASE_URL}/storage/v1/{path}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {key}", "apikey": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read() or b"{}")
    except Exception as exc:
        raise StorageError(f"Storage request failed: {exc}")


def signed_upload_url(path: str) -> str:
    data = _call("POST", f"object/upload/sign/{settings.SUPABASE_BUCKET}/{quote(path)}")
    url = data.get("url", "")
    return url if url.startswith("http") else f"{settings.SUPABASE_URL}/storage/v1{url}"


def signed_download_url(path: str, expires_in: int = 300) -> str:
    data = _call("POST", f"object/sign/{settings.SUPABASE_BUCKET}/{quote(path)}", {"expiresIn": expires_in})
    url = data.get("signedURL", "")
    return url if url.startswith("http") else f"{settings.SUPABASE_URL}/storage/v1{url}"
