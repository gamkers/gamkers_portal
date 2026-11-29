"""Challenge timing, registration, ranking and export.

All times are UTC epoch milliseconds taken on the server (``now_ms``), so the
desk device, a page refresh or a second volunteer can never change a result.
There is no background worker: ``sweep_time_up`` marks anyone past the time
limit whenever a desk, details page or leaderboard asks for the state.
"""

import io
import re
import time
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import func

from app.challenges.models import (
    RUN_DISQUALIFIED,
    RUN_FINISHED,
    RUN_REGISTERED,
    RUN_RUNNING,
    RUN_TIME_UP,
    STATUS_FINISHED,
    Challenge,
    ChallengeParticipant,
)
from app.extensions import db
from app.forms.csv_export import iter_csv_rows, sanitize_csv_value
from app.forms.validation import HTML_TAG
from app.security import valid_email

NAME_LIMIT = 120
COLLEGE_LIMIT = 160
TITLE_LIMIT = 160
VENUE_LIMIT = 255
DESCRIPTION_LIMIT = 4000
MIN_LIMIT_SECONDS = 60
MAX_LIMIT_SECONDS = 12 * 3600
PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9 \-]{5,18}$")
STATUS_LABELS = {
    RUN_REGISTERED: "Waiting",
    RUN_RUNNING: "Running",
    RUN_FINISHED: "Finished",
    RUN_TIME_UP: "Time up",
    RUN_DISQUALIFIED: "Disqualified",
}


def now_ms():
    return int(time.time() * 1000)


def format_ms(ms):
    """``754321`` → ``12:34.3``; an hour or more → ``1:02:03.4``."""
    if ms is None:
        return "—"
    ms = max(0, int(ms))
    tenths = (ms // 100) % 10
    seconds = ms // 1000
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}.{tenths}"
    return f"{minutes:02d}:{secs:02d}.{tenths}"


def format_limit(seconds):
    minutes, secs = divmod(int(seconds), 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours} h {minutes:02d} min"
    return f"{minutes} min" + (f" {secs} s" if secs else "")


# ── Validation ──────────────────────────────────────────────────────────

def _clean_line(value, limit):
    value = " ".join((value or "").split())
    return value if len(value) <= limit else None


def validate_participant(form):
    """Return (data, errors) for a registration form (public page or desk walk-in)."""
    errors = []
    name = _clean_line(form.get("name"), NAME_LIMIT)
    email = (form.get("email") or "").strip().lower()
    college = _clean_line(form.get("college"), COLLEGE_LIMIT)
    phone = " ".join((form.get("phone") or "").split())
    if not name:
        errors.append("Enter your full name (up to 120 characters).")
    if not college:
        errors.append("Enter your college or organisation (up to 160 characters).")
    if not valid_email(email):
        errors.append("Enter a valid email address.")
    if phone and not PHONE_PATTERN.match(phone):
        errors.append("Enter a valid phone number, or leave it blank.")
    for label, value in (("name", name), ("college", college)):
        if value and HTML_TAG.search(value):
            errors.append(f"Please remove HTML tags from your {label}.")
    return {"name": name or "", "email": email, "college": college or "", "phone": phone}, errors


def validate_challenge(form):
    """Return (data, errors) for the admin create/edit form."""
    errors = []
    title = _clean_line(form.get("title"), TITLE_LIMIT)
    venue = _clean_line(form.get("venue"), VENUE_LIMIT)
    description = (form.get("description") or "").strip().replace("\r\n", "\n")
    try:
        minutes = int(form.get("limit_minutes") or 0)
        seconds = int(form.get("limit_seconds") or 0)
    except ValueError:
        minutes, seconds = -1, 0
    limit = minutes * 60 + seconds
    scheduled_at = None
    raw_when = (form.get("scheduled_at") or "").strip()
    if raw_when:
        try:
            scheduled_at = datetime.strptime(raw_when, "%Y-%m-%dT%H:%M")
        except ValueError:
            errors.append("Enter a valid date and time.")
    if not title:
        errors.append("Enter a title (up to 160 characters).")
    if venue is None:
        errors.append("Keep the venue under 255 characters.")
    if len(description) > DESCRIPTION_LIMIT:
        errors.append("Keep the description under 4,000 characters.")
    if minutes < 0 or not 0 <= seconds < 60 or not MIN_LIMIT_SECONDS <= limit <= MAX_LIMIT_SECONDS:
        errors.append("Set a time limit between 1 minute and 12 hours.")
    return {
        "title": title or "",
        "venue": venue or "",
        "description": description,
        "time_limit_seconds": limit,
        "scheduled_at": scheduled_at,
    }, errors


