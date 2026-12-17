"""Partner logos on certificates, and reissuing certificates after they change."""

import io
import os
from pathlib import Path

import pytest
from PIL import Image

from app.certificates.generator import adapt_logo_for_dark
from app.certificates.models import CertificateRecord
from app.certificates.services import batch_partners, create_certificate_batch
from app.extensions import db
from app.models import User

SEND = "app.certificates.services.send_email"


def _png(color=(200, 30, 30), size=(60, 30)):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "PNG")
    buffer.seek(0)
    return buffer


@pytest.fixture
def mail(monkeypatch):
    sent = []
    monkeypatch.setattr(SEND, lambda to, subject, body, *a, **k: sent.append((to, subject, body)) or True)
    return sent


@pytest.fixture
def batch(app, client, mail):
    email, password = "logo-admin@example.com", "safe-test-password-2026"
    result = app.test_cli_runner().invoke(
        args=["create-admin", "--name", "Admin", "--email", email],
        input=f"{password}\n{password}\n",
    )
    assert result.exit_code == 0, result.output
    client.post("/login", data={"email": email, "password": password})
    user = User.query.filter_by(email=email).one()
    created = create_certificate_batch(
        organization_id=user.organization_id,
        creator_id=user.id,
        title="Meetup",
        description="For {name}.",
        records=[
            {"name": "Asha", "college_name": "College", "email": "asha@example.com"},
            {"name": "Ben", "college_name": "College", "email": None},
        ],
    )
    for certificate in created.certificates:
        certificate.notification_status = "sent" if certificate.recipient_email else "skipped"
    db.session.commit()
    return created


def _pdf(app, certificate):
    return Path(app.config["CERTIFICATE_STORAGE_PATH"]) / certificate.pdf_path


