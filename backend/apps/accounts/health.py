from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    """Public, secret-free status for deployment checks. Reports booleans/counts only, never connection details."""
    out = {"api": True, "passcode_configured": bool(settings.OWNER_PASSCODE_HASH), "database": False,
           "migrations_pending": None}
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        out["database"] = True
        ex = MigrationExecutor(connection)
        out["migrations_pending"] = len(ex.migration_plan(ex.loader.graph.leaf_nodes()))
    except Exception as exc:  # report the class only; messages can contain host names
        out["database_error"] = type(exc).__name__
    out["ready"] = out["database"] and out["migrations_pending"] == 0 and out["passcode_configured"]
    return Response(out)
