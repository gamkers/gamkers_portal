"""Resending a certificate email from the batch page."""

import pytest
from flask import g

from app.certificates.models import CertificateRecord
from app.certificates.services import create_certificate_batch
from app.extensions import db
from app.models import User

SEND = "app.certificates.services.send_email"


def _boom(*args, **kwargs):
    raise RuntimeError("smtp down")


def _admin(app, client, email):
    result = app.test_cli_runner().invoke(
        args=["create-admin", "--name", "Admin", "--email", email],
        input="safe-test-password-2026\nsafe-test-password-2026\n",
    )
    assert result.exit_code == 0, result.output
    client.post("/login", data={"email": email, "password": "safe-test-password-2026"})
    return User.query.filter_by(email=email).one()


@pytest.fixture
def batch(app, client, monkeypatch):
    monkeypatch.setattr(SEND, _boom)
    user = _admin(app, client, "resend-admin@example.com")
    return create_certificate_batch(
        organization_id=user.organization_id,
        creator_id=user.id,
        title="Resend Test",
        description="Awarded to {name} of {college_name}.",
        records=[
            {"name": "Has Email", "college_name": "College", "email": "person@example.com"},
            {"name": "No Email", "college_name": "College", "email": None},
        ],
    )


def _url(batch, certificate):
    return f"/certificates/batches/{batch.id}/certificates/{certificate.id}/resend"


def test_failed_email_can_be_resent(client, batch, monkeypatch):
    certificate, without_email = batch.certificates
    assert certificate.notification_status == "failed"
    page = client.get(f"/certificates/batches/{batch.id}").get_data(as_text=True)
    assert _url(batch, certificate) in page
    assert _url(batch, without_email) not in page

    sent_to = []
    monkeypatch.setattr(SEND, lambda to, *a, **k: sent_to.append(to) or True)
    response = client.post(_url(batch, certificate), follow_redirects=True)
    assert "Certificate email sent to person@example.com" in response.get_data(as_text=True)
    assert sent_to == ["person@example.com"]
    assert db.session.get(CertificateRecord, certificate.id).notification_status == "sent"


def test_resend_that_fails_again_says_so(client, batch):
    certificate = batch.certificates[0]
    response = client.post(_url(batch, certificate), follow_redirects=True)
    assert "could not be sent" in response.get_data(as_text=True)
    assert db.session.get(CertificateRecord, certificate.id).notification_status == "failed"


def test_resend_needs_login_and_the_right_batch(app, client, batch):
    certificate = batch.certificates[0]
    assert client.post(f"/certificates/batches/{batch.id + 1}/certificates/{certificate.id}/resend").status_code == 404
    client.post("/logout")
    response = app.test_client().post(_url(batch, certificate))
    assert response.status_code in (302, 401)


@pytest.fixture
def jobs(monkeypatch):
    """Hold background sends so a test can run them after the request has ended."""
    held = []

    class HeldThread:
        def __init__(self, target, **kwargs):
            self.target = target

        def start(self):
            held.append(self.target)

    monkeypatch.setattr("app.certificates.services.threading.Thread", HeldThread)
    return held


def _statuses(batch_id):
    db.session.expire_all()
    rows = CertificateRecord.query.filter_by(batch_id=batch_id).order_by(CertificateRecord.id)
    return [row.notification_status for row in rows]


def test_retry_all_failed_sends_each_unsent_email_once(client, batch, jobs, monkeypatch):
    batch_id, token = batch.id, batch.certificates[0].public_token
    url = f"/certificates/batches/{batch_id}/retry-failed"
    page = client.get(f"/certificates/batches/{batch_id}").get_data(as_text=True)
    assert "Retry all failed (1)" in page

    sent = []
    monkeypatch.setattr(SEND, lambda to, subject, body, *a, **k: sent.append((to, body)) or True)
    page = client.post(url, follow_redirects=True).get_data(as_text=True)
    assert "Sending 1 certificate email." in page
    assert "Retry all failed" not in page
    assert _statuses(batch_id) == ["queued", "skipped"]
    # A second press while the first is still sending queues nothing.
    assert "no failed emails" in client.post(url, follow_redirects=True).get_data(as_text=True)
    assert len(jobs) == 1

    jobs[0]()
    assert [to for to, _ in sent] == ["person@example.com"]
    assert f"https://forms.example/certificates/public/{token}" in sent[0][1]
    assert _statuses(batch_id) == ["sent", "skipped"]


def test_retry_all_that_fails_can_be_retried_again(client, batch, jobs):
    batch_id = batch.id
    client.post(f"/certificates/batches/{batch_id}/retry-failed")
    jobs[0]()
    assert _statuses(batch_id) == ["failed", "skipped"]
    page = client.get(f"/certificates/batches/{batch_id}").get_data(as_text=True)
    assert "Retry all failed (1)" in page


def test_retry_all_is_limited_to_own_batches(app, client, batch, jobs):
    assert client.post(f"/certificates/batches/{batch.id + 1}/retry-failed").status_code == 404
    g.pop("_login_user", None)  # the fixture's app context caches the signed-in user
    assert app.test_client().post(f"/certificates/batches/{batch.id}/retry-failed").status_code in (302, 401)
    assert jobs == []
