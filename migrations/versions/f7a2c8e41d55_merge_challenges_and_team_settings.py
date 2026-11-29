"""Merge the timed-challenges branch with the team-settings branch.

Both lines of migrations start from b7e3c9a15d42 (team profiles):
- challenges: c4f1a8e2d913 -> d6b3e7f20a14
- team settings (PR #10): d3b9f4a60e17 -> e5c1a7d93b28
They touch different tables, so this merge revision has nothing to change.

Revision ID: f7a2c8e41d55
Revises: d6b3e7f20a14, e5c1a7d93b28
"""


revision = "f7a2c8e41d55"
down_revision = ("d6b3e7f20a14", "e5c1a7d93b28")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
