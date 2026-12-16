"""Authentication, organisation resolution and the only approved ways to query tenant data."""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.permissions import ROLES
from app.core.security import decode_access_token
from app.models import Organization, OrganizationMember, User

bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    claims = decode_access_token(credentials.credentials) if credentials else None
    if not claims:
        raise Unauthorized("Please sign in.")
    user = db.get(User, uuid.UUID(claims["sub"]))
    if not user or not user.is_active or user.session_version != claims["ver"]:
        raise Unauthorized("Please sign in.")
    return user


@dataclass
class Ctx:
    db: Session
    user: User
    org: Organization
    role: str

    @property
    def org_id(self) -> uuid.UUID:
        return self.org.id

    def can(self, permission: str) -> bool:
        return permission in ROLES[self.role][1]

    def ensure(self, permission: str) -> None:
        if not self.can(permission):
            raise Forbidden("Your role does not allow this action.")

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.org.timezone)).date()


def require(permission: str | None = None):
    """Dependency: an active member of the organisation in X-Organization-Id holding `permission`."""

    def dependency(
        x_organization_id: uuid.UUID = Header(...),
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ) -> Ctx:
        row = db.execute(
            select(OrganizationMember, Organization)
            .join(Organization, Organization.id == OrganizationMember.organization_id)
            .where(
                OrganizationMember.organization_id == x_organization_id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.is_active,
                OrganizationMember.accepted_at.is_not(None),
            )
        ).first()
        if not row:
            raise Forbidden("You do not have access to this organisation.")
        ctx = Ctx(db=db, user=user, org=row[1], role=row[0].role_code)
        if permission:
            ctx.ensure(permission)
        return ctx

    return dependency


def tenant_select(ctx: Ctx, model):
    return select(model).where(model.organization_id == ctx.org_id)


def get_owned(ctx: Ctx, model, record_id: uuid.UUID, *, for_update: bool = False):
    query = tenant_select(ctx, model).where(model.id == record_id)
    if for_update:
        query = query.with_for_update(key_share=True)
    record = ctx.db.scalars(query.execution_options(populate_existing=for_update)).first()
    if record is None:
        raise NotFound("Record not found.")
    return record
