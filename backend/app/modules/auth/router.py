from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Header, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import email, ratelimit
from app.core.api import Data
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError, Forbidden, Unauthorized
from app.core.permissions import ROLES
from app.core.security import create_access_token, verify_password
from app.core.tenancy import current_user
from app.models import Organization, OrganizationMember, User
from app.modules.auth import schemas, service

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE = "cf_refresh"
COOKIE_PATH = "/api/v1/auth"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _require_client_header(x_collectflow_client: str | None = Header(None)) -> None:
    # A custom header cannot be sent cross-site without a CORS preflight, which we never grant.
    if not x_collectflow_client:
        raise Forbidden("Missing client header.")


def _start_session(db: Session, response: Response, user: User, refresh: str | None = None) -> dict:
    refresh = refresh or service.issue_refresh(db, user.id)
    db.commit()
    settings = get_settings()
    response.set_cookie(
        COOKIE, refresh, max_age=settings.refresh_token_days * 86400, path=COOKIE_PATH,
        httponly=True, secure=settings.cookie_secure, samesite="strict",
    )
    token = create_access_token(user.id, user.session_version)
    return {"data": {"access_token": token, "user": user}}


@router.post("/register", status_code=201, response_model=Data[schemas.SessionOut])
def register(body: schemas.RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ratelimit.hit(f"register:{_client_ip(request)}", 20, 3600)
    user = service.register(db, body.email, body.password, body.full_name.strip())
    return _start_session(db, response, user)


@router.post("/login", response_model=Data[schemas.SessionOut])
def login(body: schemas.LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ratelimit.hit(f"login-ip:{_client_ip(request)}", 60, 900)
    # Tight per address and client; looser per address, so a stranger cannot easily lock someone out.
    ratelimit.hit(f"login:{body.email.lower()}:{_client_ip(request)}", 10, 900)
    ratelimit.hit(f"login-email:{body.email.lower()}", 50, 900)
    return _start_session(db, response, service.authenticate(db, body.email, body.password))


@router.post("/refresh", response_model=Data[schemas.SessionOut], dependencies=[Depends(_require_client_header)])
def refresh(response: Response, cf_refresh: str | None = Cookie(None), db: Session = Depends(get_db)):
    if not cf_refresh:
        raise Unauthorized("Please sign in.")
    user, token = service.rotate_refresh(db, cf_refresh)
    return _start_session(db, response, user, token)


@router.post("/logout", response_model=Data[schemas.MessageOut], dependencies=[Depends(_require_client_header)])
def logout(response: Response, cf_refresh: str | None = Cookie(None), db: Session = Depends(get_db)):
    if cf_refresh:
        service.end_session(db, cf_refresh)
        db.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
    return {"data": {"message": "Signed out."}}


@router.post("/forgot-password", response_model=Data[schemas.MessageOut])
def forgot_password(
    body: schemas.ForgotIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    ratelimit.hit(f"forgot-ip:{_client_ip(request)}", 20, 3600)
    ratelimit.hit(f"forgot:{body.email.lower()}", 5, 3600)
    user = service.find_user(db, body.email)
    if user and user.is_active:
        token = service.create_user_token(db, user.id, "reset", timedelta(hours=1))
        db.commit()
        link = f"{get_settings().app_base_url}/reset-password?token={token}"
        tasks.add_task(
            email.send_email, user.email, "Reset your CollectFlow password",
            f"Use this link within one hour:\n\n{link}\n",
        )
    return {"data": {"message": "If that account exists, a reset link has been sent."}}


@router.post("/reset-password", response_model=Data[schemas.MessageOut])
def reset_password(body: schemas.TokenPasswordIn, db: Session = Depends(get_db)):
    user, _ = service.consume_user_token(db, body.token, "reset")
    service.set_password(db, user, body.password)
    db.commit()
    return {"data": {"message": "Password updated. Please sign in."}}


@router.post("/accept-invitation", response_model=Data[schemas.SessionOut])
def accept_invitation(body: schemas.TokenPasswordIn, response: Response, db: Session = Depends(get_db)):
    user, membership_id = service.consume_user_token(db, body.token, "invite")
    member = db.get(OrganizationMember, membership_id) if membership_id else None
    if member is None:
        raise AppError("This link is invalid or has expired.", code="invalid_token")
    # Following the link proves control of the invitation, so the password is (re)set here.
    service.set_password(db, user, body.password)
    member.accepted_at = datetime.now(UTC)
    return _start_session(db, response, user)


def _me(db: Session, user: User) -> dict:
    rows = db.execute(
        select(OrganizationMember.role_code, Organization.id, Organization.name)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .where(
            OrganizationMember.user_id == user.id,
            OrganizationMember.is_active,
            OrganizationMember.accepted_at.is_not(None),
        )
        .order_by(Organization.name)
    ).all()
    return {
        "data": {
            "id": user.id, "email": user.email, "full_name": user.full_name, "phone": user.phone,
            "memberships": [
                {
                    "organization_id": org_id, "organization_name": name, "role": role,
                    "role_name": ROLES[role][0], "permissions": sorted(ROLES[role][1]),
                }
                for role, org_id, name in rows
            ],
        }
    }


@router.get("/me", response_model=Data[schemas.MeOut])
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _me(db, user)


@router.patch("/me", response_model=Data[schemas.MeOut])
def update_me(body: schemas.ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.full_name, user.phone = body.full_name, body.phone or None
    db.commit()
    return _me(db, user)


@router.post("/change-password", response_model=Data[schemas.SessionOut])
def change_password(
    body: schemas.ChangePasswordIn,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    ratelimit.hit(f"change-password:{user.id}", 10, 900)
    if not verify_password(body.current_password, user.password_hash):
        raise AppError("Your current password is incorrect.", code="wrong_password")
    service.set_password(db, user, body.new_password)
    return _start_session(db, response, user)
