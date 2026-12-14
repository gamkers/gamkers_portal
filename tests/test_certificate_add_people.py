"""Adding a second recipient file to an existing certificate batch."""

import io
from urllib.parse import urlparse

import pytest

from app.certificates.models import CertificateBatch, CertificateRecord, CertificateUpload
from app.certificates.services import create_certificate_batch, split_new_recipients
from app.extensions import db
from app.models import User

HEADER = "name,college_name,email\n"


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(
        "app.certificates.services.send_email", lambda to, *a, **k: out.append(to) or True
    )
    return out


@pytest.fixture
def batch_id(app, client, sent):
    email, password = "people-admin@example.com", "safe-test-password-2026"
    result = app.test_cli_runner().invoke(
        args=["create-admin", "--name", "Admin", "--email", email],
        input=f"{password}\n{password}\n",
    )
    assert result.exit_code == 0, result.output
    client.post("/login", data={"email": email, "password": password})
    user = User.query.filter_by(email=email).one()
    with app.test_request_context():
        batch = create_certificate_batch(
            organization_id=user.organization_id,
            creator_id=user.id,
            title="Workshop",
            description="Awarded to {name}.",
            records=[{"name": "First Person", "college_name": "College", "email": "first@example.com"}],
        )
        new_id = batch.id
        batch.certificates[0].notification_status = "sent"
        db.session.commit()
    sent.clear()
    return new_id


def _upload(client, batch_id, rows, filename="more.csv"):
    return client.post(
        f"/certificates/batches/{batch_id}/people",
        data={"recipient_file": (io.BytesIO((HEADER + rows).encode()), filename)},
        content_type="multipart/form-data",
    )


def test_second_file_adds_only_the_missing_people(client, batch_id, sent):
    original = CertificateRecord.query.one().certificate_number
    response = _upload(
        client,
        batch_id,
        "first  person,College,FIRST@example.com\nSecond Person,College,second@example.com\n"
        "Second Person,College,second@example.com\n",
    )
    preview_url = urlparse(response.headers["Location"]).path
    page = client.get(preview_url).get_data(as_text=True)
    assert "1 new person to add" in page and "2 already in this batch" in page
    assert sent == []  # nothing goes out until it is confirmed

    page = client.post(preview_url + "/generate", follow_redirects=True).get_data(as_text=True)
    assert "1 certificate added. 0 failed." in page
    assert "1 email waiting to be sent" in page
    client.post(f"/certificates/batches/{batch_id}/send-queued")
    client.post(f"/certificates/batches/{batch_id}/send-queued")
    assert sent == ["second@example.com"]
    db.session.expire_all()
    batch = db.session.get(CertificateBatch, batch_id)
    assert (batch.total_records, batch.generated_records, batch.failed_records) == (2, 2, 0)
    assert batch.status == "completed"
    assert CertificateBatch.query.count() == 1
    assert [c.recipient_name for c in batch.certificates] == ["First Person", "Second Person"]
    assert batch.certificates[0].certificate_number == original
    assert CertificateUpload.query.count() == 0
    # Submitting the same confirmation again issues nothing more.
    assert client.post(preview_url + "/generate").status_code == 404


def test_file_with_nobody_new_is_reported(client, batch_id, sent):
    response = _upload(client, batch_id, "First Person,College,first@example.com\n")
    page = client.get(response.headers["Location"], follow_redirects=True).get_data(as_text=True)
    assert "already has a certificate in this batch" in page
    assert CertificateUpload.query.count() == 0 and sent == []


def test_bad_file_returns_to_the_batch(client, batch_id):
    response = client.post(
        f"/certificates/batches/{batch_id}/people",
        data={"recipient_file": (io.BytesIO(b"hello"), "list.txt")},
        content_type="multipart/form-data",
    )
    assert urlparse(response.headers["Location"]).path == f"/certificates/batches/{batch_id}"


def test_other_batches_are_not_reachable(client, batch_id):
    assert _upload(client, batch_id + 1, "A,B,c@example.com\n").status_code == 404
    assert client.get(f"/certificates/batches/{batch_id}/people/999").status_code == 404


def test_who_counts_as_already_in_the_batch(batch_id):
    batch = db.session.get(CertificateBatch, batch_id)

    def is_new(name, college, email):
        return bool(split_new_recipients(batch, [{"name": name, "college_name": college, "email": email}])[0])

    assert not is_new("First Person", "Other College", "first@example.com")
    assert not is_new("First Person", "College", None)
    assert is_new("First Person", "College", "namesake@example.com")
    assert is_new("Someone Else", "College", "first@example.com")  # shared address
    batch.certificates[0].status = "failed"
    db.session.commit()
    assert is_new("First Person", "College", "first@example.com")
