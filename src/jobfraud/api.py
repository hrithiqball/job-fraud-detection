"""The HTTP API: scoring, per-user history, job listings, reports and the admin view.

Kept free of Worker-only imports so the tests can run it with FastAPI's TestClient.
src/entry.py connects it to the Worker runtime.
"""

import json
import time
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from . import auth
from .db import D1
from .model import FraudModel

# Loaded at import time, so it is part of the deploy-time snapshot, not each request.
MODEL = FraudModel((Path(__file__).parent / "model.bin").read_bytes())
PAGE_SIZE = 20

app = FastAPI(title="Fraudulent Job Posting System")


# ---------- settings, database and sign-in ----------

def get_env(request: Request):
    return request.scope.get("env")


def setting(env, name: str) -> str:
    value = getattr(env, name, None) if env is not None else None
    return value if isinstance(value, str) else ""


def get_db(env=Depends(get_env)):
    db = getattr(env, "DB", None) if env is not None else None
    if db is None:
        raise HTTPException(500, "The D1 database binding `DB` is not configured.")
    return D1(db)


async def _fetch_json(url: str) -> dict:
    from workers import fetch  # Worker runtime only

    response = await fetch(url)
    if response.status != 200:
        raise auth.AuthError(f"couldn't load Clerk keys (HTTP {response.status})")
    return json.loads(await response.text())


_verifiers: dict[tuple, auth.ClerkVerifier] = {}


def get_verifier(env=Depends(get_env)) -> auth.ClerkVerifier:
    key = setting(env, "CLERK_PUBLISHABLE_KEY")
    if not key:
        raise HTTPException(500, "CLERK_PUBLISHABLE_KEY is not configured.")
    parties = tuple(p.strip() for p in setting(env, "CLERK_AUTHORIZED_PARTIES").split(",") if p.strip())
    if (key, parties) not in _verifiers:
        _verifiers[(key, parties)] = auth.ClerkVerifier(key, _fetch_json, parties)
    return _verifiers[(key, parties)]


def bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(401, "Sign in to continue.")
    return header[7:].strip()


async def current_user(request: Request, verifier: auth.ClerkVerifier = Depends(get_verifier)) -> str:
    """The signed-in Clerk user's id."""
    try:
        claims = await verifier.verify(bearer(request))
    except auth.AuthError as e:
        raise HTTPException(401, f"Your session is not valid ({e}). Sign in again.") from e
    return claims["sub"]


async def current_admin(request: Request, db: D1 = Depends(get_db)) -> None:
    row = await db.first("SELECT expires_at FROM admin_sessions WHERE token_hash = ?",
                         auth.hash_token(bearer(request)))
    if row is None or row["expires_at"] < time.time():
        raise HTTPException(401, "Admin session expired. Sign in again.")


# ---------- schemas ----------

