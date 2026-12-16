import pandas as pd

from jobfraud.db import SQLite
from ml import ROOT
from ml.jobs_sql import build, display_text, to_sql


def raw(**overrides):
    row = {
        "job_id": "1", "title": "Sales Lead", "location": "GB, LND, London", "department": "",
        "salary_range": "", "company_profile": "We sell things.", "description": "<p>Sell &amp; grow</p><ul><li>Travel</li></ul>",
        "requirements": "", "benefits": "", "telecommuting": "f", "has_company_logo": "t", "has_questions": "f",
        "employment_type": "Full-time", "required_experience": "", "required_education": "", "industry": "Retail",
        "function": "Sales", "fraudulent": "f", "in_balanced_dataset": "f",
    }
    return {**row, **overrides}


def test_display_text_keeps_lines_and_bullets():
    assert display_text("<p>Sell &amp; grow</p><ul><li>Travel</li><li>Cars</li></ul>") == "Sell & grow\n• Travel\n• Cars"


def test_reposts_are_dropped_and_sql_loads_into_d1():
    df = pd.DataFrame([
        raw(),
        raw(job_id="2", title="SALES LEAD!"),  # the same ad reposted
        raw(job_id="3", title="It's remote", telecommuting="t", fraudulent="t"),
    ])
    jobs = build(df)
    assert list(jobs["id"]) == [1, 3]
    db = SQLite()
    db.executescript((ROOT / "migrations/0001_init.sql").read_text())
    sql = to_sql(jobs)
    db.executescript(sql)
    db.executescript(sql)  # re-running is safe
    rows = db.conn.execute("SELECT id, title, telecommuting, label, description FROM jobs ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [
        (1, "Sales Lead", 0, 0, "Sell & grow\n• Travel"),
        (3, "It's remote", 1, 1, "Sell & grow\n• Travel"),
    ]
