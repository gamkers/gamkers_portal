import io
import re
import secrets
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf
from werkzeug.utils import secure_filename

from app.certificates.models import CertificateBatch, CertificateRecord, CertificateUpload
from app.certificates.services import (
    RETRYABLE_STATUSES,
    HEADER_PARTNER_SLOTS,
    LOGO_SECTION_SLOTS,
    add_to_certificate_batch,
    batch_partners,
    ensure_current_pdf,
    preview_certificate_pdf,
    queue_everyone,
    regenerate_pdfs,
    update_batch_text,
    save_batch_partners,
    create_certificate_batch,
    read_recipients,
    resend_certificate_link,
    queue_selected_emails,
    queued_count,
    retry_failed_emails,
    send_next_queued_email,
    split_new_recipients,
)
from app.extensions import db, limiter
from app.forms.csv_export import iter_csv_rows, sanitize_csv_value
from app.forms.models import Form, Submission
from app.permissions import requires_permission
from app.security import valid_email
from app.urls import absolute_app_url
from app.utils import utcnow

certificates = Blueprint("certificates", __name__, url_prefix="/certificates")


def _storage_root():
    root = Path(current_app.config["CERTIFICATE_STORAGE_PATH"]).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _uploads_root():
    root = Path(current_app.config["CERTIFICATE_UPLOAD_PATH"]).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _remove_upload(upload):
    root = _uploads_root()
    path = (root / upload.stored_filename).resolve()
    if root in path.parents and path.is_file():
        path.unlink()
    db.session.delete(upload)


def _owned_batch(batch_id):
    return CertificateBatch.query.filter_by(
        id=batch_id, organization_id=current_user.organization_id
    ).first_or_404()


def _public_pdf_path(certificate):
    if (
        certificate.pdf_deleted_at
        or certificate.pdf_expires_at
        and certificate.pdf_expires_at <= utcnow()
    ):
        abort(410)
    if not certificate.pdf_path:
        return None
    try:
        # Redraw it first if the batch's logos changed after it was made.
        if ensure_current_pdf(certificate, db.session.get(CertificateBatch, certificate.batch_id)):
            db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Could not redraw certificate id=%s.", certificate.id)
    root = _storage_root()
    pdf_path = (root / certificate.pdf_path).resolve()
    if root not in pdf_path.parents or not pdf_path.is_file():
        return None
    return pdf_path


@certificates.get("/")
@login_required
@requires_permission("certificates.manage")
def index():
    batches = (
        CertificateBatch.query.filter_by(organization_id=current_user.organization_id)
        .order_by(CertificateBatch.created_at.desc())
        .limit(100)
        .all()
    )
    return render_template("certificates/index.html", batches=batches)


@certificates.route("/forms/<int:form_id>/generate", methods=["GET", "POST"])
@login_required
@requires_permission("certificates.manage")
@limiter.limit("5 per hour", methods=["POST"])
def generate_from_feedback(form_id):
    event_form = Form.query.filter_by(
        id=form_id,
        organization_id=current_user.organization_id,
    ).first_or_404()
    if not event_form.closed_at or event_form.parent_form_id:
        flash("Close a registration form before issuing its feedback certificates.", "error")
        return redirect(url_for("forms.edit_form", form_id=event_form.id))
    feedback_form = Form.query.filter_by(parent_form_id=event_form.id).first_or_404()
    submissions = (
        Submission.query.filter_by(form_id=feedback_form.id)
        .order_by(Submission.submitted_at, Submission.id)
        .all()
    )
    issued_ids = set(
        db.session.scalars(
            db.select(CertificateRecord.submission_id).where(
                CertificateRecord.submission_id.in_(
                    [submission.id for submission in submissions] or [-1]
                )
            )
        ).all()
    )
    records = [
        {
            "submission_id": submission.id,
            "name": str((submission.answers or {}).get("certificate_name", "")).strip(),
            "college_name": str((submission.answers or {}).get("college_name", "")).strip(),
            "email": submission.respondent_email,
        }
        for submission in submissions
        if submission.id not in issued_ids
        and str((submission.answers or {}).get("certificate_name", "")).strip()
        and str((submission.answers or {}).get("college_name", "")).strip()
        and valid_email(submission.respondent_email or "")
    ]
    error = None
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        if not title or len(title) > 180 or not description or len(description) > 5000:
            error = "Enter a certificate title and a description under 5,000 characters."
        elif not records:
            error = "No eligible feedback responses are available for certificate generation."
        elif len(records) > current_app.config["CERTIFICATE_MAX_RECORDS"]:
            error = (
                f"Generate at most {current_app.config['CERTIFICATE_MAX_RECORDS']} "
                "certificates per batch."
            )
        else:
            batch = create_certificate_batch(
                organization_id=current_user.organization_id,
                creator_id=current_user.id,
                source_form_id=feedback_form.id,
                title=title,
                description=description,
                records=records,
            )
            flash(
                f"{batch.generated_records} certificates generated. "
                f"{batch.failed_records} failed.",
                "success" if not batch.failed_records else "error",
            )
            return redirect(url_for("certificates.batch_detail", batch_id=batch.id))
        flash(error, "error")
    return render_template(
        "certificates/generate_feedback.html",
        event_form=event_form,
        feedback_form=feedback_form,
        eligible_count=len(records),
        issued_count=len(issued_ids),
        default_title=event_form.title,
    )


