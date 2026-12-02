"""Collect anonymous game events, and serve the live numbers to admins."""

import json
import re

from flask import Blueprint, jsonify, request
from flask_login import login_required

from app.ctf.models import CtfEvent
from app.ctf.stats import build_ctf_stats
from app.extensions import csrf, db, limiter
from app.permissions import requires_permission
from app.resilience import DATABASE_ERRORS, database_down, mark_database_down

ctf = Blueprint("ctf", __name__)

VISITOR = re.compile(r"^[a-z0-9]{8,24}$")
LEVELS = {"arena": 7, "lab": 6, "recon": 7}
GATE_STEPS = {"denied", "unlocked", "granted", "join"}
# Flags and completions count once per player; opens and hints count every time.
ONCE = {"flag", "complete", "gate"}


def _valid(kind, game, item):
    """Only a small, fixed vocabulary is accepted. Anything else is dropped."""
    if kind == "open":
        return game in ("arena", "lab") and item == ""
    if kind == "hint":
        return game in ("arena", "lab") and item == ""
    if kind == "flag":
        return game in LEVELS and item.isdigit() and int(item) < LEVELS[game]
    if kind == "complete":
        return game in LEVELS and item == ""
    if kind == "gate":
        return game == "" and item in GATE_STEPS
    return False


@ctf.post("/ctf/event")
@csrf.exempt  # sent by sendBeacon from the public landing page; carries no session data
@limiter.limit("60 per minute;600 per hour")
def collect():
    if (request.content_length or 0) > 512:
        return "", 413
    try:
        data = json.loads(request.get_data(as_text=True) or "{}")
    except ValueError:
        return "", 400
    if not isinstance(data, dict):
        return "", 400
    visitor = str(data.get("v", ""))[:24]
    kind = str(data.get("k", ""))[:16]
    game = str(data.get("g", "") or "")[:12]
    item = str(data.get("i", "") if data.get("i") is not None else "")[:16]
    if not VISITOR.match(visitor) or not _valid(kind, game, item):
        return "", 400
    if database_down():
        return "", 204
    try:
        if kind in ONCE and CtfEvent.query.filter_by(visitor=visitor, kind=kind, game=game, item=item).first():
            return "", 204
        db.session.add(CtfEvent(visitor=visitor, kind=kind, game=game, item=item))
        db.session.commit()
    except DATABASE_ERRORS as error:
        db.session.rollback()
        mark_database_down(error)
    return "", 204


@ctf.get("/analytics/ctf.json")
@login_required
@requires_permission("responses.view")
def live_stats():
    response = jsonify(build_ctf_stats())
    response.headers["Cache-Control"] = "no-store"
    return response
