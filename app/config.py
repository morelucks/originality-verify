import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
QR_DIR = DATA_DIR / "qr"
for d in (DATA_DIR, UPLOADS_DIR, QR_DIR):
    d.mkdir(parents=True, exist_ok=True)

DB_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DATA_DIR / 'app.db'}")
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-secret-change-me")
JWT_ALG = "HS256"
JWT_EXP_MIN = 12 * 60

SIMILARITY_THRESHOLD = 20.0   # percent, GREEN at or below
AMBER_MARGIN = 12.0           # AMBER up to threshold + 12
AI_THRESHOLD = 80.0           # advisory by default

VERBATIM_SHINGLE_OVERLAP = 0.5
PARAPHRASE_COSINE = 0.60
PARAPHRASE_CONTAINMENT = 0.40
SHINGLE_SIZE = 4
