"""add ai triage fields to tickets

Revision ID: d5b2c3e4f6a7
Revises: c4a1f0b7e2d9
Create Date: 2026-12-08 00:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d5b2c3e4f6a7"
down_revision: str | Sequence[str] | None = "c4a1f0b7e2d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add ticket category and AI triage audit columns."""
    with op.batch_alter_table("tickets", schema=None) as batch_op:
        batch_op.add_column(sa.Column("category", sa.String(length=20), nullable=True))
        batch_op.add_column(
            sa.Column("suggested_reply", sa.String(length=2000), nullable=True)
        )
        batch_op.add_column(sa.Column("ai_category", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("ai_priority", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("final_category", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("final_priority", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("overridden", sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column("triage_source", sa.String(length=30), nullable=True))

    tickets = sa.table("tickets", sa.column("category", sa.String(length=20)))
    op.execute(tickets.update().where(tickets.c.category.is_(None)).values(category="general"))

    with op.batch_alter_table("tickets", schema=None) as batch_op:
        batch_op.alter_column(
            "category",
            existing_type=sa.String(length=20),
            existing_nullable=True,
            nullable=False,
            server_default="general",
        )
        batch_op.create_index(batch_op.f("ix_tickets_category"), ["category"], unique=False)


def downgrade() -> None:
    """Remove ticket category and AI triage audit columns."""
    with op.batch_alter_table("tickets", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_tickets_category"))
        batch_op.drop_column("triage_source")
        batch_op.drop_column("overridden")
        batch_op.drop_column("final_priority")
        batch_op.drop_column("final_category")
        batch_op.drop_column("ai_priority")
        batch_op.drop_column("ai_category")
        batch_op.drop_column("suggested_reply")
        batch_op.drop_column("category")
