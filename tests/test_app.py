import io
import json
import socket
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.extensions import db
from app.models import Form, Organization, PasswordReset, RolePermission, User, utcnow
from app.security import hash_token


def register(client, email="admin@example.com"):
    result = client.application.test_cli_runner().invoke(
        args=["create-admin", "--name", "Alex Admin", "--email", email],
        input="a-very-long-password\na-very-long-password\n",
    )
    assert result.exit_code == 0, result.output
    return login(client, email)


def login(client, email="admin@example.com"):
    return client.post(
        "/login",
        data={"email": email, "password": "a-very-long-password"},
        follow_redirects=True,
    )


def test_public_signup_is_disabled_and_cli_creates_the_single_admin(client, app):
    assert client.get("/signup").status_code == 404
    assert client.post("/signup").status_code == 404
    response = register(client)
    assert response.status_code == 200
    assert b"GAMKERS PORTAL" in response.data
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "admin@example.com"))
        assert user.role == "admin"
        assert user.admin_slot == 1
        assert user.organization.name == "GAMKERS PORTAL"
    result = client.application.test_cli_runner().invoke(
        args=["create-admin", "--name", "Another Admin", "--email", "other@example.com"],
        input="another-safe-password\nanother-safe-password\n",
    )
    assert result.exit_code != 0
    assert "single admin account" in result.output


