"""Timed challenges.

Admin (needs the "challenges.manage" permission):
  /challenges                    list + create
  /challenges/<id>               settings, participants, exports
  /challenges/<id>/desk          control desk: start/stop each student
Public:
  /c/<public_id>                 self-registration
  /c/<public_id>/leaderboard     live leaderboard (projector friendly)
"""

import uuid

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from app.challenges import feedback as challenge_feedback
from app.challenges import services
from app.challenges.models import (
    CHALLENGE_STATUSES,
    STATUS_DRAFT,
    STATUS_FINISHED,
    STATUS_LIVE,
    Challenge,
    ChallengeParticipant,
)
from app.extensions import db, limiter
from app.mail import send_email
from app.organization.models import Organization
from app.permissions import requires_any_permission, requires_permission
from app.urls import absolute_app_url

challenges = Blueprint("challenges", __name__)
HONEYPOT_FIELD = "hp_website"


@challenges.app_template_filter("race_time")
def race_time_filter(ms):
    return services.format_ms(ms)


@challenges.app_template_filter("limit_label")
def limit_label_filter(seconds):
    return services.format_limit(seconds)


def _wants_json():
    return request.headers.get("X-Requested-With") == "fetch"


def _safe_next(default):
    """Only follow ``next`` back to a path on this site (no open redirects)."""
    target = request.form.get("next") or ""
    if target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return default


def _own_challenge(challenge_id):
    challenge = db.session.get(Challenge, challenge_id)
    if challenge is None or challenge.organization_id != current_user.organization_id:
        abort(404)
    return challenge


def _can_manage():
    return current_user.is_authenticated and current_user.has_permission("challenges.manage")


def _public_url(endpoint, challenge):
    try:
        return absolute_app_url(endpoint, public_id=challenge.public_id)
    except RuntimeError:
        return url_for(endpoint, public_id=challenge.public_id, _external=True)


# ── Admin: list, create, settings ───────────────────────────────────────

@challenges.get("/challenges")
@login_required
@requires_any_permission("challenges.manage", "challenges.desk")
def admin_list():
    items = db.session.scalars(
        db.select(Challenge)
        .where(Challenge.organization_id == current_user.organization_id)
        .order_by(Challenge.created_at.desc())
    ).all()
    can_manage = current_user.has_permission("challenges.manage")
    if not can_manage:  # volunteers only see challenges they can run
        items = [item for item in items if item.status in ("open", "live")]
    return render_template(
        "challenges/admin_list.html",
        challenges=items,
        counts={item.id: services.counts(item) for item in items},
        values={"limit_minutes": 30, "limit_seconds": 0},
        can_manage=can_manage,
    )


@challenges.post("/challenges")
@login_required
@requires_permission("challenges.manage")
def admin_create():
    data, errors = services.validate_challenge(request.form)
    if errors:
        for message in errors:
            flash(message, "error")
        items = db.session.scalars(
            db.select(Challenge).where(Challenge.organization_id == current_user.organization_id)
        ).all()
        return render_template(
            "challenges/admin_list.html",
            challenges=items,
            counts={item.id: services.counts(item) for item in items},
            values=request.form,
            can_manage=True,
        ), 400
    challenge = Challenge(
        organization_id=current_user.organization_id,
        created_by_id=current_user.id,
        public_id=uuid.uuid4().hex[:12],
        **data,
    )
    db.session.add(challenge)
    db.session.commit()
    flash("Challenge created. Open registration when you're ready for students to sign up.", "success")
    return redirect(url_for("challenges.admin_detail", challenge_id=challenge.id))


@challenges.get("/challenges/<int:challenge_id>")
@login_required
@requires_permission("challenges.manage")
def admin_detail(challenge_id):
    challenge = _own_challenge(challenge_id)
    services.sweep_time_up(challenge)
    return render_template(
        "challenges/admin_detail.html",
        challenge=challenge,
        rows=services.ranked(challenge),
        tally=services.counts(challenge),
        labels=services.STATUS_LABELS,
        register_url=_public_url("challenges.register", challenge),
        board_url=_public_url("challenges.leaderboard", challenge),
        fb=challenge_feedback.summary(challenge),
    )