class JobPosting(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(min_length=1, max_length=30_000)
    company_profile: str = Field("", max_length=30_000)
    requirements: str = Field("", max_length=30_000)
    benefits: str = Field("", max_length=30_000)
    employment_type: str = Field("", max_length=100)
    required_experience: str = Field("", max_length=100)
    required_education: str = Field("", max_length=100)
    function: str = Field("", max_length=100)
    industry: str = Field("", max_length=200)
    salary_range: str = Field("", max_length=100)
    # Required on purpose: a silent default would shift the fraud score.
    telecommuting: bool
    has_company_logo: bool
    has_questions: bool


class AnalyseRequest(JobPosting):
    company_name: str = Field("", max_length=200)  # for the user's history only, not scored


class Prediction(BaseModel):
    fraud_probability: float
    risk_category: Literal["low", "medium", "high"]
    is_fraudulent: bool
    raises_risk: list[str]
    lowers_risk: list[str]


class Analysis(Prediction):
    id: int
    job_id: int | None
    title: str
    company: str
    created_at: str
    reported: bool = False


class ReportRequest(BaseModel):
    analysis_id: int
    reason: Literal["fake_company", "asks_for_money", "personal_details", "too_good", "other"]
    details: str = Field("", max_length=2000)
    reporter_email: str = Field("", max_length=320)


class AdminLogin(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class ReportStatus(BaseModel):
    status: Literal["open", "confirmed", "dismissed"]


JOB_FIELDS = (
    "title", "location", "department", "salary_range", "company_profile", "description",
    "requirements", "benefits", "telecommuting", "has_company_logo", "has_questions",
    "employment_type", "required_experience", "required_education", "industry", "function",
)
POSTING_FIELDS = tuple(JobPosting.model_fields)


# ---------- helpers ----------

def analysis_out(row: dict) -> Analysis:
    probability = row["fraud_probability"]
    return Analysis(
        id=row["id"], job_id=row["job_id"], title=row["title"], company=row["company"],
        created_at=row["created_at"], fraud_probability=probability,
        risk_category=row["risk_category"], is_fraudulent=probability >= 0.5,
        raises_risk=json.loads(row["raises_risk"]), lowers_risk=json.loads(row["lowers_risk"]),
        reported=bool(row.get("reported")),
    )


ANALYSIS_SELECT = """
    SELECT a.*, EXISTS (SELECT 1 FROM reports r WHERE r.analysis_id = a.id) AS reported
    FROM analyses a
"""


async def save_analysis(db: D1, user: str, posting: dict, company: str, job_id: int | None) -> Analysis:
    result = MODEL.predict(posting)
    meta = await db.run(
        """INSERT INTO analyses (user_id, job_id, title, company, posting, fraud_probability,
                                 risk_category, raises_risk, lowers_risk)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        user, job_id, posting["title"], company, json.dumps(posting),
        result["fraud_probability"], result["risk_category"],
        json.dumps(result["raises_risk"]), json.dumps(result["lowers_risk"]),
    )
    row = await db.first(f"{ANALYSIS_SELECT} WHERE a.id = ?", meta["last_row_id"])
    return analysis_out(row)


def job_posting(job: dict) -> dict:
    """A job listing row -> the fields the model scores."""
    posting = {f: job[f] for f in POSTING_FIELDS}
    for flag in ("telecommuting", "has_company_logo", "has_questions"):
        posting[flag] = bool(posting[flag])
    return posting


async def get_job(db: D1, job_id: int) -> dict:
    job = await db.first(f"SELECT id, {', '.join(JOB_FIELDS)} FROM jobs WHERE id = ?", job_id)
    if job is None:
        raise HTTPException(404, "Job not found.")
    return job


# ---------- public ----------

@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/metrics")
async def metrics():
    return MODEL.info


# ---------- analyse a pasted posting ----------

@app.post("/api/predict")
async def predict(body: AnalyseRequest, user: str = Depends(current_user), db: D1 = Depends(get_db)) -> Analysis:
    posting = body.model_dump(include=set(POSTING_FIELDS))
    return await save_analysis(db, user, posting, body.company_name.strip(), None)


@app.get("/api/analyses")
async def list_analyses(user: str = Depends(current_user), db: D1 = Depends(get_db)) -> list[Analysis]:
    rows = await db.all(f"{ANALYSIS_SELECT} WHERE a.user_id = ? ORDER BY a.id DESC LIMIT 500", user)
    return [analysis_out(r) for r in rows]


@app.get("/api/analyses/{analysis_id}")
async def get_analysis(analysis_id: int, user: str = Depends(current_user), db: D1 = Depends(get_db)):
    row = await db.first(f"{ANALYSIS_SELECT} WHERE a.id = ? AND a.user_id = ?", analysis_id, user)
    if row is None:
        raise HTTPException(404, "Analysis not found.")
    return {**analysis_out(row).model_dump(), "posting": json.loads(row["posting"])}


@app.delete("/api/analyses")
async def clear_analyses(user: str = Depends(current_user), db: D1 = Depends(get_db)):
    """Reported analyses are kept: the admin still needs them."""
    meta = await db.run(
        """DELETE FROM analyses WHERE user_id = ?
           AND NOT EXISTS (SELECT 1 FROM reports r WHERE r.analysis_id = analyses.id)""", user)
    kept = await db.first("SELECT COUNT(*) AS n FROM analyses WHERE user_id = ?", user)
    return {"deleted": meta.get("changes", 0), "kept": kept["n"]}


# ---------- job listings ----------

@app.get("/api/jobs")
async def list_jobs(
    q: str = Query("", max_length=200),
    employment_type: str = Query("", max_length=100),
    remote: bool = False,
    applied: bool = False,
    page: int = Query(1, ge=1, le=10_000),
    user: str = Depends(current_user),
    db: D1 = Depends(get_db),
):
    where, params = [], []
    for word in q.split()[:5]:
        where.append("instr(lower(j.title || ' ' || j.location || ' ' || j.industry || ' ' || "
                     "j.department || ' ' || j.function), lower(?)) > 0")
        params.append(word)
    if employment_type:
        where.append("j.employment_type = ?")
        params.append(employment_type)
    if remote:
        where.append("j.telecommuting = 1")
    if applied:
        where.append("ap.job_id IS NOT NULL")
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    joins = "LEFT JOIN applications ap ON ap.job_id = j.id AND ap.user_id = ?"
    total = await db.first(f"SELECT COUNT(*) AS n FROM jobs j {joins} {clause}", user, *params)
    rows = await db.all(
        f"""SELECT j.id, j.title, j.location, j.department, j.salary_range, j.employment_type,
                   j.required_experience, j.industry, j.function, j.telecommuting, j.has_company_logo,
                   substr(j.description, 1, 220) AS snippet, ap.created_at AS applied_at
            FROM jobs j {joins} {clause}
            ORDER BY j.id LIMIT ? OFFSET ?""",
        user, *params, PAGE_SIZE, (page - 1) * PAGE_SIZE,
    )
    for r in rows:
        r["telecommuting"], r["has_company_logo"] = bool(r["telecommuting"]), bool(r["has_company_logo"])
    return {"total": total["n"], "page": page, "page_size": PAGE_SIZE, "items": rows}


@app.get("/api/jobs/{job_id}")
async def job_detail(job_id: int, user: str = Depends(current_user), db: D1 = Depends(get_db)):
    job = await get_job(db, job_id)
    for flag in ("telecommuting", "has_company_logo", "has_questions"):
        job[flag] = bool(job[flag])
    applied = await db.first("SELECT created_at FROM applications WHERE user_id = ? AND job_id = ?", user, job_id)
    latest = await db.first(
        f"{ANALYSIS_SELECT} WHERE a.user_id = ? AND a.job_id = ? ORDER BY a.id DESC LIMIT 1", user, job_id)
    return {
        **job,
        "applied_at": applied["created_at"] if applied else None,
        "analysis": analysis_out(latest) if latest else None,
    }


@app.post("/api/jobs/{job_id}/analyse")
async def analyse_job(job_id: int, user: str = Depends(current_user), db: D1 = Depends(get_db)) -> Analysis:
    job = await get_job(db, job_id)
    return await save_analysis(db, user, job_posting(job), "", job_id)


@app.post("/api/jobs/{job_id}/apply")
async def apply_job(job_id: int, user: str = Depends(current_user), db: D1 = Depends(get_db)):
    await get_job(db, job_id)
    await db.run("INSERT OR IGNORE INTO applications (user_id, job_id) VALUES (?, ?)", user, job_id)
    row = await db.first("SELECT created_at FROM applications WHERE user_id = ? AND job_id = ?", user, job_id)
    return {"job_id": job_id, "applied_at": row["created_at"]}


# ---------- reports ----------

@app.post("/api/reports", status_code=201)
async def report(body: ReportRequest, user: str = Depends(current_user), db: D1 = Depends(get_db)):
    analysis = await db.first("SELECT id, job_id FROM analyses WHERE id = ? AND user_id = ?",
                              body.analysis_id, user)
    if analysis is None:
        raise HTTPException(404, "Analysis not found.")
    await db.run(
        """INSERT OR IGNORE INTO reports (user_id, reporter_email, analysis_id, job_id, reason, details)
           VALUES (?, ?, ?, ?, ?, ?)""",
        user, body.reporter_email.strip(), analysis["id"], analysis["job_id"], body.reason, body.details.strip(),
    )
    return {"analysis_id": analysis["id"], "reported": True}


# ---------- admin ----------

@app.post("/api/admin/login")
async def admin_login(body: AdminLogin, env=Depends(get_env), db: D1 = Depends(get_db)):
    if not auth.check_admin_login(body.email, body.password,
                                  setting(env, "ADMIN_EMAIL"), setting(env, "ADMIN_PASSWORD")):
        raise HTTPException(401, "Wrong email or password.")
    token, token_hash, expires = auth.new_admin_token()
    await db.run("DELETE FROM admin_sessions WHERE expires_at < ?", int(time.time()))
    await db.run("INSERT INTO admin_sessions (token_hash, expires_at) VALUES (?, ?)", token_hash, expires)
    return {"token": token, "expires_at": expires}


@app.post("/api/admin/logout", dependencies=[Depends(current_admin)])
async def admin_logout(request: Request, db: D1 = Depends(get_db)):
    await db.run("DELETE FROM admin_sessions WHERE token_hash = ?", auth.hash_token(bearer(request)))
    return {"ok": True}


@app.get("/api/admin/reports", dependencies=[Depends(current_admin)])
async def admin_reports(status: Literal["", "open", "confirmed", "dismissed"] = "", db: D1 = Depends(get_db)):
    clause, params = ("WHERE r.status = ?", [status]) if status else ("", [])
    rows = await db.all(
        f"""SELECT r.id, r.user_id, r.reporter_email, r.reason, r.details, r.status, r.created_at,
                   r.analysis_id, r.job_id, a.title, a.company, a.posting, a.fraud_probability,
                   a.risk_category, j.location, j.label,
                   (SELECT COUNT(*) FROM reports r2
                    WHERE r2.analysis_id = r.analysis_id OR r2.job_id = r.job_id) AS times_reported
            FROM reports r
            JOIN analyses a ON a.id = r.analysis_id
            LEFT JOIN jobs j ON j.id = r.job_id
            {clause}
            ORDER BY r.id DESC LIMIT 500""",
        *params,
    )
    for r in rows:
        r["posting"] = json.loads(r["posting"])
        r["label"] = None if r["label"] is None else ("fraudulent" if r["label"] else "legitimate")
    counts = await db.all("SELECT status, COUNT(*) AS n FROM reports GROUP BY status")
    return {"counts": {c["status"]: c["n"] for c in counts}, "items": rows}


@app.patch("/api/admin/reports/{report_id}", dependencies=[Depends(current_admin)])
async def admin_update_report(report_id: int, body: ReportStatus, db: D1 = Depends(get_db)):
    meta = await db.run("UPDATE reports SET status = ? WHERE id = ?", body.status, report_id)
    if not meta.get("changes"):
        raise HTTPException(404, "Report not found.")
    return {"id": report_id, "status": body.status}