@certificates.post("/upload")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("5 per hour")
def upload_recipients():
    staged = _stage_upload()
    if staged is None:
        return redirect(url_for("certificates.index"))
    return redirect(url_for("certificates.preview_upload", upload_id=staged.id))


def _stage_upload():
    """Validate and store the posted recipient file; flashes and returns None on error."""
    uploaded_file = request.files.get("recipient_file")
    if not uploaded_file or not uploaded_file.filename:
        flash("Choose a CSV, XLSX or XLS recipient file.", "error")
        return None
    original_filename = secure_filename(Path(uploaded_file.filename).name)
    if not original_filename:
        flash("The uploaded filename is invalid.", "error")
        return None
    try:
        recipients = read_recipients(uploaded_file, original_filename)
    except ValueError as error:
        flash(str(error), "error")
        return None
    uploads = _uploads_root()
    staged_name = secrets.token_hex(24) + Path(original_filename).suffix.lower()
    staged_path = (uploads / staged_name).resolve()
    if uploads not in staged_path.parents:
        raise RuntimeError("The uploaded certificate file escaped the private storage directory.")
    uploaded_file.stream.seek(0)
    uploaded_file.save(staged_path)

    expired = CertificateUpload.query.filter(
        CertificateUpload.organization_id == current_user.organization_id,
        CertificateUpload.expires_at <= utcnow(),
    ).limit(25).all()
    for old_upload in expired:
        _remove_upload(old_upload)
    staged = CertificateUpload(
        organization_id=current_user.organization_id,
        creator_id=current_user.id,
        stored_filename=staged_name,
        original_filename=original_filename,
        total_records=len(recipients),
        preview_records=recipients[:3],
        expires_at=utcnow() + timedelta(hours=2),
    )
    try:
        db.session.add(staged)
        db.session.commit()
    except Exception:
        staged_path.unlink(missing_ok=True)
        db.session.rollback()
        raise
    return staged


@certificates.get("/uploads/<int:upload_id>")
@login_required
@requires_permission("certificates.manage")
def preview_upload(upload_id):
    staged = CertificateUpload.query.filter_by(
        id=upload_id, organization_id=current_user.organization_id
    ).first_or_404()
    if staged.expires_at <= utcnow():
        _remove_upload(staged)
        db.session.commit()
        flash("This upload preview expired. Please upload the file again.", "error")
        return redirect(url_for("certificates.index"))
    return render_template("certificates/preview_upload.html", staged=staged)