@challenges.post("/challenges/<int:challenge_id>/edit")
@login_required
@requires_permission("challenges.manage")
def admin_edit(challenge_id):
    challenge = _own_challenge(challenge_id)
    data, errors = services.validate_challenge(request.form)
    if errors:
        for message in errors:
            flash(message, "error")
    else:
        for key, value in data.items():
            setattr(challenge, key, value)
        db.session.commit()
        services.sweep_time_up(challenge)
        flash("Challenge settings saved.", "success")
    return redirect(url_for("challenges.admin_detail", challenge_id=challenge.id))


@challenges.post("/challenges/<int:challenge_id>/status")
@login_required
@requires_permission("challenges.manage")
def admin_status(challenge_id):
    challenge = _own_challenge(challenge_id)
    status = request.form.get("status")
    if status not in CHALLENGE_STATUSES:
        abort(400)
    if status == STATUS_FINISHED:
        services.finish_challenge(challenge)
        queued = _queue_feedback(challenge)
        message = "Challenge finished. Anyone still running was stopped as Time up."
        if queued:
            message += f" Feedback emails are on their way to {queued} participant{'s' if queued != 1 else ''}."
        flash(message, "success")
    else:
        challenge.status = status
        db.session.commit()
        flash(f"Challenge is now {status}.", "success")
    return redirect(_safe_next(url_for("challenges.admin_detail", challenge_id=challenge.id)))


def _queue_feedback(challenge):
    try:
        return challenge_feedback.request_feedback(challenge)
    except RuntimeError:
        current_app.logger.exception("Could not build feedback links (check APPLICATION_BASE_URL).")
        db.session.rollback()
        flash("Feedback emails couldn't be prepared. Set APPLICATION_BASE_URL, then use Send feedback emails.", "error")
        return 0


@challenges.post("/challenges/<int:challenge_id>/feedback/send")
@login_required
@requires_permission("challenges.manage")
def admin_send_feedback(challenge_id):
    challenge = _own_challenge(challenge_id)
    if challenge.status != STATUS_FINISHED:
        flash("End the challenge before asking for feedback.", "error")
    else:
        queued = _queue_feedback(challenge)
        if queued:
            flash(f"Sending feedback emails to {queued} participant{'s' if queued != 1 else ''}.", "success")
        elif not challenge_feedback.eligible(challenge, pending_only=False):
            flash("Nobody finished or reached Time up, so there's no one to ask for feedback.", "error")
        else:
            flash("Everyone who took part has already been sent a feedback email.", "success")
    return redirect(url_for("challenges.admin_detail", challenge_id=challenge.id) + "#feedback")


@challenges.post("/challenges/<int:challenge_id>/toggle")
@login_required
@requires_permission("challenges.manage")
def admin_toggle(challenge_id):
    challenge = _own_challenge(challenge_id)
    field = request.form.get("field")
    if field == "registration":
        challenge.registration_open = not challenge.registration_open
        flash("Registration " + ("opened." if challenge.registration_open else "closed."), "success")
    elif field == "leaderboard":
        challenge.leaderboard_public = not challenge.leaderboard_public
        flash("Leaderboard " + ("is public." if challenge.leaderboard_public else "is hidden."), "success")
    else:
        abort(400)
    db.session.commit()
    return redirect(url_for("challenges.admin_detail", challenge_id=challenge.id))


@challenges.post("/challenges/<int:challenge_id>/delete")
@login_required
@requires_permission("challenges.manage")
def admin_delete(challenge_id):
    challenge = _own_challenge(challenge_id)
    title = challenge.title
    db.session.delete(challenge)
    db.session.commit()
    flash(f"“{title}” and its results were deleted.", "success")
    return redirect(url_for("challenges.admin_list"))


@challenges.get("/challenges/<int:challenge_id>/export.<fmt>")
@login_required
@requires_permission("challenges.manage")
def admin_export(challenge_id, fmt):
    challenge = _own_challenge(challenge_id)
    services.sweep_time_up(challenge)
    name = secure_filename(challenge.title) or "challenge"
    if fmt == "csv":
        response = current_app.response_class(services.export_csv(challenge), content_type="text/csv; charset=utf-8")
        response.headers["Content-Disposition"] = f'attachment; filename="{name}_results.csv"'
        response.headers["Cache-Control"] = "no-store"
        return response
    if fmt == "xlsx":
        return send_file(
            services.export_xlsx(challenge),
            as_attachment=True,
            download_name=f"{name}_results.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            max_age=0,
        )
    abort(404)


