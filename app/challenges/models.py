from app.extensions import db
from app.utils import utcnow

STATUS_DRAFT = "draft"
STATUS_OPEN = "open"
STATUS_LIVE = "live"
STATUS_FINISHED = "finished"
CHALLENGE_STATUSES = (STATUS_DRAFT, STATUS_OPEN, STATUS_LIVE, STATUS_FINISHED)

RUN_REGISTERED = "registered"
RUN_RUNNING = "running"
RUN_FINISHED = "finished"
RUN_TIME_UP = "time_up"
RUN_DISQUALIFIED = "disqualified"


class Challenge(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(
        db.Integer, db.ForeignKey("organization.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"))
    public_id = db.Column(db.String(32), nullable=False, unique=True, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    venue = db.Column(db.String(255), nullable=False, default="")
    scheduled_at = db.Column(db.DateTime)  # local time at the venue
    time_limit_seconds = db.Column(db.Integer, nullable=False, default=1800)
    status = db.Column(db.String(16), nullable=False, default=STATUS_DRAFT)
    registration_open = db.Column(db.Boolean, nullable=False, default=True)
    leaderboard_public = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    participants = db.relationship(
        "ChallengeParticipant", back_populates="challenge", cascade="all, delete-orphan"
    )

    @property
    def time_limit_ms(self):
        return self.time_limit_seconds * 1000

    @property
    def accepts_registrations(self):
        return self.registration_open and self.status in (STATUS_OPEN, STATUS_LIVE)


class ChallengeParticipant(db.Model):
    """One student's registration and run. Times are UTC epoch milliseconds,
    recorded on the server so no device or refresh can change them."""

    id = db.Column(db.Integer, primary_key=True)
    challenge_id = db.Column(
        db.Integer, db.ForeignKey("challenge.id", ondelete="CASCADE"), nullable=False, index=True
    )
    number = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    college = db.Column(db.String(160), nullable=False, default="")
    phone = db.Column(db.String(24), nullable=False, default="")
    source = db.Column(db.String(12), nullable=False, default="online")  # online | desk
    status = db.Column(db.String(16), nullable=False, default=RUN_REGISTERED)
    started_ms = db.Column(db.BigInteger)
    finished_ms = db.Column(db.BigInteger)
    elapsed_ms = db.Column(db.BigInteger)
    started_by_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"))
    stopped_by_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"))
    # Feedback request: only the SHA-256 of the emailed link token is stored.
    feedback_token_hash = db.Column(db.String(64), unique=True)
    feedback_email_status = db.Column(db.String(12))  # None | sent | failed
    feedback_emailed_at = db.Column(db.DateTime)
    registered_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    challenge = db.relationship("Challenge", back_populates="participants")
    feedback = db.relationship(
        "ChallengeFeedback", back_populates="participant", uselist=False, cascade="all, delete-orphan"
    )
    __table_args__ = (
        db.UniqueConstraint("challenge_id", "email", name="uq_challenge_participant_email"),
        db.UniqueConstraint("challenge_id", "number", name="uq_challenge_participant_number"),
    )


class ChallengeFeedback(db.Model):
    """One feedback response per participant, submitted from their emailed link."""

    id = db.Column(db.Integer, primary_key=True)
    participant_id = db.Column(
        db.Integer, db.ForeignKey("challenge_participant.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    rating = db.Column(db.Integer, nullable=False)  # 1–5
    comment = db.Column(db.Text, nullable=False, default="")
    public_consent = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    participant = db.relationship("ChallengeParticipant", back_populates="feedback")
