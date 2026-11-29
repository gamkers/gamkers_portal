import io
import re

import pytest
from openpyxl import load_workbook

from app.challenges import services
from app.challenges.models import Challenge, ChallengeFeedback, ChallengeParticipant
from app.extensions import db

ADMIN_EMAIL = "challenge-admin@example.com"
ADMIN_PASSWORD = "safe-test-password-2026"


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.challenges.routes.send_email",
        lambda recipient, subject, body, organization=None, **kw: sent.append(
            {"to": recipient, "subject": subject, "body": body}
        ) or True,
    )
    return sent


@pytest.fixture
def clock(monkeypatch):
    """A controllable server clock (epoch ms)."""
    state = {"now": 1_800_000_000_000}
    monkeypatch.setattr(services, "now_ms", lambda: state["now"])
    return state


def _sign_in(client):
    result = client.application.test_cli_runner().invoke(
        args=["create-admin", "--name", "Challenge Admin", "--email", ADMIN_EMAIL],
        input=f"{ADMIN_PASSWORD}\n{ADMIN_PASSWORD}\n",
    )
    assert result.exit_code == 0, result.output
    client.post("/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})


def _create(client, title="RF Speedrun", minutes=10, status=None):
    client.post("/challenges", data={"title": title, "limit_minutes": minutes, "limit_seconds": 0,
                                     "venue": "Lab 3", "description": "Find the signal."})
    challenge = Challenge.query.filter_by(title=title).one()
    if status:
        client.post(f"/challenges/{challenge.id}/status", data={"status": status})
    return challenge


def _student(name, email, college="Northstar Institute"):
    return {"name": name, "email": email, "college": college, "phone": ""}


def _act(client, challenge, participant, action):
    return client.post(
        f"/challenges/{challenge.id}/participants/{participant.id}/{action}",
        headers={"X-Requested-With": "fetch"},
    )


def test_registration_needs_open_challenge_and_blocks_duplicates(client, outbox):
    assert client.get("/challenges").status_code == 302  # admin sign-in required
    _sign_in(client)
    challenge = _create(client)
    client.post("/logout")

    assert client.get(f"/c/{challenge.public_id}").status_code == 404  # drafts are hidden

    client.post("/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    client.post(f"/challenges/{challenge.id}/status", data={"status": "open"})
    client.post("/logout")

    page = client.get(f"/c/{challenge.public_id}")
    assert page.status_code == 200 and b"Register for the challenge" in page.data

    first = client.post(f"/c/{challenge.public_id}", data=_student("Priya Raman", "Priya@Example.com"))
    assert first.status_code == 200 and b"#1" in first.data
    second = client.post(f"/c/{challenge.public_id}", data=_student("Arun K", "arun@example.com"))
    assert b"#2" in second.data
    assert [p.number for p in ChallengeParticipant.query.order_by(ChallengeParticipant.number)] == [1, 2]
    assert outbox[0]["to"] == "priya@example.com" and "#1" in outbox[0]["subject"]

    duplicate = client.post(f"/c/{challenge.public_id}", data=_student("Priya Again", "PRIYA@example.com"))
    assert duplicate.status_code == 400 and b"already registered" in duplicate.data

    html = client.post(f"/c/{challenge.public_id}", data=_student("<b>Bad</b>", "bad@example.com"))
    assert html.status_code == 400 and b"remove HTML tags" in html.data

    bot = client.post(f"/c/{challenge.public_id}", data={**_student("Bot", "bot@example.com"), "hp_website": "x"})
    assert bot.status_code == 200
    assert ChallengeParticipant.query.count() == 2


def test_timer_ranking_time_up_and_public_board(client, outbox, clock):
    _sign_in(client)
    challenge = _create(client, minutes=10, status="open")
    for name, email in [("Asha", "asha@example.com"), ("Bala", "bala@example.com"),
                        ("Chen", "chen@example.com"), ("Dev", "dev@example.com")]:
        client.post(f"/challenges/{challenge.id}/participants", data=_student(name, email))
    asha, bala, chen, dev = ChallengeParticipant.query.order_by(ChallengeParticipant.number).all()

    locked = _act(client, challenge, asha, "start")
    assert locked.status_code == 409 and b"Live" in locked.data  # timers need a live challenge

    client.post(f"/challenges/{challenge.id}/status", data={"status": "live"})
    start = clock["now"]
    assert _act(client, challenge, asha, "start").status_code == 200
    clock["now"] = start + 1_000
    _act(client, challenge, bala, "start")
    clock["now"] = start + 2_000
    _act(client, challenge, chen, "start")
    clock["now"] = start + 61_000
    _act(client, challenge, bala, "stop")      # 60.0 s
    clock["now"] = start + 91_500
    _act(client, challenge, asha, "stop")      # 91.5 s
    assert _act(client, challenge, asha, "stop").status_code == 409  # already stopped

    clock["now"] = start + 2_000 + 600_000      # Chen hits the 10 minute limit
    state = client.get(f"/challenges/{challenge.id}/state.json").get_json()
    order = [(p["name"], p["status"], p["rank"], p["elapsed_ms"]) for p in state["participants"]]
    assert order == [
        ("Bala", "finished", 1, 60_000),
        ("Asha", "finished", 2, 91_500),
        ("Chen", "time_up", None, 600_000),
        ("Dev", "registered", None, None),
    ]
    assert state["participants"][0]["time"] == "01:00.0"

    board = client.get(f"/c/{challenge.public_id}/leaderboard.json").get_json()
    assert [p["name"] for p in board["participants"]] == ["Bala", "Asha", "Chen"]  # waiting hidden
    assert all("email" not in p for p in board["participants"])
    page = client.get(f"/c/{challenge.public_id}/leaderboard")
    assert b"Bala" in page.data and b"bala@example.com" not in page.data

    _act(client, challenge, asha, "reset")
    db.session.expire_all()
    assert db.session.get(ChallengeParticipant, asha.id).status == "registered"
    _act(client, challenge, dev, "disqualify")
    db.session.expire_all()
    assert db.session.get(ChallengeParticipant, dev.id).status == "disqualified"


def test_hidden_board_finish_and_exports(client, outbox, clock):
    _sign_in(client)
    challenge = _create(client, minutes=5, status="live")
    client.post(f"/challenges/{challenge.id}/participants", data=_student("=HYPERLINK(\"x\")", "evil@example.com"))
    client.post(f"/challenges/{challenge.id}/participants", data=_student("Runner", "run@example.com"))
    evil, runner = ChallengeParticipant.query.order_by(ChallengeParticipant.number).all()
    start = clock["now"]
    _act(client, challenge, evil, "start")
    _act(client, challenge, runner, "start")
    clock["now"] = start + 42_300
    _act(client, challenge, evil, "stop")

    client.post(f"/challenges/{challenge.id}/toggle", data={"field": "leaderboard"})
    client.post("/logout")
    assert client.get(f"/c/{challenge.public_id}/leaderboard.json").status_code == 403
    assert b"coming soon" in client.get(f"/c/{challenge.public_id}/leaderboard").data

    client.post("/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    clock["now"] = start + 100_000
    client.post(f"/challenges/{challenge.id}/status", data={"status": "finished"})
    db.session.expire_all()
    finished = db.session.get(Challenge, challenge.id)
    assert finished.status == "finished" and not finished.registration_open
    assert db.session.get(ChallengeParticipant, runner.id).status == "time_up"  # stopped on finish

    csv_text = client.get(f"/challenges/{challenge.id}/export.csv").get_data(as_text=True)
    assert "Rank,Number,Name,Email" in csv_text
    assert "'=HYPERLINK" in csv_text  # formula injection neutralised
    assert "00:42.3" in csv_text

    xlsx = client.get(f"/challenges/{challenge.id}/export.xlsx")
    sheet = load_workbook(io.BytesIO(xlsx.data)).active
    assert sheet["C2"].value.startswith("'=")
    assert sheet["A2"].value == 1


def test_open_redirect_is_blocked(client, outbox):
    _sign_in(client)
    challenge = _create(client, status="open")
    response = client.post(f"/challenges/{challenge.id}/status",
                           data={"status": "live", "next": "//evil.example/phish"})
    assert response.headers["Location"].endswith(f"/challenges/{challenge.id}")


def test_landing_lists_live_and_open_challenges_and_finished_winners(client, outbox, clock):
    _sign_in(client)
    draft = _create(client, title="Secret Draft")
    live = _create(client, title="Live Lockpick", status="live")
    open_one = _create(client, title="Open Crypto Sprint", status="open")
    done = _create(client, title="Finished Flag Hunt", status="live")
    hidden = _create(client, title="Hidden Results Run", status="live")
    client.post(f"/challenges/{done.id}/participants", data=_student("Winner Wren", "wren@example.com"))
    wren = ChallengeParticipant.query.filter_by(email="wren@example.com").one()
    start = clock["now"]
    _act(client, done, wren, "start")
    clock["now"] = start + 33_300
    _act(client, done, wren, "stop")
    for challenge in (done, hidden):
        client.post(f"/challenges/{challenge.id}/status", data={"status": "finished"})
    client.post(f"/challenges/{hidden.id}/toggle", data={"field": "leaderboard"})

    # End challenge button shows while a challenge is running, not after it ends
    assert b"End challenge" in client.get(f"/challenges/{live.id}/desk").data
    assert b"End challenge" in client.get(f"/challenges/{live.id}").data
    assert b"End challenge" not in client.get(f"/challenges/{done.id}").data

    client.post("/logout")
    page = client.get("/").get_data(as_text=True)
    assert "Live Lockpick" in page and f'href="/c/{live.public_id}"' in page  # card opens the challenge page
    assert "Open Crypto Sprint" in page and f'href="/c/{open_one.public_id}"' in page
    assert page.index("Live Lockpick") < page.index("Open Crypto Sprint")  # live first
    assert "Secret Draft" not in page
    assert "Finished Flag Hunt" in page and "Winner Wren" in page and "00:33.3" in page
    assert "Hidden Results Run" not in page  # finished but leaderboard hidden
    assert draft.public_id not in page


def test_ending_a_challenge_emails_feedback_links_and_collects_responses(client, outbox, clock, monkeypatch):
    feedback_mail = []
    monkeypatch.setattr(
        "app.challenges.feedback.send_email",
        lambda recipient, subject, body, organization=None, **kw: feedback_mail.append(
            {"to": recipient, "subject": subject, "body": body}
        ) or True,
    )
    _sign_in(client)
    challenge = _create(client, title="Packet Sprint", minutes=5, status="live")
    for name, email in [("Fast Fay", "fay@example.com"), ("Slow Sam", "sam@example.com"),
                        ("No Show", "noshow@example.com"), ("Cheat Chris", "chris@example.com")]:
        client.post(f"/challenges/{challenge.id}/participants", data=_student(name, email))
    fay, sam, noshow, chris = ChallengeParticipant.query.order_by(ChallengeParticipant.number).all()
    start = clock["now"]
    for person in (fay, sam, chris):
        _act(client, challenge, person, "start")
    clock["now"] = start + 45_000
    _act(client, challenge, fay, "stop")
    _act(client, challenge, chris, "disqualify")
    clock["now"] = start + 400_000  # Sam runs out of time

    ended = client.post(f"/challenges/{challenge.id}/status", data={"status": "finished"}, follow_redirects=True)
    assert b"Feedback emails are on their way to 2 participants" in ended.data
    assert sorted(m["to"] for m in feedback_mail) == ["fay@example.com", "sam@example.com"]
    fay_mail = next(m for m in feedback_mail if m["to"] == "fay@example.com")
    assert "00:45.0" in fay_mail["body"] and "#1 of 1" in fay_mail["body"]
    link = re.search(r"https://forms\.example(/c/\S+/feedback/\S+)", fay_mail["body"]).group(1)

    # Retrying only targets people who weren't sent one
    again = client.post(f"/challenges/{challenge.id}/feedback/send", follow_redirects=True)
    assert b"already been sent" in again.data and len(feedback_mail) == 2

    client.post("/logout")
    page = client.get(link)
    assert page.status_code == 200 and b"00:45.0" in page.data and b"Rank #1" in page.data
    assert client.post(link, data={"rating": "9", "comment": "x"}).status_code == 400
    assert client.post(link, data={"rating": "4", "comment": "<b>hi</b>"}).status_code == 400
    assert b"Thank you" in client.post(link, data={"rating": "4", "comment": "Loved the RF puzzle.", "public_consent": "yes"}).data
    assert b"already sent feedback" in client.get(link).data
    client.post(link, data={"rating": "5", "comment": "Even better on reflection."})
    assert ChallengeFeedback.query.count() == 1
    saved = ChallengeFeedback.query.one()
    assert saved.rating == 5 and saved.public_consent is False

    assert client.get(f"/c/{challenge.public_id}/feedback/not-a-real-token").status_code == 404

    client.post("/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    detail = client.get(f"/challenges/{challenge.id}").get_data(as_text=True)
    assert "Even better on reflection." in detail and "1 of 2 participants responded" in detail
    csv_text = client.get(f"/challenges/{challenge.id}/export.csv").get_data(as_text=True)
    assert "Rating (1-5)" in csv_text and "Even better on reflection." in csv_text


def test_cards_open_challenge_page_with_leaderboard_button_and_finished_shows_results(client, outbox):
    _sign_in(client)
    challenge = _create(client, title="Signup Sprint", status="live")
    client.post("/logout")

    landing = client.get("/").get_data(as_text=True)
    assert 'id="challenge"' not in landing  # no separate sign-up section
    assert f'href="/c/{challenge.public_id}"' in landing

    page = client.get(f"/c/{challenge.public_id}").get_data(as_text=True)
    assert "Register for the challenge" in page
    assert f'href="/c/{challenge.public_id}/leaderboard"' in page and "Watch the live leaderboard" in page
    done = client.post(f"/c/{challenge.public_id}", data=_student("Landing Lee", "lee@example.com"))
    assert done.status_code == 200 and b"#1" in done.data

    client.post("/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    client.post(f"/challenges/{challenge.id}/status", data={"status": "finished"})
    client.post("/logout")
    response = client.get(f"/c/{challenge.public_id}")
    assert response.status_code == 302 and response.headers["Location"].endswith(f"/c/{challenge.public_id}/leaderboard")
    assert client.post(f"/c/{challenge.public_id}", data=_student("Late Lou", "lou@example.com")).status_code == 302


def test_control_desk_permission_runs_timers_but_cannot_manage(client, outbox, clock):
    from app.auth.models import RolePermission, User

    _sign_in(client)
    live = _create(client, title="Desk Duty", status="live")
    _create(client, title="Still Drafting")
    client.post(f"/challenges/{live.id}/participants", data=_student("Runner Ravi", "ravi@example.com"))
    ravi = ChallengeParticipant.query.one()
    admin = User.query.filter_by(email=ADMIN_EMAIL).one()
    volunteer = User(organization_id=admin.organization_id, name="Vol Unteer", email="vol@example.com", role="contributor")
    volunteer.set_password("volunteer-password-2026")
    db.session.add(volunteer)
    db.session.commit()
    client.post("/logout")

    # Without the permission a contributor can't reach challenges at all
    client.post("/login", data={"email": "vol@example.com", "password": "volunteer-password-2026"})
    assert client.get(f"/challenges/{live.id}/desk").status_code == 302
    assert b"Challenges</a>" not in client.get("/dashboard").data
    client.post("/logout")

    db.session.add(RolePermission(organization_id=admin.organization_id, role="contributor",
                                  permission="challenges.desk", enabled=True))
    db.session.commit()
    client.post("/login", data={"email": "vol@example.com", "password": "volunteer-password-2026"})

    listing = client.get("/challenges").get_data(as_text=True)
    assert "Desk Duty" in listing and "Still Drafting" not in listing  # only runnable challenges
    assert "Create a challenge" not in listing and f"/challenges/{live.id}/desk" in listing
    desk = client.get(f"/challenges/{live.id}/desk").get_data(as_text=True)
    assert "Control desk" in desk and "End challenge" not in desk and "Details &amp; export" not in desk

    assert _act(client, live, ravi, "start").status_code == 200
    clock["now"] += 30_000
    assert _act(client, live, ravi, "stop").get_json()["state"]["participants"][0]["time"] == "00:30.0"
    assert _act(client, live, ravi, "reset").status_code == 200
    added = client.post(f"/challenges/{live.id}/participants", data=_student("Walk In", "walk@example.com"),
                        headers={"X-Requested-With": "fetch"})
    assert added.get_json()["ok"] is True

    # Organiser-only actions stay locked
    assert _act(client, live, ravi, "disqualify").status_code == 403
    assert _act(client, live, ravi, "delete").status_code == 403
    assert client.get(f"/challenges/{live.id}").status_code == 302
    assert client.get(f"/challenges/{live.id}/export.csv").status_code == 302
    client.post(f"/challenges/{live.id}/status", data={"status": "finished"})
    client.post("/challenges", data={"title": "Sneaky", "limit_minutes": 5, "limit_seconds": 0})
    db.session.expire_all()
    assert db.session.get(Challenge, live.id).status == "live"
    assert Challenge.query.filter_by(title="Sneaky").count() == 0


def test_feedback_link_submits_over_https_with_csrf_checks(app, client, outbox, clock, monkeypatch):
    """Regression: the page used to send no Referer, so HTTPS CSRF checks rejected
    every submission ("The referrer header is missing") and nothing was saved."""
    feedback_mail = []
    monkeypatch.setattr(
        "app.challenges.feedback.send_email",
        lambda recipient, subject, body, organization=None, **kw: feedback_mail.append(body) or True,
    )
    _sign_in(client)
    challenge = _create(client, title="HTTPS Sprint", minutes=5, status="live")
    client.post(f"/challenges/{challenge.id}/participants", data=_student("Secure Sam", "sam@example.com"))
    sam = ChallengeParticipant.query.one()
    _act(client, challenge, sam, "start")
    clock["now"] += 20_000
    _act(client, challenge, sam, "stop")
    client.post(f"/challenges/{challenge.id}/status", data={"status": "finished"})
    link = re.search(r"https://forms\.example(/c/\S+/feedback/\S+)", feedback_mail[0]).group(1)
    client.post("/logout")

    app.config["WTF_CSRF_ENABLED"] = True
    browser = app.test_client()
    page = browser.get(link, base_url="https://forms.example")
    assert page.status_code == 200
    # Same-site requests carry the Referer the CSRF check needs; other sites get nothing.
    assert page.headers["Referrer-Policy"] == "same-origin"
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)).group(1)
    sent = browser.post(link, base_url="https://forms.example",
                        data={"csrf_token": csrf, "rating": "5", "comment": "Smooth over HTTPS."},
                        headers={"Referer": f"https://forms.example{link}"})
    assert sent.status_code == 200 and b"Thank you" in sent.data
    assert ChallengeFeedback.query.one().comment == "Smooth over HTTPS."


def test_footer_portal_link_is_not_covered_by_a_wordmark(client):
    page = client.get("/").get_data(as_text=True)
    assert "x-wordmark" not in page
    assert 'href="/login">Portal login' in page
