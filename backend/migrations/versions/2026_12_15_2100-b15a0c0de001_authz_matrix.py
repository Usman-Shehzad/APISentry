"""authorization matrix: identity roles, endpoint minimum roles, stored results

Revision ID: b15a0c0de001
Revises: b14a0c0de001
Create Date: 2026-12-15 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b15a0c0de001'
down_revision: Union[str, Sequence[str], None] = 'b14a0c0de001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("test_identities", schema=None) as batch_op:
        batch_op.add_column(sa.Column("role", sa.String(length=10), server_default="user", nullable=False))
    with op.batch_alter_table("endpoints", schema=None) as batch_op:
        batch_op.add_column(sa.Column("min_role", sa.String(length=10), nullable=True))
    op.create_table(
        "authz_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("api_id", sa.Integer(), nullable=False),
        sa.Column("ran_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cells", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["api_id"], ["apis.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("api_id"),
    )
    op.create_index(op.f("ix_authz_results_organization_id"), "authz_results", ["organization_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_authz_results_organization_id"), table_name="authz_results")
    op.drop_table("authz_results")
    with op.batch_alter_table("endpoints", schema=None) as batch_op:
        batch_op.drop_column("min_role")
    with op.batch_alter_table("test_identities", schema=None) as batch_op:
        batch_op.drop_column("role")
