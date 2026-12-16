-- Cloudflare D1 schema.   uv run pywrangler d1 migrations apply DB --local   (or --remote)

-- Job listings from EMSCAD, loaded by `uv run python -m ml.jobs_sql`.
-- `label` is the EMSCAD ground truth. Only the admin dashboard ever shows it.
CREATE TABLE jobs (
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  location TEXT NOT NULL DEFAULT '',
  department TEXT NOT NULL DEFAULT '',
  salary_range TEXT NOT NULL DEFAULT '',
  company_profile TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  requirements TEXT NOT NULL DEFAULT '',
  benefits TEXT NOT NULL DEFAULT '',
  telecommuting INTEGER NOT NULL DEFAULT 0,
  has_company_logo INTEGER NOT NULL DEFAULT 0,
  has_questions INTEGER NOT NULL DEFAULT 0,
  employment_type TEXT NOT NULL DEFAULT '',
  required_experience TEXT NOT NULL DEFAULT '',
  required_education TEXT NOT NULL DEFAULT '',
  industry TEXT NOT NULL DEFAULT '',
  function TEXT NOT NULL DEFAULT '',
  label INTEGER
);

-- Every analysis belongs to one signed-in Clerk user (user_id = the token's `sub`).
CREATE TABLE analyses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  job_id INTEGER REFERENCES jobs(id),
  title TEXT NOT NULL,
  company TEXT NOT NULL DEFAULT '',
  posting TEXT NOT NULL,              -- JSON of the fields that were scored
  fraud_probability REAL NOT NULL,
  risk_category TEXT NOT NULL,
  raises_risk TEXT NOT NULL,          -- JSON list
  lowers_risk TEXT NOT NULL,          -- JSON list
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX analyses_user ON analyses(user_id, created_at DESC);

CREATE TABLE applications (
  user_id TEXT NOT NULL,
  job_id INTEGER NOT NULL REFERENCES jobs(id),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
  PRIMARY KEY (user_id, job_id)
);

-- A report is about one analysed posting. One report per user per analysis.
CREATE TABLE reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  reporter_email TEXT NOT NULL DEFAULT '',
  analysis_id INTEGER NOT NULL REFERENCES analyses(id),
  job_id INTEGER REFERENCES jobs(id),
  reason TEXT NOT NULL,
  details TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open',  -- open, confirmed, dismissed
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
  UNIQUE (user_id, analysis_id)
);
CREATE INDEX reports_status ON reports(status, created_at DESC);

CREATE TABLE admin_sessions (
  token_hash TEXT PRIMARY KEY,
  expires_at INTEGER NOT NULL
);
