"""Anonymous play events for the landing-page games (Arena, Lab, recon, Join gate).

Revision ID: b9e2c4d71f30
Revises: a8d4f1c26e90
"""
from alembic import op
import sqlalchemy as sa


revision = "b9e2c4d71f30"
down_revision = "a8d4f1c26e90"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ctf_event",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("visitor", sa.String(length=24), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("game", sa.String(length=12), nullable=False, server_default=""),
        sa.Column("item", sa.String(length=16), nullable=False, server_default=""),
    )
    op.create_index("ix_ctf_event_created_at", "ctf_event", ["created_at"])
    op.create_index("ix_ctf_event_visitor", "ctf_event", ["visitor"])


def downgrade():
    op.drop_index("ix_ctf_event_visitor", table_name="ctf_event")
    op.drop_index("ix_ctf_event_created_at", table_name="ctf_event")
    op.drop_table("ctf_event")
