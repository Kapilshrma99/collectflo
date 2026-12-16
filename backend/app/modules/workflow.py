"""Helpers shared by disputes, follow-ups and promises."""

import uuid

from app.core.errors import Unprocessable
from app.core.tenancy import Ctx, tenant_select
from app.models import OrganizationMember, User
from app.modules.notifications.service import notify


def ensure_assignable(ctx: Ctx, user_id: uuid.UUID) -> User:
    user = ctx.db.scalars(
        tenant_select(ctx, OrganizationMember)
        .with_only_columns(User)
        .select_from(OrganizationMember)
        .join(User, User.id == OrganizationMember.user_id)
        .where(
            OrganizationMember.user_id == user_id,
            OrganizationMember.is_active,
            OrganizationMember.accepted_at.is_not(None),
        )
    ).first()
    if not user:
        raise Unprocessable("Choose an active member of your team.", code="invalid_assignee")
    return user


def notify_assignee(ctx: Ctx, user_id: uuid.UUID, kind: str, title: str, link: str, key: str) -> None:
    """Tell someone about work given to them, unless they gave it to themselves."""
    if user_id != ctx.user.id:
        notify(ctx.db, ctx.org_id, user_id, kind, title, link, key)
