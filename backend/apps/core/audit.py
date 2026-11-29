from .models import AuditLog


def log(actor, action, entity_type, entity_id, before=None, after=None, reason=""):
    return AuditLog.objects.create(
        actor=str(actor or ""), action=action, entity_type=entity_type,
        entity_id=str(entity_id), before=before, after=after, reason=reason,
    )
