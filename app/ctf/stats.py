"""Live numbers for the CTF card on the admin Analytics page."""

from datetime import timedelta

from sqlalchemy import func

from app.ctf.models import CtfEvent
from app.extensions import db
from app.utils import utcnow

LIVE_WINDOW = timedelta(minutes=5)
TRACKS = [
    ("arena", "Arena terminal", ["Welcome aboard", "Hidden in plain sight", "Needle in the logs", "Signals decoded", "Ask nicely", "Talking to the chip", "Root of the community"]),
    ("lab", "Hardware Lab", ["Light it up", "Logic lock", "Find the UART", "Wire the adapter", "Tune the signal", "Build the GhostChip"]),
    ("recon", "Recon hunt", ["Console", "robots.txt", "HTTP header", "Image metadata", "Page source", "404 page", "security.txt"]),
]
GATE = [("denied", "Saw 'Hackers only'"), ("unlocked", "Unlocked by opening a game"), ("granted", "Saw 'Welcome, hacker'"), ("join", "Clicked Join on Discord")]
DESCRIBE = {
    "open": lambda e: f"opened the {'Arena terminal' if e.game == 'arena' else 'Hardware Lab'}",
    "hint": lambda e: f"used a hint in the {'Arena' if e.game == 'arena' else 'Lab'}",
    "complete": lambda e: f"completed the {dict((k, n) for k, n, _ in TRACKS)[e.game]}",
    "gate": lambda e: GATE_FEED.get(e.item, "used the Join gate"),
}
GATE_FEED = {
    "denied": "hit the 'Hackers only' gate",
    "unlocked": "unlocked the community by opening a game",
    "granted": "saw 'Welcome, hacker'",
    "join": "clicked Join and went to Discord",
}


def _distinct(*filters):
    return db.session.query(func.count(func.distinct(CtfEvent.visitor))).filter(*filters).scalar() or 0


def _describe(event):
    if event.kind == "flag":
        name, labels = next((n, labels) for k, n, labels in TRACKS if k == event.game)
        index = int(event.item)
        return f"captured {name} flag {index + 1}: {labels[index]}"
    return DESCRIBE.get(event.kind, lambda e: e.kind)(event)


def build_ctf_stats():
    now = utcnow()
    flag_counts = dict(
        ((game, item), count)
        for game, item, count in db.session.query(CtfEvent.game, CtfEvent.item, func.count())
        .filter(CtfEvent.kind == "flag").group_by(CtfEvent.game, CtfEvent.item)
    )
    completes = dict(
        db.session.query(CtfEvent.game, func.count()).filter(CtfEvent.kind == "complete").group_by(CtfEvent.game)
    )
    tracks = []
    for key, name, labels in TRACKS:
        players = _distinct(CtfEvent.game == key, CtfEvent.kind.in_(("open", "flag")))
        levels = [{"label": label, "count": flag_counts.get((key, str(i)), 0)} for i, label in enumerate(labels)]
        tracks.append({"key": key, "name": name, "players": players, "completed": completes.get(key, 0), "levels": levels})
    gate_counts = dict(
        db.session.query(CtfEvent.item, func.count()).filter(CtfEvent.kind == "gate").group_by(CtfEvent.item)
    )
    # Activity per hour for the last 24 hours, oldest first.
    start = (now - timedelta(hours=23)).replace(minute=0, second=0, microsecond=0)
    hourly = [0] * 24
    for (created,) in db.session.query(CtfEvent.created_at).filter(CtfEvent.created_at >= start):
        slot = int((created - start).total_seconds() // 3600)
        if 0 <= slot < 24:
            hourly[slot] += 1
    recent = CtfEvent.query.order_by(CtfEvent.id.desc()).limit(15).all()
    return {
        "generated_at": now.isoformat() + "Z",
        "live_now": _distinct(CtfEvent.created_at >= now - LIVE_WINDOW),
        "players_total": _distinct(),
        "players_24h": _distinct(CtfEvent.created_at >= now - timedelta(hours=24)),
        "flags_total": sum(flag_counts.values()),
        "opens": dict(db.session.query(CtfEvent.game, func.count()).filter(CtfEvent.kind == "open").group_by(CtfEvent.game)),
        "hints": db.session.query(func.count()).filter(CtfEvent.kind == "hint").scalar() or 0,
        "tracks": tracks,
        "gate": [{"label": label, "count": gate_counts.get(key, 0)} for key, label in GATE],
        "hourly": hourly,
        "recent": [
            {"who": f"Player #{e.visitor[:4]}", "what": _describe(e), "at": e.created_at.isoformat() + "Z"}
            for e in recent
        ],
    }
