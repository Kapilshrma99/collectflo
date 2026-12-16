import uuid
from datetime import UTC, datetime
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends
from pydantic import EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app.core.api import Data, Schema
from app.core.db import get_db
from app.core.tenancy import Ctx, current_user, require
from app.models import Organization, OrganizationMember, User
from app.modules.activity import service as activity

router = APIRouter(prefix="/organizations", tags=["organizations"])

GSTIN_PATTERN = r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$"


class OrganizationIn(Schema):
    name: str = Field(min_length=1, max_length=160)
    gstin: str | None = Field(None, pattern=GSTIN_PATTERN)
    phone: str | None = Field(None, max_length=32)
    email: EmailStr | None = None
    address: str | None = Field(None, max_length=1000)
    timezone: str = "Asia/Kolkata"

    @field_validator("gstin", "phone", "email", "address", mode="before")
    @classmethod
    def blank_is_none(cls, value):
        return value or None

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value):
        if value not in available_timezones():
            raise ValueError("Unknown timezone.")
        return value


class OrganizationOut(Schema):
    id: uuid.UUID
    name: str
    gstin: str | None
    phone: str | None
    email: str | None
    address: str | None
    timezone: str


@router.post("", status_code=201, response_model=Data[OrganizationOut])
def create(body: OrganizationIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    org = Organization(**body.model_dump())
    db.add(org)
    db.flush()
    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role_code="owner",
                              accepted_at=datetime.now(UTC)))
    activity.record(Ctx(db, user, org, "owner"), "created", "organization", org.id, f"Created {org.name}")
    db.commit()
    return {"data": org}


@router.get("/current", response_model=Data[OrganizationOut])
def current(ctx: Ctx = Depends(require())):
    return {"data": ctx.org}


@router.patch("/current", response_model=Data[OrganizationOut])
def update(body: OrganizationIn, ctx: Ctx = Depends(require("org:write"))):
    updates = body.model_dump(exclude_unset=True)
    changes = activity.diff(ctx.org, updates)
    for key, value in updates.items():
        setattr(ctx.org, key, value)
    activity.record(ctx, "updated", "organization", ctx.org_id, "Updated organisation settings", changes)
    ctx.db.commit()
    return {"data": ctx.org}
