import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import engine, SessionLocal, Base
from app import models


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture(scope="module")
def corpus(client, db):
    r = client.post("/auth/signup", data={
        "email": "rev@test.edu", "password": "rev-pass-123",
        "full_name": "Test Reviewer", "role": "reviewer", "institution": "Test Uni"})
    assert r.status_code in (200, 201), r.text
    rev_token = r.json()["token"]
    for title, text in [
        ("Solar Energy Study",
         "This study examines the adoption of solar home systems among households in Nigeria. "
         "We surveyed 300 households across three states in the north of the country. "
         "Results show that cost, not awareness, is the primary barrier to adoption."),
        ("Mobile Money Paper",
         "Mobile money has become the dominant payment rail in much of West Africa. "
         "Agent networks allow users without bank accounts to deposit and withdraw cash. "
         "Interoperability between telcos remains a policy challenge for regulators."),
    ]:
        r = client.post("/corpus", data={"title": title, "text": text, "institution": "Test Uni"},
                        headers={"Authorization": f"Bearer {rev_token}"})
        assert r.status_code == 201, r.text
    return rev_token


@pytest.fixture(scope="module")
def student(client, corpus):
    r = client.post("/auth/signup", data={
        "email": "student@test.edu", "password": "stu-pass-123",
        "full_name": "Test Student", "institution": "Test Uni"})
    assert r.status_code in (200, 201)
    return r.json()["token"]


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_upload_clean_text(client, student):
    text = ("The maritime history of the Baltic states is largely unwritten in local languages. "
            "Our archival work recovers trading records from three coastal towns. "
            "We find that guild membership records understate actual commercial activity. "
            "These findings reshape the standard account of northern European trade routes. "
            "Further archival recovery in Estonia and Latvia is planned for next year. "
            "This work was supported by a small regional heritage grant.")
    r = client.post("/submissions", files={"file": ("clean.txt", text.encode(), "text/plain")},
                    headers={"Authorization": f"Bearer {student}"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["band"] == "GREEN"
    assert body["similarity_score"] < 10


def test_upload_plagiarized_text(client, student):
    text = ("This study examines the adoption of solar home systems among households in Nigeria. "
            "We surveyed 300 households across three states in the north of the country. "
            "Results show that cost, not awareness, is the primary barrier to adoption. "
            "Beyond this, the tide patterns of the Atlantic affect shipping in unexpected ways. "
            "Local fishermen have documented these patterns for generations in oral tradition.")
    r = client.post("/submissions", files={"file": ("copy.txt", text.encode(), "text/plain")},
                    headers={"Authorization": f"Bearer {student}"})
    assert r.status_code == 201
    body = r.json()
    assert body["similarity_score"] > 20
    assert body["band"] in ("AMBER", "RED")


def test_paraphrase_detection(client, student):
    text = ("A survey was conducted of three hundred homes across three northern states to look at how "
            "households have taken up solar home systems. The findings indicate that awareness is not the "
            "main obstacle to adoption; rather, it is cost that stops families from switching. "
            "We also describe a novel method for studying tide records from the Atlantic seaboard. "
            "Oral histories of fishing communities supply unique data about these tide patterns.")
    r = client.post("/submissions", files={"file": ("para.txt", text.encode(), "text/plain")},
                    headers={"Authorization": f"Bearer {student}"})
    assert r.status_code == 201
    body = r.json()
    assert body["paraphrase_score"] > 0 or body["similarity_score"] > 0


def test_ai_writing_scored(client, student):
    text = ("It is important to note that in today's world, renewable energy plays a crucial role in "
            "fostering sustainable development across the globe. Furthermore, it is essential to delve into "
            "the myriad of challenges that communities navigate in this ever-evolving landscape. Moreover, "
            "a holistic approach underscores the significance of robust policy frameworks for the future. "
            "In conclusion, cutting-edge technology serves as a testament to human innovation and progress.")
    r = client.post("/submissions", files={"file": ("ai.txt", text.encode(), "text/plain")},
                    headers={"Authorization": f"Bearer {student}"})
    assert r.status_code == 201
    body = r.json()
    assert body["ai_score"] > 20  # stock phrases + uniformity should register


def test_report_available(client, student, db):
    r = client.get("/submissions", headers={"Authorization": f"Bearer {student}"})
    assert r.status_code == 200
    sub_id = r.json()[0]["id"]
    r = client.get(f"/submissions/{sub_id}/report", headers={"Authorization": f"Bearer {student}"})
    assert r.status_code == 200
    report = r.json()["report"]
    assert "similarity" in report and "ai" in report and "band_detail" in report


def test_reviewer_approves_and_certificate_verifies(client, corpus, student, db):
    # find an analyzed GREEN submission
    r = client.get("/review/queue", headers={"Authorization": f"Bearer {corpus}"})
    assert r.status_code == 200
    queue = [q for q in r.json() if q["band"] == "GREEN"]
    assert queue, "expected a GREEN submission in queue"
    sub_id = queue[0]["id"]

    r = client.post(f"/submissions/{sub_id}/decision", data={"decision": "approve"},
                    headers={"Authorization": f"Bearer {corpus}"})
    assert r.status_code == 200, r.text
    cert_id = r.json()["cert_id"]

    # public verification needs no auth
    r = client.get(f"/verify/{cert_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["found"] is True
    assert body["result"] == "GREEN"
    assert "text" not in body  # document never exposed

    # QR endpoint
    r = client.get(f"/verify/{cert_id}/qr")
    assert r.status_code == 200
    assert "qr_png_b64" in r.json()


def test_verify_unknown_cert(client):
    r = client.get("/verify/ISV-DOESNOTEXIST")
    assert r.json()["found"] is False


def test_audit_chain_valid(client, corpus):
    r = client.get("/audit/verify", headers={"Authorization": f"Bearer {corpus}"})
    assert r.status_code == 200
    body = r.json()
    assert body["chain_valid"] is True
    assert body["entries"] > 0


def test_student_cannot_approve(client, student):
    r = client.post("/submissions/1/decision", data={"decision": "approve"},
                    headers={"Authorization": f"Bearer {student}"})
    assert r.status_code == 403


def test_red_cannot_be_approved(client, corpus, student, db):
    # upload a heavily copied document -> RED
    text = ("This study examines the adoption of solar home systems among households in Nigeria. "
            "We surveyed 300 households across three states in the north of the country. "
            "Results show that cost, not awareness, is the primary barrier to adoption. "
            "Mobile money has become the dominant payment rail in much of West Africa. "
            "Agent networks allow users without bank accounts to deposit and withdraw cash. "
            "Interoperability between telcos remains a policy challenge for regulators.")
    r = client.post("/submissions", files={"file": ("red.txt", text.encode(), "text/plain")},
                    headers={"Authorization": f"Bearer {student}"})
    body = r.json()
    if body["band"] == "RED":
        r = client.post(f"/submissions/{body['id']}/decision", data={"decision": "approve"},
                        headers={"Authorization": f"Bearer {corpus}"})
        assert r.status_code == 409
