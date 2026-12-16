import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, update

from app.core.api import Data, Page, Paging, Schema, paginate
from app.core.errors import NotFound
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(Schema):
    id: uuid.UUID
    kind: str
    title: str
    link: str
    read_at: datetime | None
    created_at: datetime


class CountOut(Schema):
    unread: int


def _unread(ctx: Ctx) -> int:
    return ctx.db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.organization_id == ctx.org_id,
            Notification.user_id == ctx.user.id,
            Notification.read_at.is_(None),
        )
    )


@router.get("", response_model=Page[NotificationOut])
def list_notifications(unread: bool = False, paging: Paging = Depends(), ctx: Ctx = Depends(require())):
    query = tenant_select(ctx, Notification).where(Notification.user_id == ctx.user.id)
    if unread:
        query = query.where(Notification.read_at.is_(None))
    rows, meta = paginate(ctx.db, query.order_by(Notification.created_at.desc(), Notification.id), paging)
    return {"data": [r[0] for r in rows], "meta": meta}


@router.get("/unread-count", response_model=Data[CountOut])
def unread_count(ctx: Ctx = Depends(require())):
    return {"data": {"unread": _unread(ctx)}}


@router.post("/read-all", response_model=Data[CountOut])
def read_all(ctx: Ctx = Depends(require())):
    ctx.db.execute(
        update(Notification)
        .where(
            Notification.organization_id == ctx.org_id,
            Notification.user_id == ctx.user.id,
            Notification.read_at.is_(None),
        )
        .values(read_at=datetime.now(UTC))
    )
    ctx.db.commit()
    return {"data": {"unread": 0}}


@router.post("/{notification_id}/read", response_model=Data[CountOut])
def read_one(notification_id: uuid.UUID, ctx: Ctx = Depends(require())):
    notification = get_owned(ctx, Notification, notification_id, for_update=True)
    if notification.user_id != ctx.user.id:
        raise NotFound("Record not found.")
    notification.read_at = notification.read_at or datetime.now(UTC)
    ctx.db.commit()
    return {"data": {"unread": _unread(ctx)}}
