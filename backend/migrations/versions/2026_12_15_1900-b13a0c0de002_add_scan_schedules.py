"""add scan schedules

Revision ID: b13a0c0de002
Revises: b13a0c0de001
Create Date: 2026-12-15 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b13a0c0de002'
down_revision: Union[str, Sequence[str], None] = 'b13a0c0de001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "scan_schedules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("api_id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("cron", sa.String(length=100), nullable=False),
        sa.Column("modules", sa.JSON(), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_id", sa.Integer(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["api_id"], ["apis.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["last_run_id"], ["scan_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("api_id"),
    )
    op.create_index(op.f("ix_scan_schedules_next_run_at"), "scan_schedules", ["next_run_at"])
    op.create_index(op.f("ix_scan_schedules_organization_id"), "scan_schedules", ["organization_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_scan_schedules_organization_id"), table_name="scan_schedules")
    op.drop_index(op.f("ix_scan_schedules_next_run_at"), table_name="scan_schedules")
    op.drop_table("scan_schedules")
