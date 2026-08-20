"""accounts tablosu

Revision ID: 0001
Revises:
Create Date: 2026-08-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_number", sa.String(length=32), nullable=False),
        sa.Column("owner_name", sa.String(length=120), nullable=False),
        sa.Column("balance", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column(
            "risk_level",
            sa.Enum("DUSUK", "ORTA", "YUKSEK", name="risk_level_enum"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("AKTIF", "DONDURULDU", name="account_status_enum"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_accounts_id"), "accounts", ["id"], unique=False)
    op.create_index(op.f("ix_accounts_account_number"), "accounts", ["account_number"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_accounts_account_number"), table_name="accounts")
    op.drop_index(op.f("ix_accounts_id"), table_name="accounts")
    op.drop_table("accounts")
    sa.Enum(name="account_status_enum").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="risk_level_enum").drop(op.get_bind(), checkfirst=True)
