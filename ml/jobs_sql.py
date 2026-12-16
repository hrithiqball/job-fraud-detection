"""Build the Job Applications listings from the EMSCAD CSV.   uv run python -m ml.jobs_sql

Writes data/processed/jobs.sql, which loads every distinct posting into D1:

    uv run pywrangler d1 execute DB --local --file data/processed/jobs.sql    (or --remote)

Reposted ads are dropped the same way ml.clean drops them, so a job shows up once.
"""

import html
import re

import pandas as pd

from jobfraud.preprocess import clean_posting, combine_text
from ml import ROOT
from ml.clean import RAW, fingerprint, to_binary

OUT = ROOT / "data/processed/jobs.sql"
TEXT = (
    "title", "location", "department", "salary_range", "company_profile", "description",
    "requirements", "benefits", "employment_type", "required_experience", "required_education",
    "industry", "function",
)
FLAGS = ("telecommuting", "has_company_logo", "has_questions")

_BREAK = re.compile(r"<\s*(?:br|/p|/li|/h\d|/div)\s*/?>", re.I)
_ITEM = re.compile(r"<\s*li[^>]*>", re.I)
_TAG = re.compile(r"<[^>]{0,2000}>")
_BLANKS = re.compile(r"\n\s*\n\s*\n+")
_SPACES = re.compile(r"[ \t\xa0]+")
_GAP_BEFORE_BULLET = re.compile(r"\n\n+(?=• )")


def display_text(value: str) -> str:
    """Readable plain text for the listing page: keeps line breaks and bullets, drops tags."""
    text = _ITEM.sub("\n• ", _BREAK.sub("\n", value or ""))
    text = html.unescape(_TAG.sub(" ", text))
    lines = (_SPACES.sub(" ", line).strip() for line in text.replace("\r", "\n").split("\n"))
    text = _BLANKS.sub("\n\n", "\n".join(lines)).strip()
    return _GAP_BEFORE_BULLET.sub("\n", text)


def sql_value(value) -> str:
    if isinstance(value, (int,)) and not isinstance(value, bool):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def build(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw.rename(columns=lambda c: c.strip().lower().replace(" ", "_").replace("-", "_"))
    for col in (*FLAGS, "fraudulent"):
        raw[col] = to_binary(raw[col])
    for col in TEXT:
        if col not in raw:
            raw[col] = ""
    keys = [fingerprint(combine_text(clean_posting(r))) for r in raw.to_dict("records")]
    raw = raw[~pd.Series(keys, index=raw.index).duplicated()]
    out = pd.DataFrame({col: raw[col].map(display_text) for col in TEXT})
    for col in FLAGS:
        out[col] = raw[col]
    out["label"] = raw["fraudulent"]
    out.insert(0, "id", pd.to_numeric(raw["job_id"], errors="coerce").fillna(0).astype(int).to_numpy()
               if "job_id" in raw else range(1, len(raw) + 1))
    if out["id"].duplicated().any() or (out["id"] <= 0).any():
        out["id"] = range(1, len(out) + 1)
    return out[out["title"].str.len() > 0].reset_index(drop=True)


def to_sql(jobs: pd.DataFrame) -> str:
    """Upserts, so re-running keeps users' applications and analyses linked to their jobs."""
    cols = list(jobs.columns)
    update = ", ".join(f"{c} = excluded.{c}" for c in cols if c != "id")
    lines = []
    for row in jobs.itertuples(index=False):
        values = ", ".join(sql_value(int(v) if col in (*FLAGS, "label", "id") else v)
                           for col, v in zip(cols, row))
        lines.append(f"INSERT INTO jobs ({', '.join(cols)}) VALUES ({values}) "
                     f"ON CONFLICT (id) DO UPDATE SET {update};")
    return "\n".join(lines) + "\n"


def main():
    jobs = build(pd.read_csv(RAW, dtype=str, keep_default_na=False))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(to_sql(jobs))
    print(f"{OUT.relative_to(ROOT)}: {len(jobs):,} jobs, {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
