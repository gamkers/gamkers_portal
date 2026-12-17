from html import escape
from pathlib import Path
import io
import json
import logging
import os
import shutil
from datetime import datetime, timedelta, timezone

import pandas as pd
from flask import current_app
from PIL import Image, UnidentifiedImageError

from app.certificates.generator import (
    adapt_logo_for_dark,
    generate_certificate_number,
    generate_pdf,
    generate_public_token,
)
from app.certificates.models import CertificateBatch, CertificateRecord
from app.extensions import db
from app.mail import send_email
from app.organization.models import Organization
from app.security import valid_email
from app.urls import absolute_app_url
from app.utils import utcnow

logger = logging.getLogger(__name__)

NAME_COLUMNS = {"name", "student_name", "recipient_name", "certificate_name"}
COLLEGE_COLUMNS = {
    "college_name",
    "college",
    "institution",
    "institution_name",
    "organisation",
    "organisation_name",
    "organization",
    "organization_name",
}
EMAIL_COLUMNS = {"email", "email_address", "recipient_email"}
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}
RETRYABLE_STATUSES = ("failed", "not_configured")


def _normalise_column(value):
    return str(value).strip().lower().replace("-", "_").replace(" ", "_")


def _find_column(columns, candidates):
    normalized = {_normalise_column(column): column for column in columns}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def read_recipients(file_or_path, filename):
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("Upload a CSV, XLSX or XLS recipient list.")
    try:
        if extension == ".csv":
            dataframe = pd.read_csv(file_or_path, nrows=current_app.config["CERTIFICATE_MAX_RECORDS"] + 1)
        else:
            dataframe = pd.read_excel(
                file_or_path, nrows=current_app.config["CERTIFICATE_MAX_RECORDS"] + 1
            )
    except Exception as error:
        raise ValueError("The uploaded recipient file could not be read.") from error
    if dataframe.empty:
        raise ValueError("The uploaded file contains no recipient records.")
    if len(dataframe) > current_app.config["CERTIFICATE_MAX_RECORDS"]:
        raise ValueError(
            f"Generate at most {current_app.config['CERTIFICATE_MAX_RECORDS']} certificates per batch."
        )
    name_column = _find_column(dataframe.columns, NAME_COLUMNS)
    college_column = _find_column(dataframe.columns, COLLEGE_COLUMNS)
    email_column = _find_column(dataframe.columns, EMAIL_COLUMNS)
    if name_column is None or college_column is None:
        raise ValueError(
            "The file must include a name column and a college_name or institution column."
        )

    records = []
    for row in dataframe.to_dict(orient="records"):
        name_value = row.get(name_column)
        college_value = row.get(college_column)
        email_value = row.get(email_column) if email_column else None
        name = "" if pd.isna(name_value) else str(name_value).strip()
        college = "" if pd.isna(college_value) else str(college_value).strip()
        email = (
            "" if email_value is None or pd.isna(email_value) else str(email_value).strip()
        )
        if name and college:
            if len(name) > 180 or len(college) > 180 or len(email) > 255:
                raise ValueError("Recipient names, institutions or email addresses are too long.")
            records.append(
                {
                    "name": name,
                    "college_name": college,
                    "email": email or None,
                }
            )
    if not records:
        raise ValueError("No rows contain both a recipient name and institution.")
    return records


def create_certificate_batch(
    *,
    organization_id,
    creator_id,
    title,
    description,
    records,
    source_form_id=None,
    source_filename=None,
):
    if not records or len(records) > current_app.config["CERTIFICATE_MAX_RECORDS"]:
        raise ValueError("The certificate batch has no recipients or exceeds the batch limit.")
    batch = CertificateBatch(
        organization_id=organization_id,
        creator_id=creator_id,
        source_form_id=source_form_id,
        title=title,
        description=description,
        source_filename=source_filename,
        total_records=len(records),
        status="processing",
    )
    db.session.add(batch)
    db.session.commit()
    _issue_certificates(batch, records)
    return batch


def _person_key(value):
    return " ".join((value or "").split()).casefold()


