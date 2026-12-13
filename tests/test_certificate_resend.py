"""Resending a certificate email from the batch page."""

import pytest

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