def _save_logos(client, batch):
    return client.post(
        f"/certificates/batches/{batch.id}/logos",
        data={
            "header_logo_1": (_png(), "dcg.png"),
            "header_caption_1": "A DEF CON Group",
            "header_name_1": "DCG COIMBATORE",
            "section_label_1": "Event sponsors",
            "section_logos_1": [(_png((0, 0, 0)), "02-b.png"), (_png((0, 0, 255)), "01-a.png")],
            "section_label_2": "Community partners",
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )


def test_logos_are_saved_in_groups_and_ordered_by_file_name(client, batch):
    assert "Logos saved" in _save_logos(client, batch).get_data(as_text=True)
    partners, updated_at = batch_partners(batch)
    assert updated_at is not None
    assert [(p["caption"], p["name"]) for p in partners["header"]] == [("A DEF CON Group", "DCG COIMBATORE")]
    assert [s["label"] for s in partners["sections"]] == ["Event sponsors"]  # empty groups are left out
    first, second = (Image.open(path).convert("RGBA") for path in partners["sections"][0]["paths"])
    assert first.getpixel((5, 5))[2] > first.getpixel((5, 5))[0]  # 01-a.png (blue) comes first
    preview = client.get(f"/certificates/batches/{batch.id}/preview.pdf")
    assert preview.status_code == 200 and preview.data.startswith(b"%PDF")


def test_reissue_redraws_in_place_and_says_it_replaces_the_old_one(app, client, batch, mail):
    certificate = batch.certificates[0]
    number, token, issued = certificate.certificate_number, certificate.public_token, certificate.created_at
    pdf = _pdf(app, certificate)
    old_bytes = pdf.read_bytes()
    os.utime(pdf, (1, 1))  # made long before the logos change
    _save_logos(client, batch)

    page = client.post(f"/certificates/batches/{batch.id}/reissue", follow_redirects=True).get_data(as_text=True)
    assert "1 email waiting to be sent" in page
    client.post(f"/certificates/batches/{batch.id}/send-queued")

    db.session.expire_all()
    certificate = db.session.get(CertificateRecord, certificate.id)
    assert (certificate.certificate_number, certificate.public_token, certificate.created_at) == (number, token, issued)
    assert certificate.notification_status == "sent"
    assert pdf.read_bytes() != old_bytes and len(pdf.read_bytes()) > len(old_bytes)
    (to, subject, body), = mail
    assert to == "asha@example.com" and subject == "Updated certificate: Meetup"
    assert "use it instead of the earlier one" in body and number in body


def test_opening_an_old_certificate_gets_the_new_version(app, client, batch):
    certificate = batch.certificates[1]  # no email, so it is never reissued by mail
    pdf = _pdf(app, certificate)
    os.utime(pdf, (1, 1))
    old_bytes = pdf.read_bytes()
    _save_logos(client, batch)
    response = app.test_client().get(f"/certificates/public/{certificate.public_token}/pdf")
    assert response.status_code == 200 and response.data != old_bytes


def test_certificates_made_after_the_logos_get_the_normal_email(client, batch, mail):
    _save_logos(client, batch)
    from app.certificates.services import add_to_certificate_batch

    add_to_certificate_batch(batch, [{"name": "Cara", "college_name": "College", "email": "cara@example.com"}])
    client.post(f"/certificates/batches/{batch.id}/send-queued")
    (to, subject, _), = mail
    assert to == "cara@example.com" and subject == "Your certificate is ready: Meetup"


def test_bad_logo_files_are_rejected(client, batch):
    response = client.post(
        f"/certificates/batches/{batch.id}/logos",
        data={"section_logos_1": [(io.BytesIO(b"<svg/>"), "logo.png")]},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert "not a PNG or JPG image" in response.get_data(as_text=True)
    assert batch_partners(batch) == ({}, None)


def test_logos_are_adapted_for_the_dark_certificate():
    badge = Image.new("RGB", (40, 40), (255, 255, 255))  # white page
    for x in range(10, 30):
        for y in range(10, 30):
            badge.putpixel((x, y), (20, 30, 80))  # navy ring
    for x in range(15, 25):
        for y in range(15, 25):
            badge.putpixel((x, y), (255, 255, 255))  # white inside the badge
    adapted = adapt_logo_for_dark(badge)
    assert adapted.getpixel((2, 2))[3] == 0  # outer white removed
    assert adapted.getpixel((20, 20)) == (255, 255, 255, 255)  # inner white kept
    assert min(adapted.getpixel((12, 12))[:3]) > 150  # dark ink lightened


def test_regenerate_buttons_redraw_without_emailing(app, client, batch, mail):
    first, second = batch.certificates
    for certificate in (first, second):
        os.utime(_pdf(app, certificate), (1, 1))
    page = client.post(
        f"/certificates/batches/{batch.id}/certificates/{first.id}/regenerate", follow_redirects=True
    ).get_data(as_text=True)
    assert "Regenerated the certificate for Asha" in page
    assert os.path.getmtime(_pdf(app, first)) > 1 and os.path.getmtime(_pdf(app, second)) == 1

    page = client.post(f"/certificates/batches/{batch.id}/regenerate", follow_redirects=True).get_data(as_text=True)
    assert "Regenerated 2 certificates." in page
    assert os.path.getmtime(_pdf(app, second)) > 1
    assert mail == []
    db.session.expire_all()
    assert [c.notification_status for c in batch.certificates] == ["sent", "skipped"]


def test_regenerating_one_always_redraws_even_if_the_file_looks_newer(app, client, batch):
    # A file timestamp ahead of the app's clock (or a PDF drawn moments ago by
    # older code) used to make Regenerate skip the redraw yet report success.
    import time

    certificate = batch.certificates[0]
    pdf = _pdf(app, certificate)
    pdf.write_bytes(b"old design")
    future = time.time() + 3600
    os.utime(pdf, (future, future))
    page = client.post(
        f"/certificates/batches/{batch.id}/certificates/{certificate.id}/regenerate",
        follow_redirects=True,
    ).get_data(as_text=True)
    assert "Regenerated the certificate for Asha" in page
    assert pdf.read_bytes().startswith(b"%PDF")
    assert os.path.getmtime(pdf) < future


def test_certificate_pdfs_are_never_cached(app, client, batch):
    certificate = batch.certificates[0]
    page = client.get(f"/certificates/public/{certificate.public_token}").get_data(as_text=True)
    version = int(certificate.pdf_expires_at.timestamp())
    assert f"/pdf?v={version}" in page and f"/download?v={version}" in page
    for kind in ("pdf", "download"):
        response = client.get(f"/certificates/public/{certificate.public_token}/{kind}")
        assert response.status_code == 200
        assert "no-store" in response.headers["Cache-Control"]
    preview = client.get(f"/certificates/batches/{batch.id}/preview.pdf")
    assert "no-store" in preview.headers["Cache-Control"]


def test_regenerate_all_continues_where_it_stopped(app, client, batch, monkeypatch):
    from app.certificates import services

    real = services.regenerate_pdfs
    monkeypatch.setattr(
        "app.certificates.routes.regenerate_pdfs",
        lambda batch, started_at: real(batch, started_at, time_budget=-1),
    )
    for certificate in batch.certificates:
        os.utime(_pdf(app, certificate), (1, 1))
    page = client.post(f"/certificates/batches/{batch.id}/regenerate", follow_redirects=True).get_data(as_text=True)
    assert "Regenerated 0 certificates. 2 left" in page and "Continue regenerating" in page
    monkeypatch.setattr("app.certificates.routes.regenerate_pdfs", real)
    started = page.split('name="started_at" value="')[1].split('"')[0]
    page = client.post(
        f"/certificates/batches/{batch.id}/regenerate", data={"started_at": started}, follow_redirects=True
    ).get_data(as_text=True)
    assert "Regenerated 2 certificates." in page and "Continue regenerating" not in page


def test_regenerate_is_not_on_the_public_certificate_page(client, batch):
    certificate = batch.certificates[0]
    page = client.get(f"/certificates/public/{certificate.public_token}").get_data(as_text=True)
    assert "Regenerate" not in page and "Resend" not in page


def test_editing_the_text_updates_every_certificate(app, client, batch, mail):
    certificate = batch.certificates[0]
    os.utime(_pdf(app, certificate), (1, 1))
    page = client.post(
        f"/certificates/batches/{batch.id}/text",
        data={"title": "Meetup 2026", "description": "With hands-on hardware hacking experience, {name}."},
        follow_redirects=True,
    ).get_data(as_text=True)
    assert "Certificate text saved" in page
    db.session.expire_all()
    assert batch.title == "Meetup 2026" and "hands-on hardware hacking" in batch.description
    client.post(f"/certificates/batches/{batch.id}/certificates/{certificate.id}/resend")
    assert os.path.getmtime(_pdf(app, certificate)) > 1
    (_, subject, _), = mail
    assert subject == "Updated certificate: Meetup 2026"
