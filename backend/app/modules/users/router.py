import uuid
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import EmailStr, Field
from sqlalchemy import func, select

from app.core import email, ratelimit
from app.core.api import Data, Schema
from app.core.config import get_settings
from app.core.errors import Conflict, Forbidden
from app.core.permissions import ROLES
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import OrganizationMember, User
from app.modules.activity import service as activity
from app.modules.auth import service as auth

router = APIRouter(prefix="/users", tags=["users"])

RoleCode = Literal[tuple(ROLES)]


class InviteIn(Schema):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    role: RoleCode


class MemberUpdate(Schema):
    role: RoleCode | None = None
    is_active: bool | None = None


class MemberOut(Schema):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    role_name: str
    is_active: bool
    pending: bool


class InviteOut(MemberOut):
    invite_url: str | None
    emailed: bool


class RoleOut(Schema):
    code: str
    name: str
    permissions: list[str]


def _member(member: OrganizationMember, user: User) -> dict:
    return {
        "id": member.id, "user_id": user.id, "email": user.email,
        # Someone else's account name is not disclosed until they accept.
        "full_name": user.full_name if member.accepted_at or not user.password_hash else user.email,
        "role": member.role_code, "role_name": ROLES[member.role_code][0],
        "is_active": member.is_active, "pending": member.accepted_at is None,
    }


@router.get("/roles", response_model=Data[list[RoleOut]])
def roles(ctx: Ctx = Depends(require("members:read"))):
    return {"data": [{"code": c, "name": n, "permissions": sorted(p)} for c, (n, p) in ROLES.items()]}


@router.get("", response_model=Data[list[MemberOut]])
def list_members(ctx: Ctx = Depends(require("members:read"))):
    rows = ctx.db.execute(
        tenant_select(ctx, OrganizationMember)
        .add_columns(User)
        .join(User, User.id == OrganizationMember.user_id)
        .order_by(User.full_name)
    ).all()
    return {"data": [_member(m, u) for m, u in rows]}


@router.post("/invitations", status_code=201, response_model=Data[InviteOut])
def invite(body: InviteIn, tasks: BackgroundTasks, ctx: Ctx = Depends(require("members:write"))):
    if body.role == "owner" and ctx.role != "owner":
        raise Forbidden("Only an owner can add another owner.")
    # Invitations send mail to arbitrary addresses, so they are capped.
    ratelimit.hit(f"invite:{ctx.org_id}", 30, 3600)
    ratelimit.hit(f"invite-user:{ctx.user.id}", 60, 86400)
    db = ctx.db
    user = auth.find_user(db, body.email)
    if user is None:
        user = User(email=body.email.lower(), full_name=body.full_name)
        db.add(user)
        db.flush()
    member = db.scalars(
        tenant_select(ctx, OrganizationMember).where(OrganizationMember.user_id == user.id).with_for_update()
    ).first()
    if member and member.accepted_at:
        raise Conflict("This person is already on your team.")
    if member and member.role_code == "owner" and ctx.role != "owner":
        raise Forbidden("Only an owner can change an owner.")
    if member:
        member.role_code = body.role
    else:
        member = OrganizationMember(organization_id=ctx.org_id, user_id=user.id, role_code=body.role)
        db.add(member)
        db.flush()

    token = auth.create_user_token(db, user.id, "invite", timedelta(days=7), membership_id=member.id)
    url = f"{get_settings().app_base_url}/accept-invitation?token={token}"
    # Whoever holds the link sets the password. The inviter gets it only for an account that is
    # new and belongs here alone; anyone with an existing account must receive it by email.
    elsewhere = db.scalar(
        select(func.count())
        .select_from(OrganizationMember)
        .where(OrganizationMember.user_id == user.id, OrganizationMember.organization_id != ctx.org_id)
    )
    private = user.password_hash is None and not elsewhere
    tasks.add_task(
        email.send_email, user.email, f"You are invited to {ctx.org.name} on CollectFlow",
        f"Accept within 7 days and choose your password:\n\n{url}\n",
    )
    activity.record(ctx, "invited", "member", member.id, f"Invited {user.email} as {ROLES[body.role][0]}")
    db.commit()
    data = _member(member, user)
    if not private:
        data["full_name"] = body.full_name
    return {"data": {**data, "invite_url": url if private else None, "emailed": email.can_deliver()}}


@router.patch("/{member_id}", response_model=Data[MemberOut])
def update_member(member_id: uuid.UUID, body: MemberUpdate, ctx: Ctx = Depends(require("members:write"))):
    # Lock the owners first so two concurrent demotions cannot leave the organisation without one.
    owners = ctx.db.scalars(
        tenant_select(ctx, OrganizationMember)
        .where(
            OrganizationMember.role_code == "owner",
            OrganizationMember.is_active,
            OrganizationMember.accepted_at.is_not(None),
        )
        .with_for_update()
    ).all()
    member = get_owned(ctx, OrganizationMember, member_id, for_update=True)
    updates = body.model_dump(exclude_none=True)
    new_role = updates.get("role", member.role_code)
    new_active = updates.get("is_active", member.is_active)
    if "owner" in (member.role_code, new_role) and ctx.role != "owner":
        raise Forbidden("Only an owner can change an owner.")
    active_owner = member.role_code == "owner" and member.is_active and member.accepted_at is not None
    losing_owner = active_owner and (new_role != "owner" or not new_active)
    if losing_owner and len(owners) <= 1:
        raise Conflict("An organisation must keep at least one active owner.")
    changes = {}
    if new_role != member.role_code:
        changes["role"] = [member.role_code, new_role]
        member.role_code = new_role
    if new_active != member.is_active:
        changes["is_active"] = [str(member.is_active), str(new_active)]
        member.is_active = new_active
    user = ctx.db.get(User, member.user_id)
    if changes:
        activity.record(ctx, "updated", "member", member.id, f"Updated {user.email}", changes)
    ctx.db.commit()
    return {"data": _member(member, user)}
