import uuid

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Notification


def notify(
    db: Session, org_id: uuid.UUID, user_id: uuid.UUID, kind: str, title: str, link: str, dedupe_key: str
) -> None:
    """Insert once per (user, dedupe_key); repeated job runs are harmless."""
    db.execute(
        insert(Notification)
        .values(
            id=uuid.uuid4(), organization_id=org_id, user_id=user_id, kind=kind, title=title[:200],
            link=link, dedupe_key=dedupe_key,
        )
        .on_conflict_do_nothing(index_elements=["organization_id", "user_id", "dedupe_key"])
    )