def test_form_can_be_published_and_sends_a_confirmation(app, client, monkeypatch):
    register(client)
    questions = [
        {"id": "name", "title": "Your name", "type": "short_text", "required": True, "options": []},
        {"id": "email", "title": "Your email", "type": "email", "required": True, "options": []},
    ]
    response = client.post(
        "/forms/new",
        data={
            "title": "Workshop registration",
            "description": "Reserve a place.",
            "questions": json.dumps(questions),
            "confirmation_subject": "You're on the list, {name}",
            "confirmation_body": "Thanks {name}. We will write to {email}.",
            "publish": "yes",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        form = db.session.scalar(db.select(Form).where(Form.title == "Workshop registration"))
        assert form.is_published
        public_id = form.public_id

    sent = []
    monkeypatch.setattr("app.forms.routes.send_email", lambda *args: sent.append(args) or True)
    response = client.post(
        f"/f/{public_id}",
        data={"name": "Alex", "email": "alex@example.com"},
    )
    assert response.status_code == 200
    assert b"confirmation email is on its way" in response.data
    assert sent[0][0:3] == (
        "alex@example.com",
        "You're on the list, Alex",
        "Thanks Alex. We will write to alex@example.com.",
    )


def test_published_form_requires_respondent_email(client):
    register(client)
    response = client.post(
        "/forms/new",
        data={
            "title": "No email",
            "questions": json.dumps(
                [{"id": "name", "title": "Name", "type": "short_text", "required": True}]
            ),
            "confirmation_subject": "Thanks",
            "confirmation_body": "Received",
            "publish": "yes",
        },
    )
    assert response.status_code == 400
    assert b"Add a required email question" in response.data


def test_tenant_form_access_is_scoped_to_the_current_organisation(app, client):
    register(client)
    with app.app_context():
        other_org = Organization(name="Other company")
        other_admin = User(name="Other", email="other@example.com", role="developer", organization=other_org)
        other_admin.set_password("another-long-password")
        other_form = Form(
            organization=other_org,
            creator=other_admin,
            title="Private form",
            public_id="private-form",
            questions=[],
        )
        db.session.add_all([other_admin, other_form])
        db.session.commit()
        form_id = other_form.id
    assert client.get(f"/forms/{form_id}/edit").status_code == 404


def test_member_cannot_change_organisation_settings(app, client):
    register(client)
    with app.app_context():
        member = User(
            organization_id=1,
            name="Sam Member",
            email="member@example.com",
            role="contributor",
        )
        member.set_password("a-very-long-password")
        db.session.add(member)
        db.session.commit()
    client.post("/logout")
    login(client, "member@example.com")
    response = client.post(
        "/settings/organisation",
        data={"name": "Changed", "website": "https://example.com"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"do not have permission" in response.data
    with app.app_context():
        assert db.session.get(Organization, 1).name == "GAMKERS PORTAL"


def test_password_reset_token_is_single_use(app, client):
    with app.app_context():
        organization = Organization(name="Northstar Labs")
        user = User(name="Alex", email="alex@example.com", role="admin", organization=organization)
        user.set_password("old-password-that-is-long")
        db.session.add(user)
        db.session.flush()
        token = "one-time-test-token"
        reset = PasswordReset(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(minutes=30),
        )
        db.session.add(reset)
        db.session.commit()
    response = client.post(
        f"/reset-password/{token}",
        data={"password": "new-password-that-is-long"},
        follow_redirects=True,
    )
    assert b"Your password has been updated" in response.data
    response = client.get(f"/reset-password/{token}", follow_redirects=True)
    assert b"invalid or has expired" in response.data
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "alex@example.com"))
        assert user.check_password("new-password-that-is-long")


def test_password_reset_link_uses_configured_origin_not_host_header(app, client, monkeypatch):
    with app.app_context():
        organization = Organization(name="Northstar Labs")
        user = User(name="Alex", email="alex@example.com", role="admin", organization=organization)
        user.set_password("old-password-that-is-long")
        db.session.add(user)
        db.session.commit()

    sent = []
    monkeypatch.setattr("app.auth.routes.send_email", lambda *args: sent.append(args) or True)
    client.post(
        "/forgot-password",
        data={"email": "alex@example.com"},
        headers={"Host": "attacker.example"},
    )
    assert sent[0][2].startswith("Reset your password")
    assert "https://forms.example/reset-password/" in sent[0][2]
    assert "attacker.example" not in sent[0][2]


def test_smtp_delivery_rejects_private_network_targets(app, monkeypatch):
    with app.app_context():
        monkeypatch.setattr(
            "app.mail.socket.getaddrinfo",
            lambda *args, **kwargs: [
                (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", 587))
            ],
        )
        organization = SimpleNamespace(
            smtp_host="mail.example.com",
            smtp_port=587,
            smtp_username=None,
            smtp_password_encrypted=None,
            smtp_sender="noreply@example.com",
            smtp_security="starttls",
        )
        from app.mail import send_email

        try:
            send_email("user@example.com", "Subject", "Body", organization)
        except ValueError as error:
            assert "public IP addresses" in str(error)
        else:
            raise AssertionError("Private SMTP targets must be rejected.")


def test_bulk_mail_import_sends_individual_personalised_messages(client, monkeypatch):
    register(client)
    sent = []
    monkeypatch.setattr(
        "app.bulk_mail.send_email",
        lambda *args: sent.append(args) or True,
    )
    response = client.post(
        "/mail/bulk",
        data={
            "subject": "Hello {name}",
            "body": "Hello {name} ({email})",
            "recipient_file": (
                io.BytesIO(
                    b"email,name\nalex@example.com,Alex\n"
                    b"alex@example.com,Duplicate\ninvalid,Nope\nsam@example.com,Sam\n"
                ),
                "team.csv",
            ),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"2 sent, 0 failed, 1 invalid and 1 duplicate rows skipped" in response.data
    assert [(message[0], message[1], message[2]) for message in sent] == [
        ("alex@example.com", "Hello Alex", "Hello Alex (alex@example.com)"),
        ("sam@example.com", "Hello Sam", "Hello Sam (sam@example.com)"),
    ]


def test_admin_can_change_role_permissions_without_granting_admin_privilege(
    client, app
):
    register(client)
    with app.app_context():
        admin = db.session.scalar(db.select(User).where(User.email == "admin@example.com"))
        user = User(
            name="Sam",
            email="sam@example.com",
            role="contributor",
            organization_id=admin.organization_id,
        )
        user.set_password("a-very-long-password")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    response = client.post(
        "/settings/team/permissions",
        data={
            "developer:bulk_mail.send": "on",
            "admin:team.manage": "off",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        admin = db.session.scalar(db.select(User).where(User.email == "admin@example.com"))
        assert admin.has_permission("team.manage")
        permission = RolePermission.query.filter_by(
            organization_id=admin.organization_id,
            role="developer",
            permission="bulk_mail.send",
        ).one()
        assert permission.enabled
        developer = User(
            name="Dev",
            email="dev@example.com",
            role="developer",
            organization_id=admin.organization_id,
        )
        developer.set_password("a-very-long-password")
        db.session.add(developer)
        db.session.flush()
        assert developer.has_permission("bulk_mail.send")
        assert not db.session.get(User, user_id).has_permission("bulk_mail.send")

    # The owner can appoint another admin, who then has full access.
    response = client.post(
        f"/settings/team/{user_id}/role",
        data={"role": "admin"},
        follow_redirects=True,
    )
    assert b"Role updated." in response.data
    with app.app_context():
        promoted = db.session.get(User, user_id)
        assert promoted.role == "admin" and not promoted.is_owner
        assert promoted.has_permission("team.manage") and promoted.has_permission("bulk_mail.send")

def test_hsts_present_on_csrf_failure(app):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    response = client.post("/login", data={})  # unga login URL ah podunga
    assert response.status_code == 400
    assert response.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"


DENIED_BROWSER_FEATURES = {
    "camera",
    "microphone",
    "geolocation",
    "payment",
    "usb",
    "accelerometer",
    "gyroscope",
}


def _permissions_policy(response):
    header = response.headers["Permissions-Policy"]
    return dict(directive.strip().split("=", 1) for directive in header.split(","))


@pytest.mark.parametrize(
    "path",
    ["/", "/login", "/dashboard", "/does-not-exist", "/static/css/app.css"],
)
def test_permissions_policy_denies_unused_device_apis_on_every_response(client, path):
    response = client.get(path)
    policy = _permissions_policy(response)
    assert set(policy) == DENIED_BROWSER_FEATURES
    assert set(policy.values()) == {"()"}


def test_permissions_policy_does_not_block_features_the_app_uses(client):
    # app.js, team.js and community.js rely on the Clipboard and Web Share APIs.
    policy = _permissions_policy(client.get("/"))
    assert "clipboard-write" not in policy
    assert "web-share" not in policy


def test_permissions_policy_present_on_csrf_failure(app):
    app.config["WTF_CSRF_ENABLED"] = True
    response = app.test_client().post("/login", data={})
    assert response.status_code == 400
    assert set(_permissions_policy(response)) == DENIED_BROWSER_FEATURES


@pytest.mark.parametrize(
    ("value", "expected_env", "expected_secure"),
    [
        (None, "production", True),
        ("production", "production", True),
        (" Production ", "production", True),
        ("development", "development", False),
        ("DEVELOPMENT", "development", False),
    ],
)
def test_app_env_selects_environment_settings(
    monkeypatch, tmp_path, value, expected_env, expected_secure
):
    from app import create_app

    if value is None:
        monkeypatch.delenv("APP_ENV", raising=False)
    else:
        monkeypatch.setenv("APP_ENV", value)
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-key-not-for-production",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "CERTIFICATE_STORAGE_PATH": str(tmp_path / "certificates"),
            "CERTIFICATE_UPLOAD_PATH": str(tmp_path / "certificate-uploads"),
            "FORM_BANNER_STORAGE_PATH": str(tmp_path / "form-banners"),
        }
    )
    assert app.config["APP_ENV"] == expected_env
    assert app.config["SESSION_COOKIE_SECURE"] is expected_secure
    assert app.config["REMEMBER_COOKIE_SECURE"] is expected_secure


@pytest.mark.parametrize("value", ["staging", "prod", "", "1"])
def test_unknown_app_env_is_rejected(monkeypatch, value):
    from config import get_config

    monkeypatch.setenv("APP_ENV", value)
    with pytest.raises(RuntimeError, match="APP_ENV"):
        get_config()


def test_logout_survives_expired_csrf_token_and_signed_out_state(app):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    with client.session_transaction() as session:
        session["leftover"] = "x"
    response = client.post("/logout")  # no/expired CSRF token
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert "leftover" not in session
    assert client.get("/logout").status_code == 405


def test_forgot_password_is_limited_per_email_address(tmp_path):
    # The shared `app` fixture disables the limiter (Flask-Limiter then never sets up
    # its storage), so build an app with rate limiting on and restore the limiter after.
    from app import create_app
    from app.extensions import limiter

    limited_app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-key-not-for-production",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "CERTIFICATE_STORAGE_PATH": str(tmp_path / "certificates"),
            "CERTIFICATE_UPLOAD_PATH": str(tmp_path / "certificate-uploads"),
            "FORM_BANNER_STORAGE_PATH": str(tmp_path / "form-banners"),
            "TEAM_PHOTO_STORAGE_PATH": str(tmp_path / "team-photos"),
            "SESSION_COOKIE_SECURE": False,
            "REMEMBER_COOKIE_SECURE": False,
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": True,
            "RATELIMIT_STORAGE_URI": "memory://",
        }
    )
    try:
        with limited_app.app_context():
            db.create_all()
            client = limited_app.test_client()
            for _ in range(3):
                response = client.post("/forgot-password", data={"email": "target@example.com"})
                assert response.status_code == 302
            # A different address is unaffected by the first address's limit.
            response = client.post("/forgot-password", data={"email": "other@example.com"})
            assert response.status_code == 302
            # The fourth request for the same address is refused, whatever the case or spacing.
            response = client.post("/forgot-password", data={"email": " Target@Example.com "})
            assert response.status_code == 429
            db.session.remove()
            db.drop_all()
    finally:
        limiter.reset()
        limiter.enabled = False


def test_short_secret_key_logs_a_production_warning(app, caplog):
    from app import _warn_about_weak_production_settings

    app.config["SECRET_KEY"] = "too-short"
    with caplog.at_level("WARNING"):
        _warn_about_weak_production_settings(app)
    assert "SECRET_KEY should be at least 32 random bytes" in caplog.text

    caplog.clear()
    app.config["SECRET_KEY"] = "k" * 32
    with caplog.at_level("WARNING"):
        _warn_about_weak_production_settings(app)
    assert "SECRET_KEY" not in caplog.text


def test_landing_tells_the_story_and_lists_every_community_platform(client):
    from app.main.community import SOCIALS

    page = client.get("/").get_data(as_text=True)
    assert "India's fastest growing" in page and "Our story" in page
    for social in SOCIALS:
        assert social["url"] in page
    assert "linkedin.com/company/gamkers" in page and "chat.whatsapp.com/" in page
    assert 'data-count="200"' in page  # Instagram count shown in the About cards
    from app.main.community import COLLEGE_INVITE_URL

    assert 'id="invite"' in page and COLLEGE_INVITE_URL.replace("&", "&amp;") in page


def test_ctf_hexagon_opens_the_arena_with_live_site_data(client):
    import json
    import re

    from app.main.community import ARENA_DISCORD_URL

    page = client.get("/").get_data(as_text=True)
    assert 'class="x-arena-open"' in page and "data-arena-open" in page
    raw = re.search(r'<script type="application/json" id="arena-data"[^>]*>(.*?)</script>', page, re.S).group(1)
    data = json.loads(raw)
    assert data["reward"] == ARENA_DISCORD_URL == "https://discord.gg/vNhKcs7AUV"
    assert {p["slug"] for p in data["products"]} == {"ghostchip", "phantom32"}
    assert any(s["name"] == "WhatsApp" for s in data["socials"])
    assert "js/arena.js" in page and "css/arena.css" in page
    # The terminal itself is not loaded until someone opens it
    assert '<script src="/static/js/arena.js' not in page
    assert client.get("/static/js/arena.js").status_code == 200


def test_lab_hexagon_opens_the_hardware_lab(client):
    page = client.get("/").get_data(as_text=True)
    assert "data-lab-open" in page and "Click to enter the lab" in page
    assert "js/lab.js" in page and "css/lab.css" in page
    assert '<script src="/static/js/lab.js' not in page  # loaded only when opened
    assert client.get("/static/js/lab.js").status_code == 200
    assert client.get("/static/css/lab.css").status_code == 200


def test_recon_flags_are_hidden_in_public_read_only_places(client):
    from app.main.recon import FLAG_404, FLAG_HEADER, FLAG_ROBOTS, FLAG_SECURITY

    home = client.get("/")
    assert home.headers["X-Gamkers-Recon"] == FLAG_HEADER
    assert "<!--" in home.get_data(as_text=True) and "GMK{v13w_s0urc3_4lw4ys}" in home.get_data(as_text=True)

    robots = client.get("/robots.txt")
    assert robots.status_code == 200 and robots.mimetype == "text/plain"
    assert FLAG_ROBOTS in robots.get_data(as_text=True) and "Disallow: /settings/" in robots.get_data(as_text=True)

    security = client.get("/.well-known/security.txt")
    assert security.status_code == 200 and "Contact: mailto:" in security.get_data(as_text=True)
    assert FLAG_SECURITY in security.get_data(as_text=True) and "Out of scope" in security.get_data(as_text=True)

    lost = client.get("/admin-secret")
    assert lost.status_code == 404 and FLAG_404 in lost.get_data(as_text=True)
    # Whatever is typed in the URL is escaped on the 404 page
    evil = client.get("/<script>alert(1)</script>").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in evil

    assert "GMK{c0ns0l3_wh1sp3rs}" in client.get("/static/js/landing.js").get_data(as_text=True)
