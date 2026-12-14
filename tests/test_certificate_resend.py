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
    created = create_certificate_batch(
        organization_id=user.organization_id,
        creator_id=user.id,
        title="Resend Test",
        description="Awarded to {name} of {college_name}.",
        records=[
            {"name": "Has Email", "college_name": "College", "email": "person@example.com"},
            {"name": "No Email", "college_name": "College", "email": None},
        ],
    )
    created.certificates[0].notification_status = "failed"
    db.session.commit()
    return created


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
    assert "could not be sent: smtp down" in response.get_data(as_text=True)
    assert db.session.get(CertificateRecord, certificate.id).notification_status == "failed"


def test_resend_needs_login_and_the_right_batch(app, client, batch):
    certificate = batch.certificates[0]
    assert client.post(f"/certificates/batches/{batch.id + 1}/certificates/{certificate.id}/resend").status_code == 404
    client.post("/logout")
    response = app.test_client().post(_url(batch, certificate))
    assert response.status_code in (302, 401)


def _statuses(batch_id):
    db.session.expire_all()
    rows = CertificateRecord.query.filter_by(batch_id=batch_id).order_by(CertificateRecord.id)
    return [row.notification_status for row in rows]


def _send(client, batch_id):
    response = client.post(
        f"/certificates/batches/{batch_id}/send-queued", headers={"Accept": "application/json"}
    )
    assert response.status_code == 200
    return response.get_json()["remaining"]


def test_retry_all_failed_sends_each_unsent_email_once(client, batch, monkeypatch):
    batch_id, token = batch.id, batch.certificates[0].public_token
    page = client.get(f"/certificates/batches/{batch_id}").get_data(as_text=True)
    assert '<span data-count="failed">1</span>' in page and "data-send-queued" not in page

    sent = []
    monkeypatch.setattr(SEND, lambda to, subject, body, *a, **k: sent.append((to, body)) or True)
    page = client.post(
        f"/certificates/batches/{batch_id}/retry-failed", follow_redirects=True
    ).get_data(as_text=True)
    # The page that drives the sending also recovers emails an interruption left queued.
    assert "1 email waiting to be sent" in page and "data-send-queued" in page
    assert _statuses(batch_id) == ["queued", "skipped"]

    assert _send(client, batch_id) == 0
    assert _send(client, batch_id) == 0
    assert [to for to, _ in sent] == ["person@example.com"]
    assert f"https://forms.example/certificates/public/{token}" in sent[0][1]
    assert _statuses(batch_id) == ["sent", "skipped"]


def test_retry_all_that_fails_stops_and_can_be_retried_again(client, batch):
    batch_id = batch.id
    client.post(f"/certificates/batches/{batch_id}/retry-failed")
    assert _send(client, batch_id) == 0  # tried once, not looped forever
    assert _statuses(batch_id) == ["failed", "skipped"]
    page = client.get(f"/certificates/batches/{batch_id}").get_data(as_text=True)
    assert '<span data-count="failed">1</span>' in page


def test_each_request_sends_one_email_and_reports_the_reason_for_a_failure(client, batch, monkeypatch):
    batch_id = batch.id
    batch.certificates[1].recipient_email = "second@example.com"
    for certificate in batch.certificates:
        certificate.notification_status = "queued"
    db.session.commit()
    url = f"/certificates/batches/{batch_id}/send-queued"
    page = client.get(f"/certificates/batches/{batch_id}").get_data(as_text=True)
    assert 'data-delay="5"' in page

    first = client.post(url, headers={"Accept": "application/json"}).get_json()
    assert (first["status"], first["error"], first["remaining"]) == ("failed", "smtp down", 1)
    assert first["csrf_token"]
    monkeypatch.setattr(SEND, lambda *a, **k: True)
    second = client.post(url, headers={"Accept": "application/json"}).get_json()
    assert (second["status"], second["error"], second["remaining"]) == ("sent", None, 0)
    assert _statuses(batch_id) == ["failed", "sent"]


def test_selected_people_are_emailed_again(client, batch, monkeypatch):
    batch_id = batch.id
    first, without_email = batch.certificates
    first.notification_status = "sent"  # someone who says it never arrived
    db.session.commit()
    ids = [first.id, without_email.id, 9999]
    url = f"/certificates/batches/{batch_id}/resend-selected"
    page = client.get(f"/certificates/batches/{batch_id}").get_data(as_text=True)
    assert page.count('name="certificate_ids"') == 1  # nobody without an email can be ticked

    page = client.post(url, data={"certificate_ids": ids}, follow_redirects=True).get_data(as_text=True)
    assert "1 email waiting to be sent" in page
    assert _statuses(batch_id) == ["queued", "skipped"]
    sent = []
    monkeypatch.setattr(SEND, lambda to, *a, **k: sent.append(to) or True)
    assert _send(client, batch_id) == 0
    assert sent == ["person@example.com"]

    page = client.post(url, follow_redirects=True).get_data(as_text=True)
    assert "Select at least one person" in page


def test_new_certificates_queue_their_emails(app, client, monkeypatch):
    sent = []
    monkeypatch.setattr(SEND, lambda to, *a, **k: sent.append(to) or True)
    user = _admin(app, client, "queue-admin@example.com")
    batch = create_certificate_batch(
        organization_id=user.organization_id,
        creator_id=user.id,
        title="Queue Test",
        description="Awarded to {name}.",
        records=[
            {"name": "A", "college_name": "College", "email": "a@example.com"},
            {"name": "B", "college_name": "College", "email": "not-an-email"},
        ],
    )
    assert sent == []
    assert _statuses(batch.id) == ["queued", "skipped"]


def test_bulk_sending_is_limited_to_own_batches(app, client, batch):
    for action in ("retry-failed", "resend-selected", "send-queued"):
        assert client.post(f"/certificates/batches/{batch.id + 1}/{action}").status_code == 404
    g.pop("_login_user", None)  # the fixture's app context caches the signed-in user
    for action in ("retry-failed", "resend-selected", "send-queued"):
        url = f"/certificates/batches/{batch.id}/{action}"
        assert app.test_client().post(url).status_code in (302, 401)
    assert _statuses(batch.id) == ["failed", "skipped"]
