"""bearer tokens expire

Revision ID: 0003
Revises: 0002

Existing tokens are given seven days from their creation (tokens older than that stop working at once); new tokens get their
expiry from settings (TOKEN_TTL_SECONDS, EVAL_TOKEN_TTL_SECONDS).
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("auth_tokens", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE auth_tokens SET expires_at = created_at + interval '7 days'")
    op.create_index(op.f("ix_auth_tokens_expires_at"), "auth_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_auth_tokens_expires_at"), table_name="auth_tokens")
    op.drop_column("auth_tokens", "expires_at")