# ── Registration ────────────────────────────────────────────────────────

def register_participant(challenge_id, data, source="online"):
    """Add a participant with the next number, one per email.

    Locks the challenge row so two simultaneous sign-ups can't take the same
    number or both pass the duplicate-email check. Returns (participant, error).
    """
    challenge = db.session.scalar(
        db.select(Challenge).where(Challenge.id == challenge_id).with_for_update()
    )
    if challenge is None:
        return None, "This challenge no longer exists."
    existing = db.session.scalar(
        db.select(ChallengeParticipant).where(
            ChallengeParticipant.challenge_id == challenge.id,
            func.lower(ChallengeParticipant.email) == data["email"],
        )
    )
    if existing is not None:
        db.session.rollback()
        return existing, "duplicate"
    number = (
        db.session.scalar(
            db.select(func.max(ChallengeParticipant.number)).where(
                ChallengeParticipant.challenge_id == challenge.id
            )
        )
        or 0
    ) + 1
    participant = ChallengeParticipant(challenge_id=challenge.id, number=number, source=source, **data)
    db.session.add(participant)
    db.session.commit()
    return participant, None


# ── Timing ──────────────────────────────────────────────────────────────

def sweep_time_up(challenge, at_ms=None):
    """Mark every running participant past the time limit as Time up."""
    at_ms = at_ms if at_ms is not None else now_ms()
    changed = False
    for participant in challenge.participants:
        if participant.status == RUN_RUNNING and at_ms - participant.started_ms >= challenge.time_limit_ms:
            participant.status = RUN_TIME_UP
            participant.finished_ms = participant.started_ms + challenge.time_limit_ms
            participant.elapsed_ms = challenge.time_limit_ms
            changed = True
    if changed:
        db.session.commit()
    return changed


def start_run(participant, user_id):
    if participant.status != RUN_REGISTERED:
        return "Only waiting participants can be started."
    participant.status = RUN_RUNNING
    participant.started_ms = now_ms()
    participant.finished_ms = participant.elapsed_ms = None
    participant.started_by_id = user_id
    db.session.commit()
    return None


def stop_run(participant, user_id):
    if participant.status != RUN_RUNNING:
        return "Only running participants can be stopped."
    stopped = now_ms()
    limit = participant.challenge.time_limit_ms
    elapsed = stopped - participant.started_ms
    if elapsed >= limit:
        participant.status = RUN_TIME_UP
        participant.finished_ms = participant.started_ms + limit
        participant.elapsed_ms = limit
    else:
        participant.status = RUN_FINISHED
        participant.finished_ms = stopped
        participant.elapsed_ms = elapsed
    participant.stopped_by_id = user_id
    db.session.commit()
    return None


def reset_run(participant):
    participant.status = RUN_REGISTERED
    participant.started_ms = participant.finished_ms = participant.elapsed_ms = None
    participant.started_by_id = participant.stopped_by_id = None
    db.session.commit()


def disqualify(participant):
    if participant.status == RUN_RUNNING:
        participant.finished_ms = now_ms()
        participant.elapsed_ms = participant.finished_ms - participant.started_ms
    participant.status = RUN_DISQUALIFIED
    db.session.commit()


def finish_challenge(challenge):
    """Close the challenge: anyone still running is stopped as Time up."""
    at = now_ms()
    for participant in challenge.participants:
        if participant.status == RUN_RUNNING:
            participant.status = RUN_TIME_UP
            participant.finished_ms = at
            participant.elapsed_ms = min(at - participant.started_ms, challenge.time_limit_ms)
    challenge.status = STATUS_FINISHED
    challenge.registration_open = False
    db.session.commit()


# ── Ranking ─────────────────────────────────────────────────────────────

