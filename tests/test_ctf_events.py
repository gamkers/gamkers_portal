"""Anonymous game analytics: the public collect endpoint and the admin live numbers."""

import json

from app.auth.models import User
from app.ctf.models import CtfEvent

PASSWORD = "safe-test-password-2026"


def _send(client, **event):
    return client.post("/ctf/event", data=json.dumps(event), content_type="text/plain")


def _admin(client):
    result = client.application.test_cli_runner().invoke(
        args=["create-admin", "--name", "Owner", "--email", "owner@example.com"],
        input=f"{PASSWORD}\n{PASSWORD}\n",
    )
    assert result.exit_code == 0, result.output
    client.post("/login", data={"email": "owner@example.com", "password": PASSWORD})


def test_collect_accepts_only_the_known_vocabulary(client):
    assert _send(client, v="abcd1234ef", k="open", g="arena", i="").status_code == 204
    assert _send(client, v="abcd1234ef", k="flag", g="lab", i="5").status_code == 204
    assert _send(client, v="abcd1234ef", k="gate", g="", i="denied").status_code == 204
    # Unknown kinds, out-of-range levels, bad IDs and junk are all rejected
    for bad in (
        dict(v="abcd1234ef", k="drop_table", g="arena", i=""),
        dict(v="abcd1234ef", k="flag", g="lab", i="6"),
        dict(v="abcd1234ef", k="flag", g="arena", i="-1"),
        dict(v="ABC<script>", k="open", g="arena", i=""),
        dict(v="abcd1234ef", k="gate", g="", i="hacked"),
    ):
        assert _send(client, **bad).status_code == 400, bad
    assert client.post("/ctf/event", data="not json", content_type="text/plain").status_code == 400
    assert client.post("/ctf/event", data="x" * 600, content_type="text/plain").status_code == 413
    assert CtfEvent.query.count() == 3


def test_flags_count_once_per_player_but_opens_every_time(client):
    for _ in range(3):
        _send(client, v="player0001", k="flag", g="arena", i="2")
        _send(client, v="player0001", k="open", g="lab", i="")
    assert CtfEvent.query.filter_by(kind="flag").count() == 1
    assert CtfEvent.query.filter_by(kind="open").count() == 3


def test_admins_see_live_numbers_and_visitors_do_not(client):
    _send(client, v="player0001", k="open", g="arena", i="")
    _send(client, v="player0001", k="flag", g="arena", i="0")
    _send(client, v="player0002", k="flag", g="recon", i="3")
    _send(client, v="player0002", k="gate", g="", i="join")
    assert client.get("/analytics/ctf.json").status_code == 302  # signed out

    _admin(client)
    data = client.get("/analytics/ctf.json").get_json()
    assert data["players_total"] == 2 and data["live_now"] == 2 and data["flags_total"] == 2
    arena = next(t for t in data["tracks"] if t["key"] == "arena")
    assert arena["levels"][0]["count"] == 1 and arena["players"] == 1
    assert next(g for g in data["gate"] if g["label"].startswith("Clicked"))["count"] == 1
    assert any("Image metadata" in e["what"] for e in data["recent"])
    page = client.get("/analytics").get_data(as_text=True)
    assert "CTF &amp; games" in page and "data-ctf-url" in page


def test_members_without_analytics_access_cannot_read_the_numbers(client):
    _admin(client)
    owner = User.query.filter_by(email="owner@example.com").one()
    from app.extensions import db

    guest = User(organization_id=owner.organization_id, name="Guest", email="guest@example.com", role="contributor")
    guest.set_password(PASSWORD)
    db.session.add(guest)
    db.session.commit()
    from app.auth.models import UserPermission

    db.session.add(UserPermission(user_id=guest.id, permission="responses.view", enabled=False))
    db.session.commit()
    client.post("/logout")
    client.post("/login", data={"email": "guest@example.com", "password": PASSWORD})
    assert client.get("/analytics/ctf.json").status_code == 302
