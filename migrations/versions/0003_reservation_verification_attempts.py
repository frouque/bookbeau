"""Limit incorrect reservation verification attempts.

Revision ID: 0003_verify_attempts
Revises: 0002_core_schema
Create Date: 2026-11-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_verify_attempts"
down_revision: Union[str, None] = "0002_core_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "reservations",
        sa.Column("verification_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.alter_column("reservations", "verification_attempts", server_default=None)


def downgrade() -> None:
    op.drop_column("reservations", "verification_attempts")
