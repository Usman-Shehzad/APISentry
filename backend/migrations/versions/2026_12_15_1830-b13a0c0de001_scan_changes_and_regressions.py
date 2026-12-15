"""scan changes, trigger and finding regressions

Revision ID: b13a0c0de001
Revises: fda8c25bceb4
Create Date: 2026-12-15 18:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b13a0c0de001'
down_revision: Union[str, Sequence[str], None] = 'fda8c25bceb4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("scan_runs", schema=None) as batch_op:
        batch_op.add_column(sa.Column("changes", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("trigger", sa.String(length=20), server_default="manual", nullable=False))
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("regressed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("regression_count", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.drop_column("regression_count")
        batch_op.drop_column("regressed_at")
    with op.batch_alter_table("scan_runs", schema=None) as batch_op:
        batch_op.drop_column("trigger")
        batch_op.drop_column("changes")
