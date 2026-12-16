# Fraudulent Job Posting System

Scores a job posting for fraud with a Random Forest (text and metadata) and sorts it into Low, Medium
or High risk. Users sign in with [Clerk](https://clerk.com), browse EMSCAD job listings, analyse and
apply to jobs, and report suspicious postings to an admin. Training runs offline with scikit-learn.
The API is a FastAPI app on a Cloudflare Python Worker, with data in Cloudflare D1. The frontend is React.

**Live demo:** https://job-fraud-detection.harith-610.workers.dev

## How it works

```
data/raw/DataSet.csv -> ml.clean -> ml.train -> ml.export -> src/jobfraud/model.bin -> Worker
data/raw/DataSet.csv -> ml.jobs_sql -> data/processed/jobs.sql -> D1 `jobs` table (Job Applications tab)
```

| File | Job |
| --- | --- |
| `src/jobfraud/preprocess.py` | Text cleaning and tokenising, shared by training and the Worker |
| `ml/clean.py` | Normalises labels and text, flags missing fields, removes reposted ads |
| `ml/features.py` | TF-IDF (words and two-word phrases) plus one-hot metadata |
| `ml/train.py` | 80:20 stratified split, SMOTE on training rows only, tuning, evaluation |
| `ml/export.py` | Packs the Random Forest into one small binary file |
| `ml/jobs_sql.py` | Turns the EMSCAD CSV into job listings for D1 |
| `src/jobfraud/model.py` | Scores postings in pure Python and explains the score |
| `src/jobfraud/api.py` | The API: scoring, per-user history, jobs, applications, reports, admin |
| `src/jobfraud/auth.py` | Checks Clerk session tokens (RS256, pure Python) and the admin login |
| `migrations/` | D1 schema |
| `web/` | React app: Job Applications, Analyse, History, Model, and `/admin` |

scikit-learn is not shipped to the Worker. `tests/test_model.py` checks that the exported
model gives the same probabilities as scikit-learn on every test posting.

### Who sees what

- Every analysis belongs to the signed-in Clerk user. Users only see their own history and applications.
- **Job Applications** lists the EMSCAD postings like a job board. Open a job to see it in full, then
  **Analyse for fraud** (saved to your history) or **Apply** (marks it as applied; see the Applied tab).
- **Report this posting** appears under every result. Reports go to the admin dashboard at `/admin`,
  which shows each reported posting, its score, the reason, the reporter and (for EMSCAD jobs) the true
  label. The admin can mark a report as confirmed fraud or dismissed.
- The admin signs in with `ADMIN_EMAIL` and `ADMIN_PASSWORD` from the Worker settings, not with Clerk.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Node.js 20.9 or later.

1. Download `DataSet.csv` from
   [Kaggle: Recruitment Scam](https://www.kaggle.com/datasets/amruthjithrajvr/recruitment-scam) (EMSCAD, CC0)
   into `data/raw/`.
2. Retrain and test (optional, training takes about 15 minutes; `model.bin` is already in the repo):

```bash
uv sync
uv run python -m ml.clean
uv run python -m ml.train
uv run python -m ml.export
uv run pytest
```

3. Set up keys. From the Clerk Dashboard (API keys), copy the publishable key into
   `web/.env.local` as `VITE_CLERK_PUBLISHABLE_KEY` and into `wrangler.jsonc` as `CLERK_PUBLISHABLE_KEY`.
   Put the admin password in `.dev.vars` (see `.dev.vars.example`) for local runs, and as a secret for
   the deployed Worker:

```bash
npx wrangler secret put ADMIN_PASSWORD
```

4. Create the tables and load the job listings (use `--local` for local dev, `--remote` for the deployed site):

```bash
uv run pywrangler d1 migrations apply DB --remote
uv run python -m ml.jobs_sql
uv run pywrangler d1 execute DB --remote --file data/processed/jobs.sql
```

5. Start it locally, or deploy. Both build the React app first.

```bash
uv run pywrangler dev            # http://localhost:8787
uv run pywrangler deploy
```

For frontend work with hot reload, run `npm --prefix web run dev` (port 5173) next to `pywrangler dev`.

## API

All endpoints except `health` and `metrics` need `Authorization: Bearer <Clerk session token>`;
the admin endpoints need the token from `/api/admin/login` instead.

- `POST /api/predict`, `GET /api/analyses`, `GET /api/analyses/{id}`, `DELETE /api/analyses`
- `GET /api/jobs?q=&employment_type=&remote=&applied=&page=`, `GET /api/jobs/{id}`,
  `POST /api/jobs/{id}/analyse`, `POST /api/jobs/{id}/apply`
- `POST /api/reports`
- `POST /api/admin/login`, `POST /api/admin/logout`, `GET /api/admin/reports?status=`,
  `PATCH /api/admin/reports/{id}`
- `GET /api/metrics`, `GET /api/health`

A score has `fraud_probability`, `risk_category`, `is_fraudulent`, and `raises_risk` /
`lowers_risk`: the features that moved the score most.

Risk tiers: below 0.35 is low, 0.35 to 0.65 is medium, above 0.65 is high.

## Results

Test set: 3,135 postings, 141 of them fraudulent, decision threshold 0.5.

| Model | Accuracy | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| Random Forest, text only | 0.982 | 0.967 | 0.624 | 0.759 |
| **Random Forest, text and metadata** | **0.984** | **0.951** | **0.688** | **0.798** |

Random Forest risk tiers on the same test set:

| Tier | Postings | Actually fraudulent |
| --- | --- | --- |
| Low | 2,983 | 25 |
| Medium | 71 | 35 |
| High | 81 | 81 |

### Limitations

- **New employers are harder.** Scammers in EMSCAD reuse company profiles. When no employer appears
  in both training and test folds, Random Forest F1 drops to 0.652 (recall 0.504). Expect real-world results closer to these.
- **Low risk does not mean safe.** 25 of 141 test scams landed in the Low tier.
- **Duplicates are removed.** 2,205 of 17,880 ads are reposts of another ad. Leaving them in would put
  copies of training ads in the test set, so scores here are not directly comparable with studies that
  kept them.
- **The data is from 2012 to 2014** and may not reflect newer scams.

Full numbers are in `reports/metrics.json` and `reports/cleaning.json`.
