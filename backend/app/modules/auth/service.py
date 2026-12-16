import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, Unauthorized
from app.core.security import hash_password, new_token, token_hash, verify_password
from app.models import RefreshToken, User, UserToken


def find_user(db: Session, email: str) -> User | None:
    return db.scalars(select(User).where(func.lower(User.email) == email.lower())).first()


def register(db: Session, email: str, password: str, full_name: str) -> User:
    if find_user(db, email):
        raise Conflict("An account with this email already exists.")
    user = User(email=email.lower(), full_name=full_name, password_hash=hash_password(password))
    db.add(user)
    db.flush()
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = find_user(db, email)
    if user:
        user = lock_user(db, user.id)
    ok = verify_password(password, user.password_hash if user else None)
    if not ok or not user.is_active:
        raise Unauthorized("Incorrect email or password.")
    return user


def issue_refresh(db: Session, user_id: uuid.UUID, family_id: uuid.UUID | None = None) -> str:
    token = new_token()
    db.add(
        RefreshToken(
            user_id=user_id, family_id=family_id or uuid.uuid4(), token_hash=token_hash(token),
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days),
        )
    )
    return token


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


def lock_user(db: Session, user_id: uuid.UUID) -> User:
    """Serialises token rotation against password changes and sign-out."""
    return db.scalars(
        select(User).where(User.id == user_id).with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).one()


def rotate_refresh(db: Session, token: str) -> tuple[User, str]:
    owner = db.scalar(select(RefreshToken.user_id).where(RefreshToken.token_hash == token_hash(token)))
    if owner:
        lock_user(db, owner)
    row = db.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash(token)).with_for_update()
    ).first()
    now = datetime.now(UTC)
    if not row or row.revoked_at or row.expires_at <= now:
        raise Unauthorized("Your session has ended. Please sign in again.")
    if row.used_at:
        # A rotated token presented again means it was copied: end the whole session.
        revoke_family(db, row.family_id)
        db.commit()
        raise Unauthorized("Your session has ended. Please sign in again.")
    user = db.get(User, row.user_id)
    if not user.is_active:
        raise Unauthorized("Your session has ended. Please sign in again.")
    row.used_at = now
    return user, issue_refresh(db, user.id, row.family_id)


def end_session(db: Session, token: str) -> None:
    row = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == token_hash(token))).first()
    if row:
        lock_user(db, row.user_id)
        revoke_family(db, row.family_id)


def create_user_token(
    db: Session, user_id: uuid.UUID, purpose: str, lifetime: timedelta,
    membership_id: uuid.UUID | None = None,
) -> str:
    # A new link replaces the previous one for the same purpose (and, for invitations, organisation).
    db.execute(
        update(UserToken)
        .where(
            UserToken.user_id == user_id, UserToken.purpose == purpose,
            UserToken.membership_id == membership_id, UserToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(UTC))
    )
    token = new_token()
    db.add(
        UserToken(
            user_id=user_id, purpose=purpose, token_hash=token_hash(token), membership_id=membership_id,
            expires_at=datetime.now(UTC) + lifetime,
        )
    )
    return token


def consume_user_token(db: Session, token: str, purpose: str) -> tuple[User, uuid.UUID | None]:
    """Returns the account and, for invitations, the membership being accepted."""
    row = db.scalars(
        select(UserToken)
        .where(UserToken.token_hash == token_hash(token), UserToken.purpose == purpose)
        .with_for_update()
    ).first()
    if not row or row.used_at or row.expires_at <= datetime.now(UTC):
        raise AppError("This link is invalid or has expired.", code="invalid_token")
    row.used_at = datetime.now(UTC)
    return db.get(User, row.user_id), row.membership_id


def set_password(db: Session, user: User, password: str) -> None:
    """Changing a password signs the user out everywhere and voids outstanding links."""
    user = lock_user(db, user.id)
    user.password_hash = hash_password(password)
    user.session_version += 1
    now = datetime.now(UTC)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.execute(
        update(UserToken)
        .where(UserToken.user_id == user.id, UserToken.used_at.is_(None))
        .values(used_at=now)
    )
