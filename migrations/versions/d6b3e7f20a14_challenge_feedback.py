"""Feedback requests and responses for finished challenges.

Revision ID: d6b3e7f20a14
Revises: c4f1a8e2d913
"""
from alembic import op
import sqlalchemy as sa


revision = "d6b3e7f20a14"
down_revision = "c4f1a8e2d913"
branch_labels = None
depends_on = None


def upgrade():
    # Batch mode: plain ALTERs on MariaDB, a table rebuild on SQLite (which can't add constraints).
    with op.batch_alter_table("challenge_participant") as batch:
        batch.add_column(sa.Column("feedback_token_hash", sa.String(length=64)))
        batch.add_column(sa.Column("feedback_email_status", sa.String(length=12)))
        batch.add_column(sa.Column("feedback_emailed_at", sa.DateTime()))
        batch.create_unique_constraint("uq_challenge_participant_feedback_token", ["feedback_token_hash"])
    op.create_table(
        "challenge_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "participant_id",
            sa.Integer(),
            sa.ForeignKey("challenge_participant.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("public_consent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table("challenge_feedback")
    with op.batch_alter_table("challenge_participant") as batch:
        batch.drop_constraint("uq_challenge_participant_feedback_token", type_="unique")
        batch.drop_column("feedback_emailed_at")
        batch.drop_column("feedback_email_status")
        batch.drop_column("feedback_token_hash")
