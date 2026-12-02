"""scope apis and findings to organizations

Revision ID: 848809498546
Revises: 6984f952fb32
Create Date: 2026-12-02 14:54:08.856221

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '848809498546'
down_revision: Union[str, Sequence[str], None] = '6984f952fb32'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Scope APIs and findings to organizations, backfilling existing rows."""
    # 1. Add columns as nullable so existing rows are valid during the backfill.
    with op.batch_alter_table("apis", schema=None) as batch_op:
        batch_op.add_column(sa.Column("organization_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("authorized_by_user_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("organization_id", sa.Integer(), nullable=True))

    # 2. Backfill.
    _backfill_organization_ids()

    # 3. Tighten: NOT NULL, foreign keys (named so they can be dropped), indexes, per-org uniqueness.
    with op.batch_alter_table("apis", schema=None) as batch_op:
        batch_op.alter_column("organization_id", existing_type=sa.Integer(), nullable=False)
        batch_op.create_foreign_key(
            "fk_apis_organization_id", "organizations", ["organization_id"], ["id"], ondelete="CASCADE"
        )
        batch_op.create_foreign_key(
            "fk_apis_authorized_by_user_id", "users", ["authorized_by_user_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.drop_index("ix_apis_name")
        batch_op.create_index("ix_apis_name", ["name"], unique=False)
        batch_op.create_index("ix_apis_organization_id", ["organization_id"], unique=False)
        batch_op.create_unique_constraint("uq_api_org_name", ["organization_id", "name"])
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.alter_column("organization_id", existing_type=sa.Integer(), nullable=False)
        batch_op.create_foreign_key(
            "fk_findings_organization_id", "organizations", ["organization_id"], ["id"], ondelete="CASCADE"
        )
        batch_op.create_index("ix_findings_organization_id", ["organization_id"], unique=False)


def _backfill_organization_ids() -> None:
    """Assign pre-existing APIs to the oldest user's workspace; findings follow their API.

    If APIs exist but no user does, they go to a member-less "Legacy data" organization so the
    NOT NULL constraint holds; nobody can see that data until an operator assigns members.
    """
    import re
    import secrets
    from datetime import UTC, datetime

    bind = op.get_bind()
    if not bind.execute(sa.text("SELECT 1 FROM apis LIMIT 1")).first():
        return

    org_id = bind.execute(
        sa.text("SELECT organization_id FROM memberships WHERE role = 'owner' ORDER BY user_id, id LIMIT 1")
    ).scalar()
    if org_id is None:
        slug = re.sub(r"[^a-z0-9]+", "-", "legacy data") + "-" + secrets.token_hex(4)
        bind.execute(
            sa.text("INSERT INTO organizations (name, slug, created_at) VALUES (:n, :s, :t)"),
            {"n": "Legacy data", "s": slug, "t": datetime.now(UTC)},
        )
        org_id = bind.execute(sa.text("SELECT id FROM organizations WHERE slug = :s"), {"s": slug}).scalar()

    bind.execute(sa.text("UPDATE apis SET organization_id = :o WHERE organization_id IS NULL"), {"o": org_id})
    bind.execute(
        sa.text(
            "UPDATE findings SET organization_id = "
            "(SELECT apis.organization_id FROM apis WHERE apis.id = findings.api_id)"
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.drop_index("ix_findings_organization_id")
        batch_op.drop_constraint("fk_findings_organization_id", type_="foreignkey")
        batch_op.drop_column("organization_id")
    with op.batch_alter_table("apis", schema=None) as batch_op:
        batch_op.drop_constraint("uq_api_org_name", type_="unique")
        batch_op.drop_index("ix_apis_organization_id")
        batch_op.drop_index("ix_apis_name")
        batch_op.create_index("ix_apis_name", ["name"], unique=True)
        batch_op.drop_constraint("fk_apis_authorized_by_user_id", type_="foreignkey")
        batch_op.drop_constraint("fk_apis_organization_id", type_="foreignkey")
        batch_op.drop_column("authorized_at")
        batch_op.drop_column("authorized_by_user_id")
        batch_op.drop_column("organization_id")
