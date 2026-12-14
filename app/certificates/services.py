from html import escape
from pathlib import Path
import logging
import threading
from datetime import timedelta

import pandas as pd
from flask import current_app

from app.certificates.generator import generate_certificate_number, generate_pdf, generate_public_token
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


def _issue_certificates(batch, records):
    """Create, store and email a certificate per record; returns (generated, failed)."""
    title, description, organization_id = batch.title, batch.description, batch.organization_id
    storage_root = Path(current_app.config["CERTIFICATE_STORAGE_PATH"]).resolve()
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
            verify_url = absolute_app_url(
                "certificates.verify_certificate", token=certificate.public_token
            )
        except RuntimeError:
            verify_url = None  # no canonical URL configured: the PDF shows the number instead
        try:
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            generate_pdf(
                title=title,
                description=description,
                name=item["name"],
                college_name=item["college_name"],
                certificate_number=certificate.certificate_number,
                output_path=pdf_path,
                issue_date=certificate.created_at.strftime("%d %B %Y"),
                verify_url=verify_url,
            )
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
            certificate.notification_status = _send_certificate_link(
                certificate, title, organization_id
            )
            db.session.commit()

    batch.generated_records = CertificateBatch.generated_records + generated
    batch.failed_records = CertificateBatch.failed_records + failed
    db.session.flush()
    batch.status = "completed" if not batch.failed_records else "completed_with_errors"
    batch.completed_at = utcnow()
    db.session.commit()
    return generated, failed


def _send_certificate_link(certificate, batch_title, organization_id, public_url=None):
    email = certificate.recipient_email
    if not email or not valid_email(email):
        return "skipped"
    try:
        public_url = public_url or absolute_app_url(
            "certificates.public_certificate", token=certificate.public_token
        )
        body = (
            f"<p>Hello {escape(certificate.recipient_name)},</p>"
            f"<p>Your certificate for <strong>{escape(batch_title)}</strong> is ready.</p>"
            f"<p>Certificate number: <strong>{escape(certificate.certificate_number)}</strong></p>"
            f'<p><a href="{escape(public_url, quote=True)}">View and download your certificate</a></p>'
            f"<p>Your certificate details remain available for verification. The PDF can be downloaded for {current_app.config['CERTIFICATE_PDF_RETENTION_DAYS']} days after issue.</p>"
        )
        organization = db.session.get(Organization, organization_id)
        sent = send_email(
            email,
            f"Your certificate is ready — {batch_title}",
            body,
            organization,
            "html",
        )
        return "sent" if sent else "not_configured"
    except Exception:
        current_app.logger.exception(
            "Certificate notification delivery failed for certificate id=%s.",
            certificate.id,
        )
        return "failed"


def resend_certificate_link(certificate):
    """Email a certificate link again and record the latest delivery status."""
    batch = certificate.batch
    certificate.notification_status = _send_certificate_link(
        certificate, batch.title, batch.organization_id
    )
    db.session.commit()
    return certificate.notification_status


def _unsent_certificates(batch_id):
    return db.select(CertificateRecord).where(
        CertificateRecord.batch_id == batch_id,
        CertificateRecord.status == "generated",
        CertificateRecord.notification_status.in_(RETRYABLE_STATUSES),
        CertificateRecord.recipient_email.is_not(None),
    ).order_by(CertificateRecord.id)


def unsent_count(batch_id):
    return len(db.session.scalars(_unsent_certificates(batch_id)).all())


def retry_failed_emails(batch):
    """Queue every unsent certificate email in a batch; returns how many.

    Links are built here because the background thread has no request to build
    them from. Rows are locked and marked queued first, so pressing the button
    twice cannot email anyone twice.
    """
    certificates = db.session.scalars(_unsent_certificates(batch.id).with_for_update()).all()
    jobs = []
    for certificate in certificates:
        link = absolute_app_url("certificates.public_certificate", token=certificate.public_token)
        certificate.notification_status = "queued"
        jobs.append((certificate.id, link))
    db.session.commit()
    if not jobs:
        return 0
    title, organization_id = batch.title, batch.organization_id
    app = current_app._get_current_object()

    def run():
        with app.app_context():
            try:
                _send_queued(jobs, title, organization_id)
            finally:
                db.session.remove()

    threading.Thread(target=run, name="certificate-retry-mail", daemon=True).start()
    return len(jobs)


def _send_queued(jobs, title, organization_id):
    for certificate_id, link in jobs:
        certificate = db.session.get(CertificateRecord, certificate_id)
        # Skip rows deleted, or already resent individually, since being queued.
        if certificate is None or certificate.notification_status != "queued":
            continue
        certificate.notification_status = _send_certificate_link(
            certificate, title, organization_id, public_url=link
        )
        db.session.commit()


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