def split_new_recipients(batch, records):
    """Separate recipients not yet in a batch from those it already covers.

    Someone is already covered when the name matches and so does the email, or
    the institution when either entry has no email. Sharing only an email (a
    college office address) or only a name is not enough. People whose PDF
    failed to generate don't count, so uploading them again retries them.
    """
    existing = db.session.execute(
        db.select(
            CertificateRecord.recipient_name,
            CertificateRecord.college_name,
            CertificateRecord.recipient_email,
        ).where(
            CertificateRecord.batch_id == batch.id, CertificateRecord.status != "failed"
        )
    ).all()
    known = {}

    def remember(name, college, email):
        known.setdefault(_person_key(name), []).append((_person_key(college), _person_key(email)))

    for row in existing:
        remember(*row)
    new, skipped = [], []
    for item in records:
        college, email = _person_key(item["college_name"]), _person_key(item.get("email"))
        covered = any(
            email == known_email if email and known_email else college == known_college
            for known_college, known_email in known.get(_person_key(item["name"]), [])
        )
        if covered:
            skipped.append(item)
        else:
            new.append(item)
            remember(item["name"], item["college_name"], item.get("email"))
    return new, skipped


def add_to_certificate_batch(batch, records):
    """Issue certificates for more people under an existing batch's title and text."""
    if not records or len(records) > current_app.config["CERTIFICATE_MAX_RECORDS"]:
        raise ValueError("There are no new recipients, or the file exceeds the batch limit.")
    batch.total_records += len(records)
    batch.status = "processing"
    db.session.commit()
    return _issue_certificates(batch, records)


MAX_SECTION_LOGOS = 20
MAX_LOGO_BYTES = 3 * 1024 * 1024
HEADER_PARTNER_SLOTS = 2
LOGO_SECTION_SLOTS = 2


def _storage_root():
    return Path(current_app.config["CERTIFICATE_STORAGE_PATH"]).resolve()


def _logo_dir(batch):
    return _storage_root() / str(batch.organization_id) / str(batch.id) / "logos"


def batch_partners(batch):
    """The batch's partner logos for the certificate, and when they last changed.

    Returns ({"header": [{path, caption, name}], "sections": [{label, paths}]},
    updated_at), or ({}, None) when no logos were ever set.
    """
    folder = _logo_dir(batch)
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        return {}, None
    data = json.loads(manifest.read_text(encoding="utf-8"))
    header = [
        {**item, "path": folder / item["file"]}
        for item in data.get("header", [])
        if (folder / item["file"]).is_file()
    ]
    sections = [
        {"label": section["label"], "paths": [folder / name for name in section["files"] if (folder / name).is_file()]}
        for section in data.get("sections", [])
    ]
    return {"header": header, "sections": [s for s in sections if s["paths"]]}, datetime.fromisoformat(data["updated_at"])


def update_batch_text(batch, title, description):
    """Change the certificate title and wording for the whole batch.

    Marks the batch as changed, so every PDF is redrawn when next emailed,
    opened or regenerated, and emails say it replaces the earlier version.
    """
    title, description = " ".join(title.split()), description.strip()
    if not title or len(title) > 180 or not description or len(description) > 5000:
        raise ValueError("Enter a certificate title and a description under 5,000 characters.")
    batch.title, batch.description = title, description
    folder = _logo_dir(batch)
    manifest = folder / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {"header": [], "sections": []}
    data["updated_at"] = utcnow().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(data), encoding="utf-8")
    db.session.commit()


