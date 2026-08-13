"""initial schema — trades, positions, daily_performances, account_snapshots, sent_alerts

Revision ID: 0001
Revises:
Create Date: 2026-06-16 09:00:00

Hand-written initial migration mirroring the SQLAlchemy models in app/models/.
Kept in sync with those models by hand; future schema changes should use
`alembic revision --autogenerate` once a database is available.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── trades ────────────────────────────────────────────────────────────────
    op.create_table(
        "trades",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("side", sa.String(length=4), nullable=False),
        sa.Column("entry_price", sa.Float(), nullable=False),
        sa.Column("exit_price", sa.Float(), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("entry_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exit_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pnl_usdt", sa.Float(), nullable=True),
        sa.Column("pnl_pct", sa.Float(), nullable=True),
        sa.Column("exit_reason", sa.String(length=20), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False, server_default="open"),
        sa.Column("binance_order_id", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trades_symbol", "trades", ["symbol"])
    op.create_index("ix_trades_entry_time", "trades", ["entry_time"])
    op.create_index("ix_trades_status", "trades", ["status"])

    # ── positions ─────────────────────────────────────────────────────────────
    op.create_table(
        "positions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("side", sa.String(length=4), nullable=False),
        sa.Column("entry_price", sa.Float(), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("entry_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("trade_id", sa.Integer(), nullable=True),
        sa.Column("current_price", sa.Float(), nullable=True),
        sa.Column("unrealised_pnl_usdt", sa.Float(), nullable=True),
        sa.Column("unrealised_pnl_pct", sa.Float(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("symbol", name="uq_position_symbol"),
    )

    # ── daily_performances ────────────────────────────────────────────────────
    op.create_table(
        "daily_performances",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("pnl_usdt", sa.Float(), nullable=False, server_default="0"),
        sa.Column("pnl_pct", sa.Float(), nullable=False, server_default="0"),
        sa.Column("trade_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("winning_trades", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("losing_trades", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("starting_balance", sa.Float(), nullable=True),
        sa.Column("ending_balance", sa.Float(), nullable=True),
        sa.Column("sharpe_ratio", sa.Float(), nullable=True),
        sa.Column("max_drawdown_pct", sa.Float(), nullable=True),
        sa.Column("circuit_breaker_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("date", name="uq_daily_performance_date"),
    )
    op.create_index("ix_daily_performances_date", "daily_performances", ["date"])

    # ── account_snapshots ─────────────────────────────────────────────────────
    op.create_table(
        "account_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("total_usdt", sa.Float(), nullable=False),
        sa.Column("free_usdt", sa.Float(), nullable=False),
        sa.Column("locked_usdt", sa.Float(), nullable=False, server_default="0"),
        sa.Column("btc_held", sa.Float(), nullable=False, server_default="0"),
        sa.Column("btc_value_usdt", sa.Float(), nullable=False, server_default="0"),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="scheduler"),
    )
    op.create_index("ix_account_snapshots_timestamp", "account_snapshots", ["timestamp"])

    # ── sent_alerts ───────────────────────────────────────────────────────────
    op.create_table(
        "sent_alerts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("alert_type", sa.String(length=30), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("trade_id", sa.Integer(), nullable=True),
    )
    op.create_index("ix_sent_alerts_alert_type", "sent_alerts", ["alert_type"])
    op.create_index("ix_sent_alerts_sent_at", "sent_alerts", ["sent_at"])


def downgrade() -> None:
    op.drop_table("sent_alerts")
    op.drop_table("account_snapshots")
    op.drop_table("daily_performances")
    op.drop_table("positions")
    op.drop_table("trades")
