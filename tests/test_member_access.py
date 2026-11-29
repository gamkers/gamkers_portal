"""Per-member roles, permissions and password links on the Team & access page."""

import re

import pytest

from app.auth.models import PasswordReset, User, UserPermission
from app.extensions import db

OWNER_EMAIL = "owner@example.com"
PASSWORD = "safe-test-password-2026"


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.organization.routes.send_email",
        lambda recipient, subject, body, organization=None, **kw: sent.append(
            {"to": recipient, "subject": subject, "body": body}
        ) or True,
    )
    return sent


def _owner(client):
    result = client.application.test_cli_runner().invoke(
        args=["create-admin", "--name", "Owner", "--email", OWNER_EMAIL],
        input=f"{PASSWORD}\n{PASSWORD}\n",
    )
    assert result.exit_code == 0, result.output
    owner = User.query.filter_by(email=OWNER_EMAIL).one()
    client.post("/login", data={"email": OWNER_EMAIL, "password": PASSWORD})
    return owner


def _member(owner, email, role="contributor", name=None):
    user = User(organization_id=owner.organization_id, name=name or email.split("@")[0].title(),
                email=email, role=role)
    user.set_password(PASSWORD)
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, email, password=PASSWORD):
    client.post("/logout")
    return client.post("/login", data={"email": email, "password": password})


def test_owner_assigns_admin_developer_and_contributor_roles(client, outbox):
    owner = _owner(client)
    sam = _member(owner, "sam@example.com")
    for role in ("developer", "admin", "contributor"):
        client.post(f"/settings/team/{sam.id}/role", data={"role": role})
        db.session.expire_all()
        assert db.session.get(User, sam.id).role == role

    page = client.get("/settings/team").get_data(as_text=True)
    assert "Owner · full access" in page
    assert '<option value="admin"' in page  # the owner can appoint admins

    # Nobody can change their own role or the owner's
    client.post(f"/settings/team/{owner.id}/role", data={"role": "developer"})
    db.session.expire_all()
    assert db.session.get(User, owner.id).is_owner


def test_appointed_admins_manage_the_team_but_cannot_grant_or_remove_admin(client, outbox):
    owner = _owner(client)
    co_admin = _member(owner, "coadmin@example.com", role="admin")
    other_admin = _member(owner, "other@example.com", role="admin")
    dev = _member(owner, "dev@example.com", role="developer")
    _login(client, "coadmin@example.com")

    assert client.get("/settings/team").status_code == 200  # full access, incl. team page
    assert '<option value="admin"' not in client.get("/settings/team").get_data(as_text=True)

    client.post(f"/settings/team/{dev.id}/role", data={"role": "admin"})
    client.post(f"/settings/team/{other_admin.id}/role", data={"role": "contributor"})
    client.post(f"/settings/team/{owner.id}/role", data={"role": "contributor"})
    db.session.expire_all()
    assert db.session.get(User, dev.id).role == "developer"
    assert db.session.get(User, other_admin.id).role == "admin"
    assert db.session.get(User, owner.id).is_owner

    # They can still move non-admins between the other roles
    client.post(f"/settings/team/{dev.id}/role", data={"role": "contributor"})
    db.session.expire_all()
    assert db.session.get(User, dev.id).role == "contributor"
    assert co_admin.has_permission("permissions.manage")


def test_per_member_permissions_adjust_the_role_and_are_enforced(client, outbox):
    owner = _owner(client)
    pat = _member(owner, "pat@example.com", role="contributor", name="Pat")
    assert not pat.has_permission("certificates.manage") and pat.has_permission("responses.view")

    # Grant certificates, remove responses.view, try to sneak in team management
    client.post(f"/settings/team/{pat.id}/permissions",
                data={"permission": ["forms.manage", "certificates.manage", "team.manage"]})
    db.session.expire_all()
    pat = db.session.get(User, pat.id)
    assert pat.has_permission("certificates.manage")
    assert not pat.has_permission("responses.view")
    assert not pat.has_permission("team.manage")  # admin-only whatever is posted
    stored = {item.permission: item.enabled for item in UserPermission.query.filter_by(user_id=pat.id)}
    assert stored == {"certificates.manage": True, "responses.view": False}  # only differences

    page = client.get("/settings/team").get_data(as_text=True)
    assert "2 custom" in page and ">added<" in page and ">removed<" in page

    # Pat signs in and the access follows the adjusted permissions
    _login(client, "pat@example.com")
    assert client.get("/certificates/").status_code == 200
    assert client.get("/analytics").status_code == 302  # responses.view removed
    assert client.get("/settings/team").status_code == 302

    _login(client, OWNER_EMAIL)
    client.post(f"/settings/team/{pat.id}/permissions", data={"action": "reset"})
    assert UserPermission.query.filter_by(user_id=pat.id).count() == 0

    # Changing role clears adjustments made against the old role
    client.post(f"/settings/team/{pat.id}/permissions", data={"permission": ["bulk_mail.send"]})
    client.post(f"/settings/team/{pat.id}/role", data={"role": "developer"})
    assert UserPermission.query.filter_by(user_id=pat.id).count() == 0


def test_password_link_lets_a_member_set_a_password_and_sign_in(client, outbox):
    owner = _owner(client)
    lee = _member(owner, "lee@example.com", role="developer", name="Lee")
    response = client.post(f"/settings/team/{lee.id}/password-link", follow_redirects=True)
    assert b"Password link sent to lee@example.com" in response.data
    mail = outbox[-1]
    assert mail["to"] == "lee@example.com" and "Set your GAMKERS PORTAL password" in mail["subject"]
    link = re.search(r"https://forms\.example(/reset-password/\S+)", mail["body"]).group(1)

    # A second link replaces the first
    client.post(f"/settings/team/{lee.id}/password-link")
    newer = re.search(r"https://forms\.example(/reset-password/\S+)", outbox[-1]["body"]).group(1)
    assert PasswordReset.query.filter_by(user_id=lee.id, used_at=None).count() == 1

    client.post("/logout")
    stale = client.get(link)  # the first link was replaced, so it no longer works
    assert stale.status_code == 302 and "/forgot-password" in stale.headers["Location"]
    assert client.get(newer).status_code == 200
    done = client.post(newer, data={"password": "brand-new-password-2026"})
    assert done.status_code == 302 and "/login" in done.headers["Location"]
    assert client.get(newer).status_code == 302  # single use

    # Lee signs in with the new password and sees only what a Developer may
    _login(client, "lee@example.com", "brand-new-password-2026")
    assert client.get("/dashboard").status_code == 200
    assert client.get("/certificates/").status_code == 200  # developers manage certificates
    assert client.get("/settings/team").status_code == 302  # but not the team

    # Non-owners can't reset the owner's password
    db.session.expire_all()
    _member(owner, "admin2@example.com", role="admin")
    _login(client, "admin2@example.com")
    client.post(f"/settings/team/{owner.id}/password-link")
    assert all(m["to"] != OWNER_EMAIL for m in outbox)


def test_unlinked_profile_gets_portal_access_with_a_role(client, outbox, monkeypatch):
    from app.team_profiles.services import create_profile

    owner = _owner(client)
    profile = create_profile(owner.organization_id, "akash@example.com", owner.id, "Akash M", "CEO")
    page = client.get("/settings/team").get_data(as_text=True)
    assert "Give portal access" in page and profile.team_id in page

    client.post("/settings/team", data={"email": "akash@example.com", "role": "developer"})
    invite_mail = outbox[-1]
    assert invite_mail["to"] == "akash@example.com" and profile.team_id in invite_mail["subject"]
    assert "Developer" in invite_mail["body"]
