"""Multi-salon: one API instance serves many salons.

Adds the salons table and a salon_id to users, services, feedback, media and
reservations. Rows that already exist are moved into a "Default salon".

Revision ID: 0005_multi_salon
Revises: 0004_completed_status
Create Date: 2026-11-27
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0005_multi_salon'
down_revision: Union[str, None] = '0004_completed_status'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SALON_OWNED_TABLES = ("users", "services", "feedback", "media", "reservations")


def upgrade() -> None:
    op.create_table('salons',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('timezone', sa.String(length=64), nullable=False),
    sa.Column('deposit_percent', sa.SmallInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('deposit_percent BETWEEN 0 AND 100', name='ck_salons_deposit_percent_range'),
    sa.PrimaryKeyConstraint('id')
    )

    for table in SALON_OWNED_TABLES:
        op.add_column(table, sa.Column('salon_id', sa.Integer(), nullable=True))

    # Data created before this migration belonged to the single salon the
    # instance served; keep it by moving it into a default salon.
    has_rows = " OR ".join(f"EXISTS (SELECT 1 FROM {t})" for t in SALON_OWNED_TABLES)
    op.execute(
        "INSERT INTO salons (name, timezone, deposit_percent) "
        f"SELECT 'Default salon', 'America/Toronto', 0 WHERE {has_rows}"
    )
    for table in SALON_OWNED_TABLES:
        op.execute(f"UPDATE {table} SET salon_id = (SELECT min(id) FROM salons)")

    for table in SALON_OWNED_TABLES:
        op.alter_column(table, 'salon_id', nullable=False)
        op.create_foreign_key(
            f'{table}_salon_id_fkey', table, 'salons', ['salon_id'], ['id'], ondelete='CASCADE'
        )
        op.create_index(f'ix_{table}_salon_id', table, ['salon_id'], unique=False)

    # One owner per salon instead of one owner overall.
    op.drop_index('uq_users_single_owner', table_name='users', postgresql_where=sa.text("role = 'owner'"))
    op.create_index('uq_users_one_owner_per_salon', 'users', ['salon_id'], unique=True, postgresql_where=sa.text("role = 'owner'"))

    # Service names are unique within a salon instead of across all salons.
    op.drop_constraint('services_name_key', 'services', type_='unique')
    op.create_unique_constraint('uq_services_salon_id_name', 'services', ['salon_id', 'name'])


def downgrade() -> None:
    op.drop_constraint('uq_services_salon_id_name', 'services', type_='unique')
    op.create_unique_constraint('services_name_key', 'services', ['name'])

    op.drop_index('uq_users_one_owner_per_salon', table_name='users', postgresql_where=sa.text("role = 'owner'"))
    op.create_index('uq_users_single_owner', 'users', ['role'], unique=True, postgresql_where=sa.text("role = 'owner'"))

    for table in SALON_OWNED_TABLES:
        op.drop_index(f'ix_{table}_salon_id', table_name=table)
        op.drop_constraint(f'{table}_salon_id_fkey', table, type_='foreignkey')
        op.drop_column(table, 'salon_id')

    op.drop_table('salons')