@certificates.post("/uploads/<int:upload_id>/generate")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("5 per hour")
def generate_from_upload(upload_id):
    staged = CertificateUpload.query.filter_by(
        id=upload_id, organization_id=current_user.organization_id
    ).first_or_404()
    if staged.expires_at <= utcnow():
        _remove_upload(staged)
        db.session.commit()
        flash("This upload preview expired. Please upload the file again.", "error")
        return redirect(url_for("certificates.index"))
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    if not title or len(title) > 180 or not description or len(description) > 5000:
        flash("Enter a certificate title and a description under 5,000 characters.", "error")
        return redirect(url_for("certificates.preview_upload", upload_id=staged.id))
    upload_path = (_uploads_root() / staged.stored_filename).resolve()
    if not upload_path.is_file():
        _remove_upload(staged)
        db.session.commit()
        flash("The temporary upload could not be found. Please upload it again.", "error")
        return redirect(url_for("certificates.index"))
    try:
        records = read_recipients(upload_path, staged.original_filename)
    except ValueError as error:
        _remove_upload(staged)
        db.session.commit()
        flash(str(error), "error")
        return redirect(url_for("certificates.index"))
    source_filename = staged.original_filename
    _remove_upload(staged)
    db.session.commit()
    batch = create_certificate_batch(
        organization_id=current_user.organization_id,
        creator_id=current_user.id,
        title=title,
        description=description,
        records=records,
        source_filename=source_filename,
    )
    flash(
        f"{batch.generated_records} certificates generated. {batch.failed_records} failed.",
        "success" if not batch.failed_records else "error",
    )
    return redirect(url_for("certificates.batch_detail", batch_id=batch.id))


@certificates.get("/batches/<int:batch_id>")
@login_required
@requires_permission("certificates.manage")
def batch_detail(batch_id):
    batch = _owned_batch(batch_id)
    records = CertificateRecord.query.filter_by(batch_id=batch.id).order_by(
        CertificateRecord.id
    ).all()
    return render_template(
        "certificates/batch_detail.html",
        batch=batch,
        certificates=records,
        partners=batch_partners(batch)[0],
        header_slots=HEADER_PARTNER_SLOTS,
        section_slots=LOGO_SECTION_SLOTS,
        regenerating=request.args.get("regenerating", ""),
        with_email=sum(1 for r in records if r.status == "generated" and r.recipient_email),
        emails={
            "all": len(records),
            "sent": sum(r.notification_status == "sent" for r in records),
            "failed": sum(r.notification_status in RETRYABLE_STATUSES for r in records),
            "queued": sum(r.notification_status == "queued" for r in records),
        },
        email_delay=current_app.config["CERTIFICATE_EMAIL_DELAY_SECONDS"],
    )


@certificates.post("/batches/<int:batch_id>/certificates/<int:certificate_id>/resend")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("100 per hour")
def resend_certificate(batch_id, certificate_id):
    batch = _owned_batch(batch_id)
    certificate = CertificateRecord.query.filter_by(
        id=certificate_id, batch_id=batch.id, status="generated"
    ).first_or_404()
    status = resend_certificate_link(certificate)
    if status == "sent":
        flash(f"Certificate email sent to {certificate.recipient_email}.", "success")
    elif status == "skipped":
        flash("This recipient has no valid email address.", "error")
    elif status == "not_configured":
        flash("Email is not set up. Add your email settings, then resend.", "error")
    else:
        flash(f"The certificate email could not be sent: {certificate.delivery_error}", "error")
    return redirect(url_for("certificates.batch_detail", batch_id=batch.id))


@certificates.post("/batches/<int:batch_id>/certificates/<int:certificate_id>/regenerate")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("200 per hour")
def regenerate_certificate(batch_id, certificate_id):
    batch = _owned_batch(batch_id)
    certificate = CertificateRecord.query.filter_by(
        id=certificate_id, batch_id=batch.id, status="generated"
    ).first_or_404()
    try:
        redrawn = ensure_current_pdf(certificate, batch, force=True)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Could not redraw certificate id=%s.", certificate.id)
        flash(f"Could not regenerate the certificate for {certificate.recipient_name}.", "error")
    else:
        if not redrawn:
            flash(
                f"The certificate for {certificate.recipient_name} has no PDF file to regenerate.",
                "error",
            )
            return redirect(url_for("certificates.batch_detail", batch_id=batch.id))
        flash(
            f"Regenerated the certificate for {certificate.recipient_name}. "
            "Same number and link; nothing was emailed.",
            "success",
        )
    return redirect(url_for("certificates.batch_detail", batch_id=batch.id))


