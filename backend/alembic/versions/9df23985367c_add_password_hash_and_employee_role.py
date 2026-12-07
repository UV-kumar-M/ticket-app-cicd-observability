"""add password hash and employee role

Revision ID: 9df23985367c
Revises: 600de3337c04
Create Date: 2026-12-04 15:44:08.780585

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9df23985367c"
down_revision: str | Sequence[str] | None = "600de3337c04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add password hashes and move existing users to the employee role."""
    op.execute(
        sa.text("UPDATE users SET role = 'employee' WHERE role = 'requester'")
    )
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "password_hash",
                sa.String(length=200),
                nullable=False,
                server_default="!UNSET_RESET_REQUIRED!",
            )
        )
        batch_op.alter_column(
            "role",
            existing_type=sa.String(length=20),
            existing_nullable=False,
            server_default="employee",
        )
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column(
            "password_hash",
            existing_type=sa.String(length=200),
            existing_nullable=False,
            server_default=None,
        )


def downgrade() -> None:
    """Remove password hashes and restore the legacy requester role."""
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column(
            "role",
            existing_type=sa.String(length=20),
            existing_nullable=False,
            server_default=None,
        )
        batch_op.drop_column("password_hash")
    op.execute(
        sa.text("UPDATE users SET role = 'requester' WHERE role = 'employee'")
    )
