# Originality Verify (MVP)

An independent originality and AI-writing verification service, modelled on the
[Intelliscan Verify](https://verify.intelliscan.africa/) method and built as a
FastAPI monolith.

## What it does

- **Document upload** — `.txt`, `.md`, `.pdf` (up to 10 MB). The references/bibliography
  section is stripped automatically so proper citation never raises the score.
- **Similarity detection** — sentences are segmented and matched against a reference
  corpus using overlapping 4-word **shingles** (verbatim) and **term-frequency cosine**
  (paraphrase), with each flagged passage reported next to its source.
- **AI-writing heuristics** — burstiness (sentence-length variation), stock-phrase
  density, and lexical diversity produce an advisory 0-100 score with reasons listed.
- **Banded report** — GREEN (≤ 20% similarity) / AMBER (≤ 32%) / RED, with every match
  highlighted and an explanation of the banding.
- **Hash-chained audit log** — every action (signup, upload, decision, certificate,
  verification) is appended to a tamper-evident chain where each entry hashes the previous.
- **QR-verifiable certificates** — approved work gets a certificate ID and QR code;
  anyone can verify it at the public `/verify/{cert_id}` endpoint, which never exposes
  the document, only the public record.

## Architecture

```
backend/                 FastAPI service (Python)
  app/
    main.py            API + serves the frontend at / and /ui
    models.py          SQLAlchemy models (User, CorpusDoc, Submission, Certificate, AuditEntry)
    audit.py           hash-chained audit log (SHA-256)
    auth.py            bcrypt + JWT
    certificates.py    certificate issuance + QR
    engine/
      parser.py        text extraction, references stripping
      segmentation.py  sentences, shingles, TF vectors, cosine/jaccard
      similarity.py    verbatim + paraphrase matching
      ai_writing.py    AI-writing heuristics
      scoring.py       banding
  tests/              engine + API test suite
  seed.py             demo reviewer + reference corpus
  requirements.txt
  pytest.ini

frontend/               Single-page app (vanilla JS, no build step)
  index.html           served by the backend at /, or deployed standalone
                       (GitHub Pages / Netlify / any static host) — set the
                       backend's base URL in the header field
```

The frontend and backend are fully decoupled: the SPA talks to the API over
HTTP with CORS enabled, so each can be deployed and scaled independently.

## Deployment

- **Frontend (static)**: live at https://morelucks.github.io/originality-verify/
  (built from `frontend/` on `master` via GitHub Pages). On first use, paste your
  API's base URL into the "API base URL" field in the header and click **Set API**.
  Any other static host (Netlify, Vercel, Cloudflare Pages) can serve
  `frontend/index.html` the same way.
- **API**: the frontend is also served by the API itself at `/` and `/ui`, so
  one deployment gives you both, pre-wired with the same-origin default.
  - **Render** (what Intelliscan itself uses): the repo has a `render.yaml`;
    create a new Web Service pointing at the repo and it configures itself.
    Set a generated `JWT_SECRET`; upgrade `DATABASE_URL` to managed Postgres
    for anything beyond a demo.
  - **Docker**: `docker build -t originality-verify . && docker run -p 8000:8000 -e JWT_SECRET=$(openssl rand -hex 32) originality-verify`
- **CI**: GitHub Actions runs the full test suite on every push
  (`.github/workflows/ci.yml`).

## Quick start

```bash
git clone https://github.com/morelucks/originality-verify.git
cd originality-verify/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# optional demo reviewer + corpus
python seed.py

uvicorn app.main:app --reload
```

Swagger docs at `http://localhost:8000/docs`; the frontend is served at
`http://localhost:8000/` (and `/ui`).

## API walkthrough

```bash
# student signs up (gets a JWT)
curl -X POST http://localhost:8000/auth/signup \
  -d "email=me@example.edu&password=pw123456&full_name=Jane Doe&institution=Demo University"

# reviewer seeds the reference corpus
curl -X POST http://localhost:8000/corpus -H "Authorization: Bearer $REVIEWER_TOKEN" \
  -d "title=My Source Paper&text=... text of the source ..."

# student uploads a document
curl -X POST http://localhost:8000/submissions -H "Authorization: Bearer $STUDENT_TOKEN" \
  -F "file=@thesis.txt"

# read the banded report
curl http://localhost:8000/submissions/1/report -H "Authorization: Bearer $STUDENT_TOKEN"

# reviewer approves (GREEN/AMBER only) -> certificate issued
curl -X POST http://localhost:8000/submissions/1/decision \
  -H "Authorization: Bearer $REVIEWER_TOKEN" -d "decision=approve"

# anyone can verify the certificate, no auth needed
curl http://localhost:8000/verify/ISV-XXXXXXXX
```

## Tests

```bash
cd backend && pytest -q
```

Covers the engine (verbatim, paraphrase, no-match, bands, AI heuristics) and the API
(signup/login, upload+analysis, report, review queue, approval, certificate verification,
audit-chain integrity, authorization rules, RED cannot be approved).

## Honest limits (same as the real thing)

- A GREEN result means no significant match was found in the sources available, not
  that none exists anywhere.
- Similarity is not plagiarism — quoted and cited material can match; that's why a
  human reviews AMBER cases.
- AI-writing detection is probabilistic and advisory by default.

## License

MIT
