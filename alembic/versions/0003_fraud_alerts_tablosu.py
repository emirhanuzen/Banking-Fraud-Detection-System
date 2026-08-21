"""fraud_alerts tablosu

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "fraud_alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column(
            "alert_type",
            sa.Enum(
                "ANORMAL_TUTAR", "HIZ_ASIMI", "KONUM_UYUSMAZLIGI", name="alert_type_enum"
            ),
            nullable=False,
        ),
        sa.Column(
            "severity",
            sa.Enum("DUSUK", "ORTA", "YUKSEK", "KRITIK", name="alert_severity_enum"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "ACIK", "INCELEMEDE", "KAPATILDI", "YANLIS_ALARM", name="alert_status_enum"
            ),
            nullable=False,
        ),
        sa.Column("description", sa.String(length=400), nullable=False),
        sa.Column("observed_value", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("threshold_value", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fraud_alerts_id"), "fraud_alerts", ["id"], unique=False)
    op.create_index(op.f("ix_fraud_alerts_account_id"), "fraud_alerts", ["account_id"], unique=False)
    op.create_index(
        op.f("ix_fraud_alerts_transaction_id"), "fraud_alerts", ["transaction_id"], unique=False
    )
    op.create_index(op.f("ix_fraud_alerts_created_at"), "fraud_alerts", ["created_at"], unique=False)
    op.create_index(
        "ix_fraud_alerts_account_severity", "fraud_alerts", ["account_id", "severity"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_fraud_alerts_account_severity", table_name="fraud_alerts")
    op.drop_index(op.f("ix_fraud_alerts_created_at"), table_name="fraud_alerts")
    op.drop_index(op.f("ix_fraud_alerts_transaction_id"), table_name="fraud_alerts")
    op.drop_index(op.f("ix_fraud_alerts_account_id"), table_name="fraud_alerts")
    op.drop_index(op.f("ix_fraud_alerts_id"), table_name="fraud_alerts")
    op.drop_table("fraud_alerts")
    sa.Enum(name="alert_status_enum").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="alert_severity_enum").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="alert_type_enum").drop(op.get_bind(), checkfirst=True)
