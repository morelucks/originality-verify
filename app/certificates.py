"""Certificate issuance and public verification."""
import base64
import io
import secrets

import qrcode
from sqlalchemy.orm import Session

from .config import QR_DIR
from .models import Certificate, Submission
from .audit import append_audit

PREFIX = "ISV"


def make_cert_id() -> str:
    return f"{PREFIX}-{secrets.token_hex(4).upper()}"


def qr_png_b64(verify_url: str) -> str:
    img = qrcode.make(verify_url, box_size=8)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def issue_certificate(db: Session, submission: Submission, issuer_email: str) -> Certificate:
    cert_id = make_cert_id()
    while db.query(Certificate).filter_by(cert_id=cert_id).first():
        cert_id = make_cert_id()

    cert = Certificate(
        cert_id=cert_id,
        submission_id=submission.id,
        holder_name=submission.user.full_name or submission.user.email,
        institution=submission.user.institution,
        title=submission.filename,
        result=submission.band,
        similarity_score=submission.similarity_score,
    )
    db.add(cert)
    db.commit()

    qr_path = QR_DIR / f"{cert_id}.png"
    qrcode.make(f"/verify/{cert_id}").save(qr_path, format="PNG")

    append_audit(db, issuer_email, "certificate_issued", {
        "cert_id": cert_id, "submission_id": submission.id,
        "band": submission.band, "similarity": submission.similarity_score,
    })
    return cert


def public_record(cert: Certificate) -> dict:
    return {
        "cert_id": cert.cert_id,
        "holder_name": cert.holder_name,
        "institution": cert.institution,
        "title": cert.title,
        "result": cert.result,
        "similarity_score": cert.similarity_score,
        "issued_at": cert.issued_at.isoformat(),
        "valid": not cert.withdrawn,
    }
