"""seed roles and permissions

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa

from alembic import op
from app.core.permissions import PERMISSIONS, ROLES

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    roles = sa.table("roles", sa.column("code"), sa.column("name"))
    permissions = sa.table("permissions", sa.column("code"))
    links = sa.table("role_permissions", sa.column("role_code"), sa.column("permission_code"))
    op.bulk_insert(roles, [{"code": c, "name": n} for c, (n, _) in ROLES.items()])
    op.bulk_insert(permissions, [{"code": p} for p in PERMISSIONS])
    op.bulk_insert(
        links,
        [{"role_code": c, "permission_code": p} for c, (_, granted) in ROLES.items() for p in sorted(granted)],
    )


def downgrade() -> None:
    op.execute("DELETE FROM role_permissions")
    op.execute("DELETE FROM permissions")
    op.execute("DELETE FROM roles")
