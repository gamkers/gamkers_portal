"""Feedback for finished challenges.

When a challenge ends, everyone who took part (Finished or Time up) gets an
email with a personal link. The link carries a random token; only its SHA-256
is stored, it identifies the participant (no name/email to retype) and allows
one response, which they can update. Emails are sent in a background thread so
ending a big challenge stays instant; each send is recorded as sent/failed and
admins can retry failures.
"""

import secrets
import threading

from flask import current_app

from app.challenges.models import RUN_FINISHED, RUN_TIME_UP, ChallengeFeedback, ChallengeParticipant
from app.challenges.services import format_limit, format_ms, ranked
from app.extensions import db
from app.forms.validation import HTML_TAG
from app.mail import send_email
from app.organization.models import Organization
from app.security import hash_token
from app.urls import absolute_app_url
from app.utils import utcnow

ELIGIBLE = (RUN_FINISHED, RUN_TIME_UP)
COMMENT_LIMIT = 1500
RATING_LABELS = {5: "Excellent", 4: "Good", 3: "Okay", 2: "Not great", 1: "Poor"}


def eligible(challenge, pending_only=True):
    people = [p for p in challenge.participants if p.status in ELIGIBLE]
    if pending_only:
        people = [p for p in people if p.feedback_email_status != "sent"]
    return people


def _result_line(challenge, participant, ranks, finishers):
    if participant.status == RUN_FINISHED and participant.id in ranks:
        return (f"You finished in {format_ms(participant.elapsed_ms)} and placed "
                f"#{ranks[participant.id]} of {finishers}.")
    return f"You took on the full {format_limit(challenge.time_limit_seconds)} challenge. Well played."


def request_feedback(challenge):
    """Email a feedback link to everyone eligible who hasn't been sent one.

    Tokens and messages are prepared here (inside the request, where links can
    be built); the sending runs in the background. Returns how many were queued.
    """
    people = eligible(challenge)
    if not people:
        return 0
    ranks = {p.id: rank for rank, p in ranked(challenge) if rank}
    finishers = len(ranks)
    jobs = []
    for participant in people:
        token = secrets.token_urlsafe(32)
        participant.feedback_token_hash = hash_token(token)
        participant.feedback_email_status = "queued"
        link = absolute_app_url("challenges.feedback", public_id=challenge.public_id, token=token)
        body = "\n".join([
            f"Hi {participant.name},",
            "",
            f"Thanks for taking part in {challenge.title}!",
            _result_line(challenge, participant, ranks, finishers),
            "",
            "We'd love to hear how it went. It takes less than a minute:",
            link,
            "",
            "This link is personal to you, so please don't share it.",
            "",
            "Team GAMKERS",
        ])
        jobs.append((participant.id, participant.email, body))
    db.session.commit()
    subject = f"How was {challenge.title}? Share your feedback"
    organization_id = challenge.organization_id
    app = current_app._get_current_object()
    if app.config.get("TESTING") or app.config.get("CHALLENGE_FEEDBACK_INLINE"):
        _send_all(jobs, subject, organization_id)
    else:
        def run():
            with app.app_context():
                _send_all(jobs, subject, organization_id)
                db.session.remove()
        threading.Thread(target=run, name="challenge-feedback-mail", daemon=True).start()
    return len(jobs)


def _send_all(jobs, subject, organization_id):
    organization = db.session.get(Organization, organization_id)
    for participant_id, email, body in jobs:
        try:
            sent = bool(send_email(email, subject, body, organization))
        except Exception:
            current_app.logger.exception("Challenge feedback email failed.")
            sent = False
        participant = db.session.get(ChallengeParticipant, participant_id)
        if participant is None:
            continue
        participant.feedback_email_status = "sent" if sent else "failed"
        participant.feedback_emailed_at = utcnow()
        db.session.commit()


def find_by_token(challenge, token):
    if not token or len(token) > 200:
        return None
    participant = db.session.scalar(
        db.select(ChallengeParticipant).where(ChallengeParticipant.feedback_token_hash == hash_token(token))
    )
    if participant is None or participant.challenge_id != challenge.id:
        return None
    return participant


def validate(form):
    errors = []
    try:
        rating = int(form.get("rating") or 0)
    except ValueError:
        rating = 0
    comment = (form.get("comment") or "").strip().replace("\r\n", "\n")
    if rating not in RATING_LABELS:
        errors.append("Choose a rating from 1 to 5 stars.")
    if len(comment) > COMMENT_LIMIT:
        errors.append(f"Keep your feedback under {COMMENT_LIMIT} characters.")
    if HTML_TAG.search(comment):
        errors.append("Please remove HTML tags from your feedback.")
    return {"rating": rating, "comment": comment, "public_consent": form.get("public_consent") == "yes"}, errors


def save(participant, data):
    feedback = participant.feedback
    if feedback is None:
        feedback = ChallengeFeedback(participant=participant, **data)
        db.session.add(feedback)
    else:
        for key, value in data.items():
            setattr(feedback, key, value)
    db.session.commit()
    return feedback


def summary(challenge):
    responses = [p.feedback for p in challenge.participants if p.feedback is not None]
    responses.sort(key=lambda f: f.created_at, reverse=True)
    count = len(responses)
    distribution = []
    for stars in (5, 4, 3, 2, 1):
        n = sum(1 for f in responses if f.rating == stars)
        distribution.append({"stars": stars, "label": RATING_LABELS[stars], "count": n,
                             "pct": round(100 * n / count) if count else 0})
    people = eligible(challenge, pending_only=False)
    return {
        "count": count,
        "average": round(sum(f.rating for f in responses) / count, 1) if count else None,
        "distribution": distribution,
        "responses": responses,
        "eligible": len(people),
        "sent": sum(1 for p in people if p.feedback_email_status == "sent"),
        "failed": sum(1 for p in people if p.feedback_email_status == "failed"),
        "queued": sum(1 for p in people if p.feedback_email_status == "queued"),
        "not_sent": sum(1 for p in people if p.feedback_email_status is None),
    }
