"""Regression coverage for certificate access after removing session authorization."""

from app.certificates.services import create_certificate_batch
from app.models import User


def test_certificate_verification_does_not_use_session_scoped_access(
    app, client, tmp_path, monkeypatch
):
    app.config["CERTIFICATE_STORAGE_PATH"] = str(tmp_path / "private-certs")
    monkeypatch.setattr(
        "app.certificates.services.send_email", lambda *args, **kwargs: True
    )

    result = client.application.test_cli_runner().invoke(
        args=[
            "create-admin",
            "--name",
            "Issue 11 Test Admin",
            "--email",
            "issue11-admin@example.com",
        ],
        input="safe-test-password-2026\nsafe-test-password-2026\n",
    )
    assert result.exit_code == 0, result.output
    login = client.post(
        "/login",
        data={
            "email": "issue11-admin@example.com",
            "password": "safe-test-password-2026",
        },
        follow_redirects=True,
    )
    assert login.status_code == 200

    user = User.query.filter_by(email="issue11-admin@example.com").one()
    batch = create_certificate_batch(
        organization_id=user.organization_id,
        creator_id=user.id,
        title="Issue 11 Regression Certificate",
        description="Awarded to {name} of {college_name}.",
        records=[
            {
                "name": "Session Test Recipient",
                "college_name": "Test Institution",
                "email": "recipient@example.com",
            }
        ],
    )
    certificate = batch.certificates[0]

    # Public verification is explicitly authorized by the unguessable token,
    # not by a certificate-number entry stored in a browser session.
    visitor = app.test_client()
    verified = visitor.get(
        f"/certificates/verify?token={certificate.public_token}"
    )
    assert verified.status_code == 200
    assert b"AUTHENTIC CERTIFICATE" in verified.data
    assert certificate.recipient_name.encode() in verified.data

    with visitor.session_transaction() as session:
        assert "verified_certificates" not in session
        assert not any(key.startswith("verified_cert_") for key in session)

    # The old session-authorized endpoints must stay removed.
    assert (
        visitor.get(
            f"/certificates/verify/preview/{certificate.certificate_number}"
        ).status_code
        == 404
    )
    assert (
        visitor.get(
            f"/certificates/verify/download/{certificate.certificate_number}"
        ).status_code
        == 404
    )

    # A separate browser session can verify only when it has the public token.
    second_visitor = app.test_client()
    second_verified = second_visitor.get(
        f"/certificates/verify?token={certificate.public_token}"
    )
    assert second_verified.status_code == 200
    assert b"AUTHENTIC CERTIFICATE" in second_verified.data


def test_certificate_numbers_are_random(app, client, monkeypatch):
    import re

    from app.certificates.generator import generate_certificate_number

    number = generate_certificate_number()
    assert re.fullmatch(r"CERT-\d{4}-[A-Z0-9]{8}", number)
    assert generate_certificate_number() != number

    # An unknown certificate ID is not found.
    response = client.get(f"/certificates/verify?id={number}")
    assert response.status_code == 200
    assert b"AUTHENTIC CERTIFICATE" not in response.data
    assert b"No matching certificate" in response.data


def _issue_certificate(app, tmp_path, monkeypatch):
    app.config["CERTIFICATE_STORAGE_PATH"] = str(tmp_path / "private-certs")
    monkeypatch.setattr(
        "app.certificates.services.send_email", lambda *args, **kwargs: True
    )
    result = app.test_cli_runner().invoke(
        args=["create-admin", "--name", "Verify Admin", "--email", "verify-admin@example.com"],
        input="safe-test-password-2026\nsafe-test-password-2026\n",
    )
    assert result.exit_code == 0, result.output
    user = User.query.filter_by(email="verify-admin@example.com").one()
    batch = create_certificate_batch(
        organization_id=user.organization_id,
        creator_id=user.id,
        title="Certificate ID Verification",
        description="Awarded to {name} of {college_name}.",
        records=[
            {
                "name": "Number Lookup Recipient",
                "college_name": "Test Institution",
                "email": "recipient@example.com",
            }
        ],
    )
    return batch.certificates[0]


def test_certificate_verifies_by_certificate_id(app, tmp_path, monkeypatch):
    certificate = _issue_certificate(app, tmp_path, monkeypatch)
    number = certificate.certificate_number
    visitor = app.test_client()

    # The form field, lower-case/padded input, and the older ?number= links all work.
    for query in (f"id={number}", f"id=+{number.lower()}+", f"number={number}"):
        response = visitor.get(f"/certificates/verify?{query}")
        assert response.status_code == 200, query
        assert b"AUTHENTIC CERTIFICATE" in response.data, query
        assert b"Number Lookup Recipient" in response.data, query

    # The secure code still works, both from the form and from emailed ?token= links.
    for query in (f"id={certificate.public_token}", f"token={certificate.public_token}"):
        response = visitor.get(f"/certificates/verify?{query}")
        assert b"AUTHENTIC CERTIFICATE" in response.data, query


def test_sequential_certificate_numbers_still_need_the_secure_code(app, tmp_path, monkeypatch):
    from app.extensions import db

    certificate = _issue_certificate(app, tmp_path, monkeypatch)
    certificate.certificate_number = "CERT-2026-000001"
    db.session.commit()
    visitor = app.test_client()

    # Old sequential numbers are guessable, so they are not a lookup key.
    response = visitor.get("/certificates/verify?id=CERT-2026-000001")
    assert b"AUTHENTIC CERTIFICATE" not in response.data
    assert b"No matching certificate" in response.data

    response = visitor.get(f"/certificates/verify?id={certificate.public_token}")
    assert b"AUTHENTIC CERTIFICATE" in response.data
