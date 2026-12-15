"""Step 1: clean the raw EMSCAD CSV.   uv run python -m ml.clean"""

import hashlib
import json

import pandas as pd

from ml import ROOT
from jobfraud.preprocess import FLAG_FIELDS, clean_posting, combine_text

RAW = ROOT / "data/raw/DataSet.csv"
CLEAN = ROOT / "data/processed/clean.csv"
REPORT = ROOT / "reports/cleaning.json"

TRUE, FALSE = {"t", "true", "1"}, {"f", "false", "0"}


def to_binary(column: pd.Series) -> pd.Series:
    values = column.str.strip().str.lower()
    unknown = set(values) - TRUE - FALSE
    if unknown:
        raise ValueError(f"{column.name}: unexpected values {sorted(unknown)[:5]}")
    return values.isin(TRUE).astype(int)


def fingerprint(text: str) -> str:
    """Same id for texts that differ only in case, spacing or punctuation."""
    return hashlib.sha1("".join(c for c in text.lower() if c.isalnum()).encode()).hexdigest()


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    raw = raw.rename(columns=lambda c: c.strip().lower().replace(" ", "_").replace("-", "_"))
    # `in_balanced_dataset` describes how EMSCAD was sampled, not the job: never a feature.
    raw = raw.drop(columns=["in_balanced_dataset"], errors="ignore")
    for col in (*FLAG_FIELDS, "fraudulent"):
        raw[col] = to_binary(raw[col])

    df = pd.DataFrame([clean_posting(r) for r in raw.to_dict("records")])
    df["text"] = [combine_text(r) for r in df.to_dict("records")]
    df["fraudulent"] = raw["fraudulent"].to_numpy()
    # Employer id, used only for the grouped robustness check. No profile -> own group.
    df["company_group"] = [
        fingerprint(p) if p else f"none-{i}" for i, p in enumerate(df["company_profile"])
    ]

    report = {"raw_rows": len(df), "raw_fraud": int(df["fraudulent"].sum())}
    df = df[df["text"].str.len() > 0]
    report["empty_text_removed"] = report["raw_rows"] - len(df)

    key = df["text"].map(fingerprint)
    conflicting = df.groupby(key)["fraudulent"].transform("nunique") > 1
    report["conflicting_label_rows_removed"] = int(conflicting.sum())
    df, key = df[~conflicting], key[~conflicting]
    repeated = key.duplicated()
    report["duplicate_rows_removed"] = int(repeated.sum())
    report["duplicate_fraud_rows_removed"] = int(df.loc[repeated, "fraudulent"].sum())
    df = df[~repeated].reset_index(drop=True)

    report["clean_rows"] = len(df)
    report["clean_fraud"] = int(df["fraudulent"].sum())
    report["clean_fraud_rate"] = round(df["fraudulent"].mean(), 4)
    # Objective 1: which metadata signals go with fraud?
    signals = [*FLAG_FIELDS, *(c for c in df if c.startswith("missing_"))]
    report["fraud_rate_by_signal"] = {
        s: {str(k): round(v, 4) for k, v in df.groupby(s)["fraudulent"].mean().items()}
        for s in signals
    }
    return df, report


def main():
    raw = pd.read_csv(RAW, dtype=str, keep_default_na=False)
    df, report = clean(raw)
    CLEAN.parent.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(exist_ok=True)
    df.to_csv(CLEAN, index=False)
    REPORT.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
