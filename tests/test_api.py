"""API behaviour, run against SQLite with the D1 schema."""

import base64
import json
import time

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient

from jobfraud import api, auth
from jobfraud.db import SQLite
from ml import ROOT

SCAM = {
    "title": "Data Entry Clerk - Work From Home",
    "description": "Earn $5,000 weekly from home. Email hr.jobs@example.com with your bank details.",
    "telecommuting": True, "has_company_logo": False, "has_questions": False,
}


def add_job(db, job_id, title, **extra):
    row = {"id": job_id, "title": title, "description": f"About {title}", "label": 0, **extra}
    cols = ", ".join(row)
    db.conn.execute(f"INSERT INTO jobs ({cols}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    db.conn.commit()


class Env:
    ADMIN_EMAIL = "admin@example.org"
    ADMIN_PASSWORD = "correct horse"


@pytest.fixture
def db():
    db = SQLite()
    db.executescript((ROOT / "migrations/0001_init.sql").read_text())
    add_job(db, 1, "Backend Engineer", location="US, NY, New York", employment_type="Full-time")
    add_job(db, 2, "Remote Customer Service", telecommuting=1, label=1, employment_type="Part-time")
    return db


@pytest.fixture
def client(db):
    user = {"id": "user_a"}
    api.app.dependency_overrides = {
        api.get_db: lambda: db,
        api.get_env: lambda: Env,
        api.current_user: lambda: user["id"],
    }
    c = TestClient(api.app)
    c.user = user
    yield c
    api.app.dependency_overrides = {}


def admin_headers(client):
    r = client.post("/api/admin/login", json={"email": "Admin@Example.org ", "password": "correct horse"})
    assert r.status_code == 200
    return {"authorization": f"Bearer {r.json()['token']}"}


def test_only_random_forest_metrics_are_served(client):
    assert list(client.get("/api/metrics").json()["models"]) == ["rf"]


def test_predict_ignores_a_model_choice(client):
    r = client.post("/api/predict?model=nb", json=SCAM).json()
    assert "model_used" not in r and r["risk_category"] == "high"


def test_analyses_are_scoped_to_their_user(client):
    a = client.post("/api/predict", json={**SCAM, "company_name": "Acme"}).json()
    assert a["company"] == "Acme" and a["risk_category"] in {"low", "medium", "high"}
    assert [x["id"] for x in client.get("/api/analyses").json()] == [a["id"]]
    assert client.get(f"/api/analyses/{a['id']}").json()["posting"]["title"] == SCAM["title"]

    client.user["id"] = "user_b"
    assert client.get("/api/analyses").json() == []
    assert client.get(f"/api/analyses/{a['id']}").status_code == 404
    assert client.post("/api/reports", json={"analysis_id": a["id"], "reason": "other"}).status_code == 404


def test_job_listing_search_detail_and_apply(client):
    jobs = client.get("/api/jobs").json()
    assert jobs["total"] == 2 and "label" not in jobs["items"][0]
    assert [j["id"] for j in client.get("/api/jobs?q=new+york").json()["items"]] == [1]
    assert [j["id"] for j in client.get("/api/jobs?remote=true").json()["items"]] == [2]

    assert client.post("/api/jobs/2/apply").status_code == 200
    assert client.post("/api/jobs/2/apply").status_code == 200  # applying twice is fine
    assert [j["id"] for j in client.get("/api/jobs?applied=true").json()["items"]] == [2]
    detail = client.get("/api/jobs/2").json()
    assert detail["applied_at"] and detail["analysis"] is None and "label" not in detail

    client.user["id"] = "user_b"
    assert client.get("/api/jobs?applied=true").json()["total"] == 0
    assert client.get("/api/jobs/99").status_code == 404


def test_analysing_a_job_uses_its_fields(client):
    a = client.post("/api/jobs/1/analyse").json()
    assert a["job_id"] == 1 and a["title"] == "Backend Engineer"
    assert client.get("/api/jobs/1").json()["analysis"]["id"] == a["id"]


def test_report_reaches_admin_and_survives_clearing_history(client):
    reported = client.post("/api/jobs/2/analyse").json()
    other = client.post("/api/predict", json=SCAM).json()
    body = {"analysis_id": reported["id"], "reason": "asks_for_money", "reporter_email": "a@example.com"}
    assert client.post("/api/reports", json=body).status_code == 201
    assert client.post("/api/reports", json=body).status_code == 201  # no duplicate

    assert client.delete("/api/analyses").json() == {"deleted": 1, "kept": 1}
    assert [a["id"] for a in client.get("/api/analyses").json()] == [reported["id"]]
    assert client.get("/api/analyses").json()[0]["reported"] is True
    assert other["id"] != reported["id"]

    assert client.get("/api/admin/reports").status_code == 401
    headers = admin_headers(client)
    data = client.get("/api/admin/reports", headers=headers).json()
    assert data["counts"] == {"open": 1}
    item = data["items"][0]
    assert item["title"] == "Remote Customer Service" and item["label"] == "fraudulent"
    assert item["reason"] == "asks_for_money" and item["times_reported"] == 1

    assert client.patch(f"/api/admin/reports/{item['id']}", json={"status": "confirmed"},
                        headers=headers).status_code == 200
    assert client.get("/api/admin/reports?status=open", headers=headers).json()["items"] == []
    assert client.post("/api/admin/logout", headers=headers).status_code == 200
    assert client.get("/api/admin/reports", headers=headers).status_code == 401


def test_admin_login_rejects_wrong_password(client):
    r = client.post("/api/admin/login", json={"email": "admin@example.org", "password": "nope"})
    assert r.status_code == 401


def test_admin_login_is_closed_when_not_configured():
    assert not auth.check_admin_login("", "", "", "")


# ---------- Clerk session tokens ----------

def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@pytest.fixture(scope="module")
def keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nums = key.public_key().public_numbers()
    jwk = {"kty": "RSA", "kid": "k1", "n": b64url(nums.n.to_bytes(256, "big")), "e": b64url(b"\x01\x00\x01")}
    return key, {"keys": [jwk]}


ISSUER = "https://clerk.example.dev"
PK = "pk_test_" + base64.b64encode(b"clerk.example.dev$").decode()


def make_token(key, kid="k1", **claims):
    now = int(time.time())
    body = {"sub": "user_123", "iss": ISSUER, "exp": now + 60, "nbf": now - 5, **claims}
    signing = f"{b64url(json.dumps({'alg': 'RS256', 'kid': kid}).encode())}.{b64url(json.dumps(body).encode())}"
    sig = key.sign(signing.encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{signing}.{b64url(sig)}"


def test_publishable_key_gives_frontend_api():
    assert auth.frontend_api(PK) == "clerk.example.dev"
    with pytest.raises(auth.AuthError):
        auth.frontend_api("pk_test_bm90LWEta2V5")


def test_valid_token_is_accepted(keypair):
    key, jwks = keypair
    claims = auth.verify_jwt(make_token(key), jwks, issuer=ISSUER)
    assert claims["sub"] == "user_123"


@pytest.mark.parametrize("change, message", [
    ({"exp": 1}, "token expired"),
    ({"iss": "https://evil.example"}, "wrong issuer"),
    ({"azp": "https://evil.example"}, "another site"),
])
def test_bad_claims_are_rejected(keypair, change, message):
    key, jwks = keypair
    with pytest.raises(auth.AuthError, match=message):
        auth.verify_jwt(make_token(key, **change), jwks, issuer=ISSUER,
                        authorized_parties=["https://app.example"])


def test_tampered_token_is_rejected(keypair):
    key, jwks = keypair
    head, body, sig = make_token(key).split(".")
    forged = b64url(json.dumps({"sub": "admin", "iss": ISSUER, "exp": time.time() + 60}).encode())
    with pytest.raises(auth.AuthError, match="bad signature"):
        auth.verify_jwt(f"{head}.{forged}.{sig}", jwks, issuer=ISSUER)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(auth.AuthError, match="bad signature"):
        auth.verify_jwt(make_token(other), jwks, issuer=ISSUER)


def test_verifier_refetches_keys_after_rotation(keypair):
    key, jwks = keypair
    calls = []

    async def fetch(url):
        calls.append(url)
        return {"keys": []} if len(calls) == 1 else jwks

    import asyncio
    verifier = auth.ClerkVerifier(PK, fetch)
    assert asyncio.run(verifier.verify(make_token(key)))["sub"] == "user_123"
    assert calls == ["https://clerk.example.dev/.well-known/jwks.json"] * 2


def test_api_requires_a_token(db):
    api.app.dependency_overrides = {api.get_db: lambda: db, api.get_env: lambda: type("E", (), {"CLERK_PUBLISHABLE_KEY": PK})}
    try:
        r = TestClient(api.app).get("/api/analyses")
        assert r.status_code == 401
    finally:
        api.app.dependency_overrides = {}
