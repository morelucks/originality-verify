"""Seed demo data: a reviewer account and reference-corpus documents."""
from app.database import SessionLocal, engine, Base
from app.models import User, CorpusDoc
from app import audit
from app.auth import hash_password

Base.metadata.create_all(bind=engine)
db = SessionLocal()

if not db.query(User).filter_by(email="reviewer@example.edu").first():
    db.add(User(email="reviewer@example.edu", password_hash=hash_password("review-pass"),
                full_name="Demo Reviewer", role="reviewer", institution="Demo University"))
    audit.append_audit(db, "system", "seed", {"created": "reviewer@example.edu"})

corpus_docs = [
    ("A Survey of Machine Learning Applications in Agriculture",
     "Machine learning has transformed modern agricultural practice in the last decade. "
     "Precision farming uses sensor data to decide when and where to irrigate fields. "
     "Crop yield prediction models trained on historical weather and soil data now guide "
     "planting decisions across sub-Saharan Africa. Farmers who adopt these techniques "
     "report measurable gains in productivity and reduced input waste. "
     "Challenges remain in data availability and model transferability between regions."),
    ("An Introduction to Mobile Money in West Africa",
     "Mobile money has become the dominant payment rail in much of West Africa. "
     "Services launched first in Kenya and spread quickly to Nigeria and Ghana. "
     "Agent networks allow users without bank accounts to deposit and withdraw cash. "
     "Interoperability between telcos remains a policy challenge for regulators. "
     "Studies show rural adoption lags urban adoption by a wide margin. "
     "The next phase of growth depends on merchant payments rather than transfers."),
    ("Undergraduate Project: Renewable Energy Adoption in Nigeria",
     "This study examines the adoption of solar home systems among households in Nigeria. "
     "We surveyed 300 households across three states in the north of the country. "
     "Results show that cost, not awareness, is the primary barrier to adoption. "
     "Government subsidies have had limited effect on uptake in rural areas. "
     "We recommend targeted financing schemes to overcome the cost barrier. "
     "Future work should examine the role of cooperative purchasing groups."),
]
existing_titles = {d.title for d in db.query(CorpusDoc).all()}
for title, text in corpus_docs:
    if title not in existing_titles:
        db.add(CorpusDoc(title=title, text=text, institution="Demo University"))
audit.append_audit(db, "system", "seed", {"corpus_docs_added": len(corpus_docs)})

db.commit()
print("Seed complete. Reviewer login: reviewer@example.edu / review-pass")