@certificates.post("/batches/<int:batch_id>/regenerate")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("60 per hour")
def regenerate_batch(batch_id):
    batch = _owned_batch(batch_id)
    try:
        started_at = datetime.fromisoformat(request.form["started_at"])
    except (KeyError, ValueError):
        started_at = utcnow() + timedelta(seconds=1)
    redrawn, left, failed = regenerate_pdfs(batch, started_at)
    message = f"Regenerated {redrawn} certificate{'s' if redrawn != 1 else ''}."
    if failed:
        message += f" {failed} could not be regenerated; see the server log."
    if left:
        message += f" {left} left: click Continue regenerating."
    else:
        message += " Nothing was emailed. Links and numbers are unchanged."
    flash(message, "error" if failed else "success")
    target = url_for("certificates.batch_detail", batch_id=batch.id)
    if left:
        target = url_for(
            "certificates.batch_detail", batch_id=batch.id, regenerating=started_at.isoformat()
        )
    return redirect(target)


@certificates.post("/batches/<int:batch_id>/people")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("20 per hour")
def upload_more_people(batch_id):
    batch = _owned_batch(batch_id)
    staged = _stage_upload()
    if staged is None:
        return redirect(url_for("certificates.batch_detail", batch_id=batch.id))
    return redirect(
        url_for("certificates.preview_more_people", batch_id=batch.id, upload_id=staged.id)
    )


def _staged_people(batch, upload_id):
    """The staged upload with its (new, skipped) people; None after flashing a problem."""
    staged = CertificateUpload.query.filter_by(
        id=upload_id, organization_id=current_user.organization_id
    ).first_or_404()
    path = (_uploads_root() / staged.stored_filename).resolve()
    if staged.expires_at <= utcnow() or not path.is_file():
        error = "This upload preview expired. Please upload the file again."
    else:
        try:
            new, skipped = split_new_recipients(
                batch, read_recipients(path, staged.original_filename)
            )
        except ValueError as problem:
            error = str(problem)
        else:
            if new:
                return staged, new, skipped
            error = "Everyone in that file already has a certificate in this batch."
    _remove_upload(staged)
    db.session.commit()
    flash(error, "error")
    return None


@certificates.get("/batches/<int:batch_id>/people/<int:upload_id>")
@login_required
@requires_permission("certificates.manage")
def preview_more_people(batch_id, upload_id):
    batch = _owned_batch(batch_id)
    people = _staged_people(batch, upload_id)
    if people is None:
        return redirect(url_for("certificates.batch_detail", batch_id=batch.id))
    staged, new, skipped = people
    return render_template(
        "certificates/preview_people.html", batch=batch, staged=staged, new=new, skipped=skipped
    )


@certificates.post("/batches/<int:batch_id>/people/<int:upload_id>/generate")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("20 per hour")
def generate_more_people(batch_id, upload_id):
    batch = _owned_batch(batch_id)
    people = _staged_people(batch, upload_id)
    if people is not None:
        staged, new, _ = people
        _remove_upload(staged)
        db.session.commit()
        generated, failed = add_to_certificate_batch(batch, new)
        flash(
            f"{generated} certificate{'s' if generated != 1 else ''} added. {failed} failed.",
            "success" if not failed else "error",
        )
    return redirect(url_for("certificates.batch_detail", batch_id=batch.id))


@certificates.post("/batches/<int:batch_id>/retry-failed")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("10 per hour")
def retry_failed(batch_id):
    batch = _owned_batch(batch_id)
    if not retry_failed_emails(batch) and not queued_count(batch.id):
        flash("There are no failed emails to retry.", "success")
    return redirect(url_for("certificates.batch_detail", batch_id=batch.id))


@certificates.post("/batches/<int:batch_id>/text")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("60 per hour")
def save_text(batch_id):
    batch = _owned_batch(batch_id)
    try:
        update_batch_text(batch, request.form.get("title", ""), request.form.get("description", ""))
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash(
            "Certificate text saved. Preview it, then Regenerate all PDFs or email everyone the updated version.",
            "success",
        )
    return redirect(url_for("certificates.batch_detail", batch_id=batch.id) + "#certificate-text")


