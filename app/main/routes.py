from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Blueprint, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from app.auth.models import User
from app.challenges import services as challenge_services
from app.challenges.models import Challenge
from app.extensions import db
from app.main.analytics import build_analytics, parse_range
from app.main.community import ARENA_DISCORD_URL, COLLEGE_INVITE_URL, DISCORD_URL, SOCIALS
from app.main.recon import FLAG_HEADER
from app.permissions import requires_permission
from app.resilience import DATABASE_ERRORS, database_down, mark_database_down
from app.team_profiles.landing import landing_team
from app.forms.models import Form, Submission
from app.forms.public_events import feedback_summary, registration_count

main = Blueprint("main", __name__)


# @main.get("/admin")
# @main.get("/admin/")
# def admin():
#     """Admin entry point: the forms workspace, or the sign-in page first."""
#     if current_user.is_authenticated:
#         return redirect(url_for("main.dashboard"))
#     return redirect(url_for("auth.login", next=url_for("main.dashboard")))


def _load_events():
    """Public events for the landing page: (upcoming, completed-with-feedback)."""
    # Public events = published, top-level (non-feedback) forms. Open ones are
    # upcoming/registerable; closed ones are shown as past events.
    upcoming_events = (
        Form.query.filter(
            Form.is_published.is_(True),
            Form.parent_form_id.is_(None),
            Form.closed_at.is_(None),
        )
        .order_by(
            Form.event_start_at.is_(None),  # dated events first
            Form.event_start_at.asc(),
            Form.created_at.desc(),
        )
        .limit(12)
        .all()
    )
    past_events = (
        Form.query.filter(
            Form.parent_form_id.is_(None),
            Form.closed_at.isnot(None),
        )
        .order_by(Form.closed_at.desc())
        .limit(6)
        .all()
    )
    # Completed events with anonymous rating totals and consented quotes.
    completed = []
    for event in past_events:
        summary = feedback_summary(event, quote_limit=3)
        completed.append(
            {"event": event, "feedback": summary, "registrations": registration_count(event)}
        )
    return upcoming_events, past_events, completed


def _load_challenges():
    """Timed challenges for the Events section: (open/live cards, finished with winners)."""
    # Live first, then by date; finished ones only when their leaderboard is public.
    active_challenges = sorted(
        Challenge.query.filter(Challenge.status.in_(("open", "live"))).all(),
        key=lambda c: (c.status != "live", c.scheduled_at is None, c.scheduled_at or c.created_at),
    )[:6]
    finished_challenges = []
    for challenge in (
        Challenge.query.filter(Challenge.status == "finished", Challenge.leaderboard_public.is_(True))
        .order_by(Challenge.updated_at.desc())
        .limit(4)
        .all()
    ):
        winner = next((p for rank, p in challenge_services.ranked(challenge) if rank == 1), None)
        finished_challenges.append(
            {"challenge": challenge, "winner": winner, "counts": challenge_services.counts(challenge)}
        )
    return active_challenges, finished_challenges


def _arena_data(upcoming_events, active_challenges, team):
    """What the Arena terminal shows about the site: plain JSON, no secrets."""
    def when(moment):
        return f"{moment.strftime('%d %b %Y')} · {moment.strftime('%I:%M %p')}" if moment else ""

    return {
        "events": [
            {
                "title": event.title,
                "when": when(event.event_start_at),
                "venue": event.event_location or "",
                "url": url_for("forms.public_form", public_id=event.public_id),
            }
            for event in upcoming_events
        ],
        "challenges": [
            {
                "title": challenge.title,
                "status": challenge.status,
                "url": url_for("challenges.register", public_id=challenge.public_id),
            }
            for challenge in active_challenges
        ],
        "products": [
            {"slug": "ghostchip", "name": "GhostChip", "url": url_for("main.product_ghostchip")},
            {"slug": "phantom32", "name": "Phantom32", "url": url_for("main.product_phantom32")},
        ],
        "leaders": [{"name": leader["name"], "role": leader["role"]} for leader in team["leaders"]],
        "socials": [{"name": s["name"], "handle": s["handle"], "url": s["url"]} for s in SOCIALS],
        "course": "https://course.gamkers.in/",
        "college": COLLEGE_INVITE_URL,
        "reward": ARENA_DISCORD_URL,
    }


@main.get("/")
def home():
    # The public site is shown to everyone; it must stay up when the database is
    # not: events and testimonials then render empty and the team uses its
    # built-in list, instead of the visitor getting an error.
    upcoming_events, past_events, completed = [], [], []
    active_challenges, finished_challenges = [], []
    if not database_down():
        try:
            upcoming_events, past_events, completed = _load_events()
            active_challenges, finished_challenges = _load_challenges()
        except DATABASE_ERRORS as error:
            mark_database_down(error)
            upcoming_events, past_events, completed = [], [], []
            active_challenges, finished_challenges = [], []
    testimonials = [quote for item in completed for quote in item["feedback"]["quotes"]]
    # "Next event" ticket: the event an admin chose to feature, otherwise the
    # soonest event that has not started yet. Event times are stored naive in
    # the event's own timezone.
    next_event, next_event_iso = None, None
    now_utc = datetime.now(timezone.utc)
    candidates = sorted(upcoming_events, key=lambda event: not event.is_featured)
    for event in candidates:
        if not event.event_start_at:
            continue
        try:
            starts = event.event_start_at.replace(tzinfo=ZoneInfo(event.event_timezone))
        except (ZoneInfoNotFoundError, ValueError):
            continue
        if starts > now_utc:
            next_event, next_event_iso = event, starts.isoformat()
            break
    team = landing_team()
    response = make_response(render_template(
        "landing.html",
        active_challenges=active_challenges,
        finished_challenges=finished_challenges,
        upcoming_events=upcoming_events,
        past_events=past_events,
        completed_events=completed,
        testimonials=testimonials[:6],
        next_event=next_event,
        next_event_iso=next_event_iso,
        team=team,
        arena=_arena_data(upcoming_events, active_challenges, team),
        socials=SOCIALS,
        discord_url=DISCORD_URL,
        college_invite_url=COLLEGE_INVITE_URL,
    ))
    # Recon hunt: a flag in the response headers (curl -I, or the browser's Network tab).
    response.headers["X-Gamkers-Recon"] = FLAG_HEADER
    return response


@main.get("/products/ghostchip")
def product_ghostchip():
    return render_template("community/ghostchip.html")


@main.get("/products/phantom32")
def product_phantom32():
    return render_template("community/phantom32.html")


@main.get("/dashboard")
@login_required
def dashboard():
    forms = (
        Form.query.filter_by(organization_id=current_user.organization_id)
        .order_by(Form.updated_at.desc())
        .all()
    )
    response_counts = {}
    if forms:
        response_counts = dict(
            db.session.query(Submission.form_id, func.count(Submission.id))
            .filter(Submission.form_id.in_([form.id for form in forms]))
            .group_by(Submission.form_id)
            .all()
        )
    total_responses = sum(response_counts.values())
    member_count = User.query.filter_by(organization_id=current_user.organization_id).count()
    return render_template(
        "dashboard.html",
        forms=forms,
        member_count=member_count,
        response_counts=response_counts,
        total_responses=total_responses,
        can_manage_forms=current_user.has_permission("forms.manage"),
        can_view_responses=current_user.has_permission("responses.view"),
        can_export_responses=current_user.has_permission("responses.export"),
    )


@main.get("/analytics")
@login_required
@requires_permission("responses.view")
def analytics():
    days = parse_range(request.args.get("range"))
    return render_template(
        "analytics.html", data=build_analytics(current_user.organization_id, days)
    )