def ranked(challenge):
    """Participants in leaderboard order, each with a ``rank`` (finishers only).

    Finished: fastest first, ties go to whoever finished first. Then running
    (longest running first), Time up, Disqualified, and finally waiting.
    """
    groups = {key: [] for key in (RUN_FINISHED, RUN_RUNNING, RUN_TIME_UP, RUN_DISQUALIFIED, RUN_REGISTERED)}
    for participant in challenge.participants:
        groups.setdefault(participant.status, []).append(participant)
    groups[RUN_FINISHED].sort(key=lambda p: (p.elapsed_ms, p.finished_ms, p.number))
    groups[RUN_RUNNING].sort(key=lambda p: (p.started_ms, p.number))
    groups[RUN_TIME_UP].sort(key=lambda p: (p.started_ms or 0, p.number))
    groups[RUN_DISQUALIFIED].sort(key=lambda p: p.number)
    groups[RUN_REGISTERED].sort(key=lambda p: p.number)
    rows = []
    for index, participant in enumerate(groups[RUN_FINISHED], start=1):
        rows.append((index, participant))
    for key in (RUN_RUNNING, RUN_TIME_UP, RUN_DISQUALIFIED, RUN_REGISTERED):
        rows.extend((None, participant) for participant in groups[key])
    return rows


def counts(challenge):
    tally = {key: 0 for key in STATUS_LABELS}
    for participant in challenge.participants:
        tally[participant.status] = tally.get(participant.status, 0) + 1
    tally["total"] = len(challenge.participants)
    return tally


def participant_state(participant, rank=None, public=False):
    state = {
        "id": participant.id,
        "number": participant.number,
        "name": participant.name,
        "college": participant.college,
        "status": participant.status,
        "status_label": STATUS_LABELS.get(participant.status, participant.status),
        "rank": rank,
        "started_ms": participant.started_ms,
        "elapsed_ms": participant.elapsed_ms,
        "time": format_ms(participant.elapsed_ms) if participant.elapsed_ms is not None else None,
    }
    if not public:
        state["email"] = participant.email
    return state


def challenge_state(challenge, public=False):
    rows = ranked(challenge)
    if public:  # the public board shows people who have started
        rows = [row for row in rows if row[1].status != RUN_REGISTERED]
    return {
        "server_now_ms": now_ms(),
        "time_limit_ms": challenge.time_limit_ms,
        "status": challenge.status,
        "counts": counts(challenge),
        "participants": [participant_state(p, rank, public) for rank, p in rows],
    }


# ── Export ──────────────────────────────────────────────────────────────

EXPORT_HEADERS = ["Rank", "Number", "Name", "Email", "College", "Phone", "Status",
                  "Time taken", "Time taken (ms)", "Started (UTC)", "Finished (UTC)", "Registered via",
                  "Feedback email", "Rating (1-5)", "Feedback", "OK to feature"]


def _utc(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if ms else ""


def export_rows(challenge):
    for rank, p in ranked(challenge):
        yield [
            rank or "",
            p.number,
            p.name,
            p.email,
            p.college,
            p.phone,
            STATUS_LABELS.get(p.status, p.status),
            format_ms(p.elapsed_ms) if p.elapsed_ms is not None else "",
            p.elapsed_ms if p.elapsed_ms is not None else "",
            _utc(p.started_ms),
            _utc(p.finished_ms),
            "Desk" if p.source == "desk" else "Online",
            p.feedback_email_status or "",
            p.feedback.rating if p.feedback else "",
            p.feedback.comment if p.feedback else "",
            ("Yes" if p.feedback.public_consent else "No") if p.feedback else "",
        ]


def export_csv(challenge):
    return iter_csv_rows([EXPORT_HEADERS, *export_rows(challenge)])


def export_xlsx(challenge):
    # Neutralise formula injection in text; keep numbers numeric so Excel can sort and sum them.
    rows = [[sanitize_csv_value(cell) if isinstance(cell, str) else cell for cell in row]
            for row in export_rows(challenge)]
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(rows, columns=EXPORT_HEADERS).to_excel(writer, index=False, sheet_name="Results")
    buffer.seek(0)
    return buffer