# ── Control desk ────────────────────────────────────────────────────────

@challenges.get("/challenges/<int:challenge_id>/desk")
@login_required
@requires_any_permission("challenges.manage", "challenges.desk")
def desk(challenge_id):
    challenge = _own_challenge(challenge_id)
    services.sweep_time_up(challenge)
    return render_template(
        "challenges/desk.html",
        challenge=challenge,
        rows=services.ranked(challenge),
        tally=services.counts(challenge),
        labels=services.STATUS_LABELS,
        now_ms=services.now_ms(),
        can_manage=current_user.has_permission("challenges.manage"),
    )


@challenges.get("/challenges/<int:challenge_id>/state.json")
@login_required
@requires_any_permission("challenges.manage", "challenges.desk")
def desk_state(challenge_id):
    challenge = _own_challenge(challenge_id)
    services.sweep_time_up(challenge)
    response = jsonify(services.challenge_state(challenge))
    response.headers["Cache-Control"] = "no-store"
    return response


@challenges.post("/challenges/<int:challenge_id>/participants")
@login_required
@requires_any_permission("challenges.manage", "challenges.desk")
def desk_add(challenge_id):
    challenge = _own_challenge(challenge_id)
    data, errors = services.validate_participant(request.form)
    participant = None
    if not errors:
        participant, error = services.register_participant(challenge.id, data, source="desk")
        if error == "duplicate":
            errors = [f"{data['email']} is already registered as #{participant.number}."]
        elif error:
            errors = [error]
    back = _safe_next(url_for("challenges.desk", challenge_id=challenge.id))
    if _wants_json():
        if errors:
            return jsonify({"ok": False, "error": " ".join(errors)}), 400
        return jsonify({"ok": True, "number": participant.number, "name": participant.name})
    for message in errors:
        flash(message, "error")
    if not errors:
        flash(f"Added {participant.name} as #{participant.number}.", "success")
    return redirect(back)


@challenges.post("/challenges/<int:challenge_id>/participants/<int:participant_id>/<action>")
@login_required
@requires_any_permission("challenges.manage", "challenges.desk")
def desk_action(challenge_id, participant_id, action):
    challenge = _own_challenge(challenge_id)
    participant = db.session.get(ChallengeParticipant, participant_id)
    if participant is None or participant.challenge_id != challenge.id:
        abort(404)
    services.sweep_time_up(challenge)
    if action in ("disqualify", "delete") and not current_user.has_permission("challenges.manage"):
        abort(403)
    error = None
    if action == "start":
        if challenge.status != STATUS_LIVE:
            error = "Set the challenge to Live before starting timers."
        else:
            error = services.start_run(participant, current_user.id)
    elif action == "stop":
        error = services.stop_run(participant, current_user.id)
    elif action == "reset":
        services.reset_run(participant)
    elif action == "disqualify":
        services.disqualify(participant)
    elif action == "delete":
        db.session.delete(participant)
        db.session.commit()
    else:
        abort(404)
    if _wants_json():
        if error:
            return jsonify({"ok": False, "error": error}), 409
        return jsonify({"ok": True, "state": services.challenge_state(challenge)})
    if error:
        flash(error, "error")
    return redirect(_safe_next(url_for("challenges.desk", challenge_id=challenge.id)))


# ── Public: registration and leaderboard ────────────────────────────────

def _public_challenge(public_id):
    challenge = db.session.scalar(db.select(Challenge).where(Challenge.public_id == public_id))
    if challenge is None or (challenge.status == STATUS_DRAFT and not _can_manage()):
        abort(404)
    return challenge


def _send_confirmation(challenge, participant):
    lines = [
        f"Hi {participant.name},",
        "",
        f"You're registered for {challenge.title}.",
        "",
        f"Your participant number is #{participant.number}. Tell the volunteer at the desk this number when you arrive.",
        f"Time limit: {services.format_limit(challenge.time_limit_seconds)}.",
    ]
    if challenge.venue:
        lines.append(f"Venue: {challenge.venue}")
    if challenge.scheduled_at:
        lines.append(f"When: {challenge.scheduled_at.strftime('%A, %d %B %Y at %I:%M %p')}")
    lines += ["", f"Live leaderboard: {_public_url('challenges.leaderboard', challenge)}", "", "Good luck!"]
    organization = db.session.get(Organization, challenge.organization_id)
    try:
        send_email(participant.email, f"You're registered: {challenge.title} · #{participant.number}",
                   "\n".join(lines), organization)
    except Exception:
        current_app.logger.exception("Challenge confirmation email failed.")


