"""initial
Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(100)),
        sa.Column("full_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("first_registered_at", sa.DateTime(timezone=True)),
        sa.Column("is_blocked", sa.Boolean(), server_default="false"))
    op.create_index("ix_users_telegram_id", "users", ["telegram_id"], unique=True)
    op.create_table("settings", sa.Column("key", sa.String(100), primary_key=True), sa.Column("value", sa.Text(), server_default=""))
    op.create_table("payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transaction_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("receipt_file_id", sa.Text()),
        sa.Column("receipt_unique_id", sa.String(200)),
        sa.Column("status", sa.String(30), server_default="pending"),
        sa.Column("admin_comment", sa.Text()),
        sa.Column("reviewed_by", sa.BigInteger()),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("applied", sa.Boolean(), server_default="false"))
    op.create_index("ix_payments_transaction_id", "payments", ["transaction_id"], unique=True)
    op.create_table("subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", sa.Integer(), sa.ForeignKey("payments.id"), unique=True),
        sa.Column("status", sa.String(30), server_default="pending"),
        sa.Column("amount", sa.Float(), server_default="0"),
        sa.Column("starts_at", sa.DateTime(timezone=True)),
        sa.Column("ends_at", sa.DateTime(timezone=True)),
        sa.Column("is_in_channel", sa.Boolean(), server_default="false"),
        sa.Column("joined_at", sa.DateTime(timezone=True)),
        sa.Column("warned_3d", sa.Boolean(), server_default="false"),
        sa.Column("warned_1d", sa.Boolean(), server_default="false"),
        sa.Column("expired_notified", sa.Boolean(), server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)))
    op.create_table("invite_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("subscriptions.id")),
        sa.Column("link", sa.Text(), nullable=False),
        sa.Column("expire_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used", sa.Boolean(), server_default="false"),
        sa.Column("revoked", sa.Boolean(), server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True)))
    op.create_table("notification_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("subscriptions.id")),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("success", sa.Boolean(), server_default="true"),
        sa.Column("error", sa.Text()),
        sa.UniqueConstraint("subscription_id", "kind", name="uq_notif_sub_kind"))
    op.create_table("admin_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("admin_id", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("target_user_id", sa.BigInteger()),
        sa.Column("details", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True)))

def downgrade():
    op.drop_table("admin_logs"); op.drop_table("notification_logs"); op.drop_table("invite_links")
    op.drop_table("subscriptions"); op.drop_table("payments"); op.drop_table("settings"); op.drop_table("users")