def _read_logo(upload):
    """Open an uploaded logo and return it re-encoded, so only real images are kept."""
    data = upload.read()
    if len(data) > MAX_LOGO_BYTES:
        raise ValueError(f"{upload.filename} is larger than 3 MB.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            converted = image.convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError(f"{upload.filename} is not a PNG or JPG image.") from error
    converted.thumbnail((800, 400))
    return adapt_logo_for_dark(converted)


def _clean_text(value, limit):
    return " ".join((value or "").split())[:limit]


def save_batch_partners(batch, header, sections):
    """Replace the batch's partner logos.

    header: [(upload, caption, name)] shown beside the GAMKERS logo.
    sections: [(label, [uploads])] shown as labelled groups above the footer;
    logos in a group are ordered by file name, so number them to set the order.
    Certificates already issued are redrawn when next emailed or opened.
    """
    manifest = {"header": [], "sections": [], "updated_at": utcnow().isoformat()}
    images = {}
    for index, (upload, caption, name) in enumerate(header, start=1):
        file = f"header-{index}.png"
        images[file] = _read_logo(upload)
        manifest["header"].append(
            {"file": file, "caption": _clean_text(caption, 60), "name": _clean_text(name, 80)}
        )
    for index, (label, uploads) in enumerate(sections, start=1):
        if len(uploads) > MAX_SECTION_LOGOS:
            raise ValueError(f"Add at most {MAX_SECTION_LOGOS} logos to a group.")
        files = []
        for number, upload in enumerate(sorted(uploads, key=lambda item: item.filename.lower()), start=1):
            file = f"section-{index}-{number:02d}.png"
            images[file] = _read_logo(upload)
            files.append(file)
        manifest["sections"].append({"label": _clean_text(label, 40) or "Partners", "files": files})
    folder = _logo_dir(batch)
    staging = folder.with_name("logos-new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    for file, image in images.items():
        image.save(staging / file, "PNG")
    (staging / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    shutil.rmtree(folder, ignore_errors=True)
    staging.rename(folder)
    return len(images)


def _verify_url(certificate):
    try:
        return absolute_app_url("certificates.verify_certificate", token=certificate.public_token)
    except RuntimeError:
        return None  # no canonical URL configured: the PDF shows the number instead


def _draw_certificate(certificate, batch, output_path, partners):
    generate_pdf(
        title=batch.title,
        description=batch.description,
        name=certificate.recipient_name,
        college_name=certificate.college_name,
        certificate_number=certificate.certificate_number,
        output_path=output_path,
        issue_date=certificate.created_at.strftime("%d %B %Y"),
        verify_url=_verify_url(certificate),
        partners=partners,
    )


def preview_certificate_pdf(batch, output_path):
    """Draw the batch's first certificate with its current logos, for checking."""
    certificate = CertificateRecord.query.filter_by(batch_id=batch.id, status="generated").order_by(
        CertificateRecord.id
    ).first()
    if certificate is None:
        raise ValueError("This batch has no certificates to preview.")
    partners, _ = batch_partners(batch)
    _draw_certificate(certificate, batch, output_path, partners)


def _pdf_file(certificate):
    root = _storage_root()
    pdf_path = (root / certificate.pdf_path).resolve()
    if root not in pdf_path.parents:
        raise RuntimeError("The certificate path escaped the private storage directory.")
    return pdf_path


def _drawn_before(pdf_path, moment):
    """True when the PDF is missing or was written before the given UTC time."""
    if not pdf_path.is_file():
        return True
    written = datetime.fromtimestamp(pdf_path.stat().st_mtime, timezone.utc).replace(tzinfo=None)
    return written < moment


def ensure_current_pdf(certificate, batch, older_than=None, force=False):
    """Redraw a certificate whose PDF is out of date, or always when force is set.

    Out of date means drawn before the batch's latest logo change, or before
    older_than when that is given (used by Regenerate all PDFs). force is for
    a single Regenerate click, which must not depend on the file's timestamp
    agreeing with the app's clock. The certificate keeps its number, link and
    issue date; only the PDF file is replaced, and its download period starts again.
    """
    if not certificate.pdf_path:
        return False
    partners, updated_at = batch_partners(batch)
    pdf_path = _pdf_file(certificate)
    if not force:
        cutoff = max(filter(None, [updated_at, older_than]), default=None)
        if cutoff is None or not _drawn_before(pdf_path, cutoff):
            return False
    temporary = pdf_path.with_suffix(".new.pdf")
    _draw_certificate(certificate, batch, temporary, partners)
    os.replace(temporary, pdf_path)
    certificate.pdf_deleted_at = None
    certificate.pdf_expires_at = utcnow() + timedelta(
        days=current_app.config["CERTIFICATE_PDF_RETENTION_DAYS"]
    )
    return True


def regenerate_pdfs(batch, started_at, time_budget=20):
    """Redraw the batch's PDFs drawn before started_at, for up to time_budget seconds.

    Returns (redrawn, left, failed). Run it again with the same started_at to
    carry on; certificates already redrawn are skipped.
    """
    import time

    deadline = time.monotonic() + time_budget
    redrawn = failed = left = 0
    certificates = CertificateRecord.query.filter_by(batch_id=batch.id, status="generated").order_by(
        CertificateRecord.id
    ).all()
    for certificate in certificates:
        if not certificate.pdf_path or not _drawn_before(_pdf_file(certificate), started_at):
            continue
        if time.monotonic() > deadline:
            left += 1
            continue
        try:
            ensure_current_pdf(certificate, batch, older_than=started_at)
            redrawn += 1
        except Exception:
            failed += 1
            current_app.logger.exception("Could not redraw certificate id=%s.", certificate.id)
    db.session.commit()
    return redrawn, left, failed


def _issue_certificates(batch, records):
    """Create and store a certificate per record and queue its email; returns (generated, failed)."""
    organization_id = batch.organization_id
    storage_root = _storage_root()
    partners, _ = batch_partners(batch)
    generated = failed = 0
    for item in records:
        token = generate_public_token()
        certificate = CertificateRecord(
            batch_id=batch.id,
            submission_id=item.get("submission_id"),
            recipient_name=item["name"],
            college_name=item["college_name"],
            recipient_email=item.get("email"),
            certificate_number=f"PENDING-{token[:20]}",
            public_token=token,
            status="pending",
        )
        db.session.add(certificate)
        db.session.flush()

        # The database UNIQUE constraint is the final safeguard. This lookup
        # also avoids the overwhelmingly unlikely random-code collision.
        for _ in range(5):
            candidate_number = generate_certificate_number()
            existing = db.session.scalar(
                db.select(CertificateRecord.id).where(
                    CertificateRecord.certificate_number == candidate_number
                )
            )
            if existing is None:
                certificate.certificate_number = candidate_number
                break
        else:
            raise RuntimeError("Could not allocate a unique certificate number.")

        certificate.pdf_expires_at = certificate.created_at + timedelta(
            days=current_app.config["CERTIFICATE_PDF_RETENTION_DAYS"]
        )

        relative_path = Path(str(organization_id), str(batch.id), f"{token[:24]}.pdf")
        pdf_path = (storage_root / relative_path).resolve()
        if storage_root not in pdf_path.parents:
            raise RuntimeError("The generated certificate path escaped the private storage directory.")
        try:
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            _draw_certificate(certificate, batch, pdf_path, partners)
            certificate.pdf_path = relative_path.as_posix()
            certificate.status = "generated"
            generated += 1
        except Exception:
            current_app.logger.exception(
                "Certificate PDF generation failed for certificate id=%s.", certificate.id
            )
            pdf_path.unlink(missing_ok=True)
            certificate.status = "failed"
            failed += 1
        db.session.commit()
        if certificate.status == "generated":
            # The batch page sends these one by one: a burst gets refused by mail servers.
            has_email = item.get("email") and valid_email(item["email"])
            certificate.notification_status = "queued" if has_email else "skipped"
            db.session.commit()

    batch.generated_records = CertificateBatch.generated_records + generated
    batch.failed_records = CertificateBatch.failed_records + failed
    db.session.flush()
    batch.status = "completed" if not batch.failed_records else "completed_with_errors"
    batch.completed_at = utcnow()
    db.session.commit()
    return generated, failed


def _send_certificate_link(certificate, batch):
    """Send one email; returns its status and leaves any failure reason on the object.

    A certificate issued before the batch's logos last changed is redrawn first,
    and its email says it replaces the earlier version.
    """
    certificate.delivery_error = None
    email = certificate.recipient_email
    if not email or not valid_email(email):
        return "skipped"
    try:
        ensure_current_pdf(certificate, batch)
        _, updated_at = batch_partners(batch)
        updated = updated_at is not None and certificate.created_at < updated_at
        public_url = absolute_app_url(
            "certificates.public_certificate", token=certificate.public_token
        )
        title, number = escape(batch.title), escape(certificate.certificate_number)
        if updated:
            subject = f"Updated certificate: {batch.title}"
            opening = (
                f"<p>We found an issue in the certificate we sent you for <strong>{title}</strong> "
                "and have corrected it.</p>"
                "<p>Please download the updated certificate below and use it instead of the "
                "earlier one. Your certificate number and verification link have not changed.</p>"
            )
        else:
            subject = f"Your certificate is ready: {batch.title}"
            opening = f"<p>Your certificate for <strong>{title}</strong> is ready.</p>"
        body = (
            f"<p>Hello {escape(certificate.recipient_name)},</p>"
            + opening
            + f"<p>Certificate number: <strong>{number}</strong></p>"
            f'<p><a href="{escape(public_url, quote=True)}">View and download your certificate</a></p>'
            f"<p>Your certificate details remain available for verification. The PDF can be downloaded for {current_app.config['CERTIFICATE_PDF_RETENTION_DAYS']} days.</p>"
        )
        organization = db.session.get(Organization, batch.organization_id)
        sent = send_email(email, subject, body, organization, "html")
        return "sent" if sent else "not_configured"
    except Exception as error:
        certificate.delivery_error = str(error)[:300] or type(error).__name__
        current_app.logger.exception(
            "Certificate notification delivery failed for certificate id=%s.",
            certificate.id,
        )
        return "failed"


def resend_certificate_link(certificate):
    """Email a certificate link again and record the latest delivery status."""
    certificate.notification_status = _send_certificate_link(certificate, certificate.batch)
    db.session.commit()
    return certificate.notification_status


def _unsent_certificates(batch_id):
    return db.select(CertificateRecord).where(
        CertificateRecord.batch_id == batch_id,
        CertificateRecord.status == "generated",
        CertificateRecord.notification_status.in_(RETRYABLE_STATUSES),
        CertificateRecord.recipient_email.is_not(None),
    ).order_by(CertificateRecord.id)


def retry_failed_emails(batch):
    """Mark every unsent certificate email in a batch as queued; returns how many."""
    certificates = db.session.scalars(_unsent_certificates(batch.id)).all()
    for certificate in certificates:
        certificate.notification_status = "queued"
    db.session.commit()
    return len(certificates)


def queue_everyone(batch):
    """Queue an email to everyone in the batch who has an address; returns how many."""
    ids = db.session.scalars(
        db.select(CertificateRecord.id).where(CertificateRecord.batch_id == batch.id)
    ).all()
    return queue_selected_emails(batch, ids)


def queue_selected_emails(batch, certificate_ids):
    """Queue the chosen certificates' emails, sent before or not; returns how many."""
    certificates = db.session.scalars(
        db.select(CertificateRecord).where(
            CertificateRecord.batch_id == batch.id,
            CertificateRecord.id.in_(certificate_ids),
            CertificateRecord.status == "generated",
            CertificateRecord.recipient_email.is_not(None),
        )
    ).all()
    for certificate in certificates:
        certificate.notification_status = "queued"
    db.session.commit()
    return len(certificates)


def queued_count(batch_id):
    return CertificateRecord.query.filter_by(
        batch_id=batch_id, status="generated", notification_status="queued"
    ).count()


def send_next_queued_email(batch):
    """Send one queued email; returns that certificate, or None if none are left.

    The batch page calls this repeatedly with a pause in between. Sending inside
    requests, rather than a background thread, matters because the web host may
    stop the app process as soon as a response is finished. An interrupted send
    stays queued and is picked up by the next call.
    """
    batch_id = batch.id
    queued_ids = db.session.scalars(
        db.select(CertificateRecord.id)
        .where(
            CertificateRecord.batch_id == batch_id,
            CertificateRecord.status == "generated",
            CertificateRecord.notification_status == "queued",
        )
        .order_by(CertificateRecord.id)
    ).all()
    db.session.commit()
    for certificate_id in queued_ids:
        # Hold the row while sending, so two open tabs cannot email one person twice.
        certificate = db.session.scalar(
            db.select(CertificateRecord)
            .where(CertificateRecord.id == certificate_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if certificate is None or certificate.notification_status != "queued":
            db.session.commit()
            continue
        status = _send_certificate_link(certificate, batch)
        certificate.notification_status = status
        db.session.commit()
        return certificate
    return None


def cleanup_expired_certificate_pdfs(limit=500):
    now = utcnow()
    root = Path(current_app.config["CERTIFICATE_STORAGE_PATH"]).resolve()
    expired = db.session.scalars(
        db.select(CertificateRecord)
        .where(
            CertificateRecord.status == "generated",
            CertificateRecord.pdf_path.is_not(None),
            CertificateRecord.pdf_expires_at <= now,
            CertificateRecord.pdf_deleted_at.is_(None),
        )
        .order_by(CertificateRecord.pdf_expires_at)
        .limit(limit)
    ).all()
    removed = 0
    for certificate in expired:
        path = (root / certificate.pdf_path).resolve()
        if root not in path.parents:
            logger.error(
                "Refusing to delete certificate PDF outside storage root for certificate id=%s.",
                certificate.id,
            )
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Could not delete expired certificate PDF for certificate id=%s.",
                certificate.id,
            )
            continue
        certificate.pdf_deleted_at = now
        removed += 1
    db.session.commit()
    return removed
