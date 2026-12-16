import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends

from app.core.api import Data, Schema
from app.core.tenancy import Ctx, require, tenant_select
from app.models import ActivityLog, User

router = APIRouter(prefix="/activity", tags=["activity"])

# Seeing an entity's history needs the same right as seeing the entity.
READ_PERMISSION = {
    "customer": "customers:read", "invoice": "invoices:read", "payment": "payments:read",
    "dispute": "disputes:read", "followup": "followups:read", "promise": "followups:read",
    "member": "members:write", "organization": "org:write",
}


class ActivityOut(Schema):
    id: uuid.UUID
    action: str
    summary: str
    changes: dict | None
    actor_name: str | None
    created_at: datetime


@router.get("", response_model=Data[list[ActivityOut]])
def list_activity(
    entity_type: Literal[tuple(READ_PERMISSION)], entity_id: uuid.UUID, ctx: Ctx = Depends(require())
):
    ctx.ensure(READ_PERMISSION[entity_type])
    rows = ctx.db.execute(
        tenant_select(ctx, ActivityLog)
        .add_columns(User.full_name)
        .outerjoin(User, User.id == ActivityLog.actor_id)
        .where(ActivityLog.entity_type == entity_type, ActivityLog.entity_id == entity_id)
        .order_by(ActivityLog.created_at.desc())
        .limit(200)
    ).all()
    return {
        "data": [
            ActivityOut(
                id=a.id, action=a.action, summary=a.summary, changes=a.changes, actor_name=name,
                created_at=a.created_at,
            )
            for a, name in rows
        ]
    }
