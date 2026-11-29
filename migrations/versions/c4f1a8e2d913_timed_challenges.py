"""Timed offline challenges with self-registration and a leaderboard.

Revision ID: c4f1a8e2d913
Revises: b7e3c9a15d42
"""
from alembic import op
import sqlalchemy as sa


revision = "c4f1a8e2d913"
down_revision = "b7e3c9a15d42"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "challenge",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organization.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL")),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("venue", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("scheduled_at", sa.DateTime()),
        sa.Column("time_limit_seconds", sa.Integer(), nullable=False, server_default="1800"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
        sa.Column("registration_open", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("leaderboard_public", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_challenge_organization_id", "challenge", ["organization_id"])
    op.create_index("ix_challenge_public_id", "challenge", ["public_id"], unique=True)
    op.create_table(
        "challenge_participant",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("challenge_id", sa.Integer(), sa.ForeignKey("challenge.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("college", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("phone", sa.String(length=24), nullable=False, server_default=""),
        sa.Column("source", sa.String(length=12), nullable=False, server_default="online"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="registered"),
        sa.Column("started_ms", sa.BigInteger()),
        sa.Column("finished_ms", sa.BigInteger()),
        sa.Column("elapsed_ms", sa.BigInteger()),
        sa.Column("started_by_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL")),
        sa.Column("stopped_by_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL")),
        sa.Column("registered_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("challenge_id", "email", name="uq_challenge_participant_email"),
        sa.UniqueConstraint("challenge_id", "number", name="uq_challenge_participant_number"),
    )
    op.create_index("ix_challenge_participant_challenge_id", "challenge_participant", ["challenge_id"])


def downgrade():
    op.drop_index("ix_challenge_participant_challenge_id", table_name="challenge_participant")
    op.drop_table("challenge_participant")
    op.drop_index("ix_challenge_public_id", table_name="challenge")
    op.drop_index("ix_challenge_organization_id", table_name="challenge")
    op.drop_table("challenge")
