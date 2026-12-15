# Fraudulent Job Posting System

Scores a job posting for fraud and sorts it into Low, Medium or High risk.
Naive Bayes (text only) is the baseline; Random Forest (text and metadata) is the main model.
Training runs offline with scikit-learn. The API is a FastAPI app on a Cloudflare Python Worker.

**Live demo:** https://job-fraud-detection.harith-610.workers.dev

## How it works

```
data/raw/DataSet.csv -> ml.clean -> ml.train -> ml.export -> src/jobfraud/model.bin -> Worker
```

| File | Job |
| --- | --- |
| `src/jobfraud/preprocess.py` | Text cleaning and tokenising, shared by training and the Worker |
| `ml/clean.py` | Normalises labels and text, flags missing fields, removes reposted ads |
| `ml/features.py` | TF-IDF (words and two-word phrases) plus one-hot metadata |
| `ml/train.py` | 80:20 stratified split, SMOTE on training rows only, tuning, evaluation |
| `ml/export.py` | Packs both models into one small binary file |
| `src/jobfraud/model.py` | Scores postings in pure Python and explains the score |
| `src/entry.py` | The API |
| `public/` | The dashboard: analyse a posting, history (kept in the browser), model performance |

scikit-learn is not shipped to the Worker. `tests/test_model.py` checks that the exported
models give the same probabilities as scikit-learn on every test posting.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Node.js.

1. Download `DataSet.csv` from
   [Kaggle: Recruitment Scam](https://www.kaggle.com/datasets/amruthjithrajvr/recruitment-scam) (EMSCAD, CC0)
   into `data/raw/`. Only needed for retraining: `model.bin` is already in the repo.
2. Retrain and test (training takes about 15 minutes):

```bash
uv sync
uv run python -m ml.clean
uv run python -m ml.train
uv run python -m ml.export
uv run pytest
```

3. Start the API and dashboard locally, or deploy it:

```bash
uv run pywrangler dev
uv run pywrangler deploy
```

## API

- `POST /api/predict` (add `?model=nb` for the baseline)
- `GET /api/metrics`
- `GET /api/health`

```bash
curl localhost:8787/api/predict -H 'content-type: application/json' -d '{
  "title": "Data Entry Clerk - Work From Home",
  "description": "Earn $5,000 weekly from home. No experience needed.",
  "telecommuting": true, "has_company_logo": false, "has_questions": false
}'
```

The response has `fraud_probability`, `risk_category`, `is_fraudulent`, `model_used`, and
`raises_risk` / `lowers_risk`: the features that moved the score most.

Risk tiers: below 0.35 is low, 0.35 to 0.65 is medium, above 0.65 is high.

## Results

Test set: 3,135 postings, 141 of them fraudulent, decision threshold 0.5.

| Model | Accuracy | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| Naive Bayes, text only | 0.942 | 0.428 | 0.858 | 0.571 |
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
  in both training and test folds, Random Forest F1 drops to 0.652 (recall 0.504) and Naive Bayes
  to 0.315. Expect real-world results closer to these.
- **Low risk does not mean safe.** 25 of 141 test scams landed in the Low tier.
- **Duplicates are removed.** 2,205 of 17,880 ads are reposts of another ad. Leaving them in would put
  copies of training ads in the test set, so scores here are not directly comparable with studies that
  kept them.
- **The data is from 2012 to 2014** and may not reflect newer scams.

Full numbers are in `reports/metrics.json` and `reports/cleaning.json`.