@challenges.route("/c/<public_id>", methods=["GET", "POST"])
@limiter.limit("10 per minute;60 per hour", methods=["POST"])
def register(public_id):
    challenge = _public_challenge(public_id)
    if challenge.status == STATUS_FINISHED:  # once it's over, the challenge page is just the results
        return redirect(url_for("challenges.leaderboard", public_id=challenge.public_id))
    values = {"name": "", "email": "", "college": "", "phone": ""}
    if request.method == "POST":
        if request.form.get(HONEYPOT_FIELD):  # bots fill the hidden field; say thanks and drop it
            return render_template("challenges/registered.html", challenge=challenge, participant=None)
        if not challenge.accepts_registrations:
            flash("Registration for this challenge is closed.", "error")
            return render_template("challenges/register.html", challenge=challenge, values=values), 409
        data, errors = services.validate_participant(request.form)
        values = {**values, **{key: request.form.get(key, "") for key in values}}
        if not errors:
            participant, error = services.register_participant(challenge.id, data)
            if error == "duplicate":
                errors = ["This email address is already registered for this challenge. Check your inbox for your participant number."]
            elif error:
                errors = [error]
            else:
                _send_confirmation(challenge, participant)
                return render_template("challenges/registered.html", challenge=challenge, participant=participant)
        for message in errors:
            flash(message, "error")
        return render_template("challenges/register.html", challenge=challenge, values=values), 400
    return render_template("challenges/register.html", challenge=challenge, values=values)


@challenges.get("/c/<public_id>/leaderboard")
def leaderboard(public_id):
    challenge = _public_challenge(public_id)
    visible = challenge.leaderboard_public or _can_manage()
    if visible:
        services.sweep_time_up(challenge)
    response = make_response(render_template(
        "challenges/leaderboard.html",
        challenge=challenge,
        visible=visible,
        state=services.challenge_state(challenge, public=True) if visible else None,
        register_url=url_for("challenges.register", public_id=challenge.public_id),
    ))
    response.headers["Cache-Control"] = "no-store"
    return response


@challenges.get("/c/<public_id>/leaderboard.json")
def leaderboard_state(public_id):
    challenge = _public_challenge(public_id)
    if not (challenge.leaderboard_public or _can_manage()):
        return jsonify({"hidden": True}), 403
    services.sweep_time_up(challenge)
    response = jsonify(services.challenge_state(challenge, public=True))
    response.headers["Cache-Control"] = "no-store"
    return response


@challenges.route("/c/<public_id>/feedback/<token>", methods=["GET", "POST"])
@limiter.limit("20 per minute", methods=["POST"])
def feedback(public_id, token):
    challenge = db.session.scalar(db.select(Challenge).where(Challenge.public_id == public_id))
    participant = challenge_feedback.find_by_token(challenge, token) if challenge else None
    if participant is None:
        return render_template("challenges/feedback_invalid.html"), 404
    ranks = {p.id: rank for rank, p in services.ranked(challenge) if rank}
    context = {
        "challenge": challenge,
        "participant": participant,
        "rank": ranks.get(participant.id),
        "finishers": len(ranks),
        "labels": challenge_feedback.RATING_LABELS,
        "limit": challenge_feedback.COMMENT_LIMIT,
    }
    existing = participant.feedback
    values = {
        "rating": existing.rating if existing else 0,
        "comment": existing.comment if existing else "",
        "public_consent": existing.public_consent if existing else False,
    }
    if request.method == "POST":
        data, errors = challenge_feedback.validate(request.form)
        if errors:
            for message in errors:
                flash(message, "error")
            return render_template("challenges/feedback.html", values=data, **context), 400
        challenge_feedback.save(participant, data)
        return render_template("challenges/feedback_thanks.html", **context)
    response = make_response(render_template("challenges/feedback.html", values=values, updating=bool(existing), **context))
    # same-origin: the form's CSRF check needs a same-site Referer on HTTPS, while
    # other sites never see the personal link. (no-referrer broke submissions.)
    response.headers["Referrer-Policy"] = "same-origin"
    return response
