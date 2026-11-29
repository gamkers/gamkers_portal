"""Per-member permission adjustments on top of their role.

Revision ID: a8d4f1c26e90
Revises: f7a2c8e41d55
"""
from alembic import op
import sqlalchemy as sa


revision = "a8d4f1c26e90"
down_revision = "f7a2c8e41d55"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_permission",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False),
        sa.Column("permission", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("user_id", "permission", name="uq_user_permission"),
    )
    op.create_index("ix_user_permission_user_id", "user_permission", ["user_id"])


def downgrade():
    op.drop_index("ix_user_permission_user_id", table_name="user_permission")
    op.drop_table("user_permission")
