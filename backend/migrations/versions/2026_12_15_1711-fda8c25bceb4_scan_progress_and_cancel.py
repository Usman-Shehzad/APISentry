"""scan progress and cancel

Revision ID: fda8c25bceb4
Revises: af15c0fad514
Create Date: 2026-12-15 17:11:07.676171

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fda8c25bceb4'
down_revision: Union[str, Sequence[str], None] = 'af15c0fad514'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add scan progress, cancel and heartbeat columns, backfilling existing runs."""
    with op.batch_alter_table("scan_runs", schema=None) as batch_op:
        batch_op.add_column(sa.Column("modules", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("cancel_requested", sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.add_column(sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True))

    # Backfill: a finished run's requested modules are the modules it reported; heartbeat = last activity.
    bind = op.get_bind()
    runs = sa.table("scan_runs", sa.column("id", sa.Integer), sa.column("results", sa.JSON), sa.column("modules", sa.JSON))
    for run_id, results in bind.execute(sa.select(runs.c.id, runs.c.results)).all():
        names = [r.get("module") for r in (results or []) if isinstance(r, dict) and r.get("module")]
        bind.execute(runs.update().where(runs.c.id == run_id).values(modules=names))
    bind.execute(sa.text("UPDATE scan_runs SET heartbeat_at = COALESCE(finished_at, started_at)"))

    with op.batch_alter_table("scan_runs", schema=None) as batch_op:
        batch_op.alter_column("modules", existing_type=sa.JSON(), nullable=False)
        batch_op.alter_column("heartbeat_at", existing_type=sa.DateTime(timezone=True), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("scan_runs", schema=None) as batch_op:
        batch_op.drop_column("heartbeat_at")
        batch_op.drop_column("cancel_requested")
        batch_op.drop_column("modules")