@certificates.post("/batches/<int:batch_id>/logos")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("30 per hour")
def save_logos(batch_id):
    batch = _owned_batch(batch_id)
    if request.form.get("action") == "remove":
        header, sections = [], []
    else:
        header = [
            (
                request.files[f"header_logo_{n}"],
                request.form.get(f"header_caption_{n}", ""),
                request.form.get(f"header_name_{n}", ""),
            )
            for n in range(1, HEADER_PARTNER_SLOTS + 1)
            if request.files.get(f"header_logo_{n}") and request.files[f"header_logo_{n}"].filename
        ]
        sections = [
            (
                request.form.get(f"section_label_{n}", ""),
                [file for file in request.files.getlist(f"section_logos_{n}") if file.filename],
            )
            for n in range(1, LOGO_SECTION_SLOTS + 1)
        ]
        sections = [(label, files) for label, files in sections if files]
        if not header and not sections:
            flash("Choose at least one logo.", "error")
            return redirect(url_for("certificates.batch_detail", batch_id=batch.id))
    try:
        save_batch_partners(batch, header, sections)
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash(
            "Logos saved. Preview the certificate, then email everyone the updated version."
            if header or sections
            else "Logos removed.",
            "success",
        )
    return redirect(url_for("certificates.batch_detail", batch_id=batch.id) + "#logos")


@certificates.get("/batches/<int:batch_id>/preview.pdf")
@login_required
@requires_permission("certificates.manage")
def preview_pdf(batch_id):
    batch = _owned_batch(batch_id)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "preview.pdf"
        try:
            preview_certificate_pdf(batch, path)
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("certificates.batch_detail", batch_id=batch.id))
        data = path.read_bytes()
    response = send_file(io.BytesIO(data), mimetype="application/pdf", download_name="preview.pdf", max_age=0)
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@certificates.post("/batches/<int:batch_id>/reissue")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("10 per hour")
def reissue(batch_id):
    batch = _owned_batch(batch_id)
    if not queue_everyone(batch):
        flash("Nobody in this batch has an email address.", "error")
    return redirect(url_for("certificates.batch_detail", batch_id=batch.id))


@certificates.post("/batches/<int:batch_id>/resend-selected")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("60 per hour")
def resend_selected(batch_id):
    batch = _owned_batch(batch_id)
    selected = request.form.getlist("certificate_ids", type=int)
    if not selected or not queue_selected_emails(batch, selected):
        flash("Select at least one person with an email address.", "error")
    return redirect(url_for("certificates.batch_detail", batch_id=batch_id))


@certificates.post("/batches/<int:batch_id>/send-queued")
@login_required
@requires_permission("certificates.manage")
@limiter.limit("1200 per hour")
def send_queued(batch_id):
    """Send the next queued email; the batch page repeats this, pausing in between."""
    batch = _owned_batch(batch_id)
    certificate = send_next_queued_email(batch)
    if request.accept_mimetypes.best == "application/json":
        return jsonify(
            remaining=queued_count(batch_id),
            certificate_id=certificate.id if certificate else None,
            status=certificate.notification_status if certificate else None,
            error=certificate.delivery_error if certificate else None,
            csrf_token=generate_csrf(),  # a long batch outlives the page's own token
        )
    return redirect(url_for("certificates.batch_detail", batch_id=batch_id))


def _export_batch(batch_id, export_format):
    batch = _owned_batch(batch_id)
    rows = CertificateRecord.query.filter_by(batch_id=batch.id).order_by(
        CertificateRecord.id
    ).all()
    headers = [
        "Name",
        "College Name",
        "Certificate Number",
        "Status",
        "Certificate Link",
        "Email Delivery",
    ]
    records = [
        [
            record.recipient_name,
            record.college_name,
            record.certificate_number,
            record.status,
            (
                absolute_app_url("certificates.public_certificate", token=record.public_token)
                if record.status == "generated"
                else ""
            ),
            record.notification_status,
        ]
        for record in rows
    ]
    if export_format == "csv":
        response = current_app.response_class(
            iter_csv_rows([headers, *records]),
            content_type="text/csv; charset=utf-8",
        )
        filename = secure_filename(batch.title) or "certificates"
        response.headers["Content-Disposition"] = (
            f'attachment; filename="{filename}_certificates.csv"'
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    safe_records = [
        [sanitize_csv_value(value) for value in row]
        for row in records
    ]
    buffer = io.BytesIO()
    dataframe = pd.DataFrame(safe_records, columns=headers)
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        dataframe.to_excel(writer, index=False, sheet_name="Certificates")
    buffer.seek(0)
    filename = secure_filename(batch.title) or "certificates"
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"{filename}_certificates.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        max_age=0,
    )


