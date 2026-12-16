"""memberships stay pending until accepted

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("organization_members", sa.Column("accepted_at", sa.DateTime(timezone=True)))
    # Only people who have set a password had really joined; the rest stay pending.
    op.execute(
        "UPDATE organization_members m SET accepted_at = m.created_at FROM users u "
        "WHERE u.id = m.user_id AND u.password_hash IS NOT NULL"
    )
    op.add_column("user_tokens", sa.Column("membership_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_user_tokens_membership_id", "user_tokens", "organization_members",
        ["membership_id"], ["id"], ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_user_tokens_membership_id", "user_tokens", type_="foreignkey")
    op.drop_column("user_tokens", "membership_id")
    op.drop_column("organization_members", "accepted_at")
