import uvicorn
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pathlib import Path

from . import auth, certificates as certs, audit as audit_mod
from .database import get_db, SessionLocal, engine
from .models import Base, User, CorpusDoc, Submission, Certificate, AuditEntry
from .engine import parser, similarity, ai_writing, scoring
from .config import (SIMILARITY_THRESHOLD, AI_THRESHOLD, JWT_SECRET, JWT_ALG)

app = FastAPI(
    title="Originality Verify",
    description="Independent originality and AI-writing verification MVP",
    version="0.1.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

Base.metadata.create_all(bind=engine)


# ---------------------------------------------------------------- auth
@app.post("/auth/signup", status_code=201)
def signup(email: str = Form(), password: str = Form(),
           full_name: str = Form(""), institution: str = Form(""), role: str = Form("student"),
           db: Session = Depends(get_db)):
    if role not in ("student", "reviewer"):
        role = "student"
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(400, "email already registered")
    user = User(email=email, password_hash=auth.hash_password(password),
                full_name=full_name, institution=institution, role=role)
    db.add(user)
    db.commit()
    audit_mod.append_audit(db, email, "signup", {"role": role, "institution": institution})
    return {"email": user.email, "role": user.role, "token": auth.make_token(user),
            "token_type": "bearer"}


@app.post("/auth/login")
def login(email: str = Form(), password: str = Form(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user or not auth.check_password(password, user.password_hash):
        raise HTTPException(401, "invalid credentials")
    audit_mod.append_audit(db, email, "login", {})
    return {"token": auth.make_token(user), "token_type": "bearer", "role": user.role}


# ---------------------------------------------------------------- corpus
@app.post("/corpus", status_code=201)
def add_corpus_doc(title: str = Form(), text: str = Form(),
                   institution: str = Form(""),
                   user: User = Depends(auth.require_role("reviewer", "admin")),
                   db: Session = Depends(get_db)):
    doc = CorpusDoc(title=title, text=text, institution=institution or None)
    db.add(doc)
    db.commit()
    audit_mod.append_audit(db, user.email, "corpus_added", {"doc_id": doc.id, "title": title})
    return {"id": doc.id, "title": doc.title}


# ---------------------------------------------------------------- submissions
@app.post("/submissions", status_code=201)
def upload(file: UploadFile = File(...),
           user: User = Depends(auth.get_current_user),
           db: Session = Depends(get_db)):
    name = file.filename or "document.txt"
    if not name.lower().endswith((".txt", ".md", ".pdf")):
        raise HTTPException(415, "supported formats: .txt, .md, .pdf")

    data = file.file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "file too large (10 MB max)")

    text = parser.extract_text(name, data)
    text = parser.strip_references(text)
    if parser.word_count(text) < 30:
        raise HTTPException(422, "document too short to analyze (min 30 words)")

    corpus_texts = [(d.title, d.text) for d in db.query(CorpusDoc).all()
                    if not d.institution or d.institution == user.institution]
    sim = similarity.analyze(text, corpus_texts)
    ai = ai_writing.ai_writing_score(text)
    band, band_detail = scoring.overall_band(sim["similarity_score"], ai["ai_score"],
                                              ai_threshold=None)  # advisory by default

    sub = Submission(user_id=user.id, filename=name, text=text,
                     word_count=sim["total_words"], status="analyzed",
                     similarity_score=sim["similarity_score"],
                     verbatim_score=sim["verbatim_score"],
                     paraphrase_score=sim["paraphrase_score"],
                     ai_score=ai["ai_score"], band=band,
                     report={"similarity": sim, "ai": ai, "band_detail": band_detail})
    db.add(sub)
    db.commit()

    audit_mod.append_audit(db, user.email, "submission_analyzed", {
        "submission_id": sub.id, "similarity": sub.similarity_score,
        "ai_score": sub.ai_score, "band": sub.band, "matches": len(sim["matches"]),
    })
    return {
        "id": sub.id, "filename": sub.filename, "band": sub.band,
        "similarity_score": sub.similarity_score,
        "verbatim_score": sub.verbatim_score,
        "paraphrase_score": sub.paraphrase_score,
        "ai_score": sub.ai_score, "status": sub.status,
    }


@app.get("/submissions")
def my_submissions(user: User = Depends(auth.get_current_user),
                    db: Session = Depends(get_db)):
    subs = (db.query(Submission).filter(Submission.user_id == user.id)
            .order_by(Submission.id.desc()).all())
    return [{"id": s.id, "filename": s.filename, "band": s.band,
             "similarity_score": s.similarity_score, "ai_score": s.ai_score,
             "status": s.status, "created_at": s.created_at.isoformat()} for s in subs]


@app.get("/submissions/{sub_id}/report")
def get_report(sub_id: int, user: User = Depends(auth.get_current_user),
               db: Session = Depends(get_db)):
    s = db.get(Submission, sub_id)
    if not s:
        raise HTTPException(404, "submission not found")
    if s.user_id != user.id and user.role not in ("reviewer", "admin"):
        raise HTTPException(403, "not your submission")
    return {"id": s.id, "filename": s.filename, "band": s.band,
            "status": s.status, "report": s.report}


# ---------------------------------------------------------------- review & certificates
@app.get("/review/queue")
def review_queue(user: User = Depends(auth.require_role("reviewer", "admin")),
                 db: Session = Depends(get_db)):
    subs = (db.query(Submission).filter(Submission.status == "analyzed")
            .all()) if user.role == "admin" else \
           (db.query(Submission).join(User).filter(Submission.status == "analyzed",
            User.institution == user.institution).all())
    return [{"id": s.id, "filename": s.filename, "band": s.band,
             "similarity_score": s.similarity_score, "ai_score": s.ai_score,
             "holder": s.user.email, "institution": s.user.institution} for s in subs]


@app.post("/submissions/{sub_id}/decision")
def decide(sub_id: int, decision: str = Form(...),  # approve | reject
           user: User = Depends(auth.require_role("reviewer", "admin")),
           db: Session = Depends(get_db)):
    if decision not in ("approve", "reject"):
        raise HTTPException(400, "decision must be approve or reject")
    s = db.get(Submission, sub_id)
    if not s or s.status != "analyzed":
        raise HTTPException(404, "submission not found or already decided")

    if decision == "reject":
        s.status = "rejected"
        db.commit()
        audit_mod.append_audit(db, user.email, "rejected", {"submission_id": s.id})
        return {"id": s.id, "status": s.status}

    if s.band == "RED":
        raise HTTPException(409, "cannot approve a RED submission; author must revise")
    s.status = "approved"
    cert = certs.issue_certificate(db, s, user.email)
    db.commit()
    return {"id": s.id, "status": "approved", "cert_id": cert.cert_id}


@app.get("/certificates/{cert_id}")
def get_certificate(cert_id: str, user: User = Depends(auth.get_current_user),
                    db: Session = Depends(get_db)):
    cert = db.query(Certificate).filter_by(cert_id=cert_id).first()
    if not cert or cert.submission.user_id != user.id and user.role not in ("reviewer", "admin"):
        raise HTTPException(404, "not found")
    record = certs.public_record(cert)
    record["qr_png_b64"] = certs.qr_png_b64(f"/verify/{cert.cert_id}")
    return record


# ---------------------------------------------------------------- public verification
@app.get("/verify/{cert_id}")
def verify(cert_id: str, db: Session = Depends(get_db)):
    """Public endpoint: shows only the certificate record, never the document."""
    cert = db.query(Certificate).filter_by(cert_id=cert_id).first()
    audit_mod.append_audit(db, "public", "verify", {"cert_id": cert_id,
                            "found": bool(cert)})
    if not cert or cert.withdrawn:
        return {"found": False, "cert_id": cert_id,
                "message": "No valid certificate found for this ID."}
    record = certs.public_record(cert)
    record["found"] = True
    return record


@app.get("/verify/{cert_id}/qr")
def verify_qr(cert_id: str, db: Session = Depends(get_db)):
    import base64
    cert = db.query(Certificate).filter_by(cert_id=cert_id).first()
    if not cert:
        raise HTTPException(404, "not found")
    return JSONResponse({
        "verify_url": f"/verify/{cert_id}",
        "qr_png_b64": certs.qr_png_b64(f"/verify/{cert_id}"),
    })


# ---------------------------------------------------------------- audit
@app.get("/audit")
def audit_log(user: User = Depends(auth.require_role("reviewer", "admin")),
              db: Session = Depends(get_db)):
    entries = db.query(AuditEntry).order_by(AuditEntry.id.desc()).limit(200).all()
    return [{"id": e.id, "ts": e.ts.isoformat(), "actor": e.actor, "action": e.action,
             "payload": e.payload, "prev_hash": e.prev_hash[:16] + "...",
             "entry_hash": e.entry_hash[:16] + "..."} for e in entries]


@app.get("/audit/verify")
def audit_verify(user: User = Depends(auth.require_role("reviewer", "admin")),
                 db: Session = Depends(get_db)):
    valid, count = audit_mod.verify_chain(db)
    return {"chain_valid": valid, "entries": count}


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------- frontend
# The SPA lives in /frontend (monorepo layout); when only the backend is
# deployed standalone, set FRONTEND_DIST to a directory containing index.html.
import os
STATIC_DIR = Path(os.environ.get("FRONTEND_DIST",
                                 Path(__file__).resolve().parents[2] / "frontend"))
if (STATIC_DIR / "index.html").exists():
    app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=True), name="ui")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000)
