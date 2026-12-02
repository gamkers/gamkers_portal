from app.extensions import db
from app.utils import utcnow


class CtfEvent(db.Model):
    """One anonymous game interaction.

    `visitor` is a random ID the player's browser makes up and keeps; no name,
    email or IP address is stored.
    """

    __tablename__ = "ctf_event"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    visitor = db.Column(db.String(24), nullable=False, index=True)
    kind = db.Column(db.String(16), nullable=False)
    game = db.Column(db.String(12), nullable=False, default="")
    item = db.Column(db.String(16), nullable=False, default="")