@certificates.get("/batches/<int:batch_id>/export.csv")
@login_required
@requires_permission("certificates.manage")
def export_batch_csv(batch_id):
    return _export_batch(batch_id, "csv")


@certificates.get("/batches/<int:batch_id>/export.xlsx")
@login_required
@requires_permission("certificates.manage")
def export_batch_xlsx(batch_id):
    return _export_batch(batch_id, "xlsx")


@certificates.get("/public/<token>")
def public_certificate(token):
    certificate = CertificateRecord.query.filter_by(
        public_token=token, status="generated"
    ).first_or_404()
    batch = db.session.get(CertificateBatch, certificate.batch_id)
    return render_template(
        "certificates/public.html",
        certificate=certificate,
        batch=batch,
        # Changes each time the PDF is redrawn, so the viewer loads the new file.
        pdf_version=(
            int(certificate.pdf_expires_at.timestamp()) if certificate.pdf_expires_at else None
        ),
        pdf_available=(
            not certificate.pdf_deleted_at
            and (
                certificate.pdf_expires_at is None
                or certificate.pdf_expires_at > utcnow()
            )
        ),
    )


# Only the random certificate IDs (CERT-YYYY-XXXXXXXX) can be looked up by number.
# Older sequential numbers (CERT-YYYY-000001) are guessable, so those certificates
# still verify only with their secure code.
RANDOM_CERTIFICATE_NUMBER = re.compile(r"CERT-\d{4}-[A-Z0-9]{8}")


def _find_certificate(code):
    """Find a generated certificate by its random certificate ID or its secure code."""
    if not code or len(code) > 64:
        return None
    number = code.upper()
    if RANDOM_CERTIFICATE_NUMBER.fullmatch(number):
        return CertificateRecord.query.filter_by(
            certificate_number=number, status="generated"
        ).first()
    return CertificateRecord.query.filter_by(
        public_token=code, status="generated"
    ).first()


@certificates.get("/verify")
@limiter.limit("30 per minute")
def verify_certificate():
    # `id` is the form field; `number` and `token` keep older links working.
    code = (
        request.args.get("id")
        or request.args.get("number")
        or request.args.get("token")
        or ""
    ).strip()
    certificate = _find_certificate(code)
    batch = db.session.get(CertificateBatch, certificate.batch_id) if certificate else None
    return render_template(
        "certificates/verify.html",
        code=code,
        certificate=certificate,
        batch=batch,
        searched=bool(code),
    )


@certificates.get("/public/<token>/pdf")
def public_certificate_pdf(token):
    certificate = CertificateRecord.query.filter_by(
        public_token=token, status="generated"
    ).first_or_404()
    pdf_path = _public_pdf_path(certificate)
    if pdf_path is None:
        return render_template("errors/404.html"), 404
    response = send_file(
        pdf_path,
        as_attachment=False,
        download_name=f"{certificate.certificate_number}.pdf",
        mimetype="application/pdf",
        max_age=0,
    )
    # A regenerated PDF keeps its URL, so never let a browser or host cache keep the old one.
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; "
        "img-src 'self' data:; form-action 'self'; frame-ancestors 'self'; "
        "base-uri 'self'; object-src 'self'"
    )
    return response


@certificates.get("/public/<token>/download")
def download_public_certificate(token):
    certificate = CertificateRecord.query.filter_by(
        public_token=token, status="generated"
    ).first_or_404()
    pdf_path = _public_pdf_path(certificate)
    if pdf_path is None:
        return render_template("errors/404.html"), 404
    response = send_file(
        pdf_path,
        as_attachment=True,
        download_name=f"{certificate.certificate_number}.pdf",
        mimetype="application/pdf",
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response
