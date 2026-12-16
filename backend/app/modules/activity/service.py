import uuid

from app.core.tenancy import Ctx
from app.models import ActivityLog


def record(
    ctx: Ctx, action: str, entity_type: str, entity_id: uuid.UUID, summary: str, changes: dict | None = None
) -> None:
    """Add an audit entry to the caller's transaction."""
    ctx.db.add(
        ActivityLog(
            organization_id=ctx.org_id, actor_id=ctx.user.id, action=action, entity_type=entity_type,
            entity_id=entity_id, summary=summary[:300], changes=changes,
        )
    )


def diff(obj, updates: dict) -> dict:
    """{field: [old, new]} for values that actually change, JSON-safe."""
    return {
        key: [None if getattr(obj, key) is None else str(getattr(obj, key)), None if new is None else str(new)]
        for key, new in updates.items()
        if getattr(obj, key) != new
    }
