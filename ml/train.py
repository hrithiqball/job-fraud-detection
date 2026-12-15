"""Step 2: train and evaluate the models.   uv run python -m ml.train

Order matters: split -> fit TF-IDF -> SMOTE -> classifier. Everything after the
split lives in an imblearn Pipeline, so during cross-validation and testing the
held-out rows never influence the vocabulary and are never oversampled.
"""

import json

import joblib
import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from imblearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score, average_precision_score, confusion_matrix,
    precision_recall_curve, precision_recall_fscore_support,
)
from sklearn.model_selection import (
    GridSearchCV, StratifiedGroupKFold, StratifiedKFold, cross_val_predict, train_test_split,
)
from sklearn.naive_bayes import MultinomialNB

from jobfraud.model import LOW_BELOW, HIGH_ABOVE
from ml import ROOT
from ml.clean import CLEAN
from ml.features import JobFeatures

SEED = 42
MODELS = ROOT / "models"
METRICS = ROOT / "reports/metrics.json"


def make_pipeline(classifier, **features):
    return Pipeline([
        ("features", JobFeatures(**features)),
        ("smote", SMOTE(random_state=SEED)),
        ("clf", classifier),
    ])


def naive_bayes():
    return make_pipeline(MultinomialNB(), use_metadata=False)


def random_forest(**features):
    return make_pipeline(
        RandomForestClassifier(n_estimators=200, random_state=SEED, n_jobs=-1), **features)


def evaluate(y, prob, threshold=0.5) -> dict:
    pred = prob >= threshold
    p, r, f1, _ = precision_recall_fscore_support(y, pred, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y, pred).ravel().tolist()
    return {
        "threshold": round(float(threshold), 3),
        "accuracy": round(accuracy_score(y, pred), 4),
        "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4),
        "pr_auc": round(average_precision_score(y, prob), 4),
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
    }


def risk_tiers(y, prob) -> dict:
    tiers = {"low": prob < LOW_BELOW, "high": prob > HIGH_ABOVE}
    tiers["medium"] = ~tiers["low"] & ~tiers["high"]
    return {
        t: {"postings": int(tiers[t].sum()), "fraud": int(y[tiers[t]].sum())}
        for t in ("low", "medium", "high")
    }


def best_f1_threshold(y, prob) -> float:
    p, r, thresholds = precision_recall_curve(y, prob)
    f1 = 2 * p * r / np.maximum(p + r, 1e-12)
    return float(thresholds[np.argmax(f1[:-1])])


def main():
    df = pd.read_csv(CLEAN, keep_default_na=False)
    y = df["fraudulent"].to_numpy()
    train, test = train_test_split(np.arange(len(df)), test_size=0.2, stratify=y, random_state=SEED)
    X_train, X_test, y_train, y_test = df.iloc[train], df.iloc[test], y[train], y[test]
    cv = StratifiedKFold(5, shuffle=True, random_state=SEED)

    grids = {
        "nb": (naive_bayes(), {"clf__alpha": [0.01, 0.1, 1.0], "features__max_features": [5000]}),
        "rf": (random_forest(), {
            "features__max_features": [2500, 5000],
            "clf__max_features": ["sqrt", 0.05],
            "clf__min_samples_leaf": [1, 3],
        }),
        # Same classifier without metadata: separates "metadata helps" from "RF beats NB".
        "rf_text_only": (random_forest(use_metadata=False), None),
    }
    results, fitted = {}, {}
    for name, (pipe, grid) in grids.items():
        if grid is None:
            best = {k: v for k, v in results["rf"]["best_params"].items()}
            pipe.set_params(**best)
            cv_f1 = None
        else:
            search = GridSearchCV(pipe, grid, scoring="f1", cv=cv, refit=False).fit(X_train, y_train)
            best, cv_f1 = search.best_params_, round(float(search.best_score_), 4)
            pipe.set_params(**best)
            for params, score in zip(search.cv_results_["params"], search.cv_results_["mean_test_score"]):
                print(f"  {name} {params} cv f1={score:.4f}", flush=True)
        # Alternative threshold, chosen on training folds only.
        oof = cross_val_predict(pipe, X_train, y_train, cv=cv, method="predict_proba")[:, 1]
        tuned = best_f1_threshold(y_train, oof)
        pipe.fit(X_train, y_train)
        prob = pipe.predict_proba(X_test)[:, 1]
        fitted[name] = pipe
        results[name] = {
            "best_params": best, "cv_f1": cv_f1,
            "test": evaluate(y_test, prob),
            "test_tuned_threshold": evaluate(y_test, prob, tuned),
            "test_risk_tiers": risk_tiers(y_test, prob),
        }
        print(name, json.dumps(results[name], indent=1), flush=True)

    # Robustness: employers in the test folds never appear in the training folds.
    print("grouped-by-employer check", flush=True)
    grouped = StratifiedGroupKFold(5, shuffle=True, random_state=SEED)
    for name, pipe in fitted.items():
        prob = cross_val_predict(pipe, df, y, groups=df["company_group"], cv=grouped,
                                 method="predict_proba")[:, 1]
        results[name]["unseen_employers_cv"] = evaluate(y, prob)
        print(name, results[name]["unseen_employers_cv"], flush=True)

    rf = fitted["rf"]
    ranked = np.argsort(rf["clf"].feature_importances_)[::-1][:30]
    names = rf["features"].feature_names_
    report = {
        "seed": SEED,
        "train": {"rows": len(train), "fraud": int(y_train.sum())},
        "test": {"rows": len(test), "fraud": int(y_test.sum())},
        "risk_thresholds": {"low_below": LOW_BELOW, "high_above": HIGH_ABOVE},
        "models": results,
        "rf_top_features": [
            {"feature": names[i], "importance": round(float(rf["clf"].feature_importances_[i]), 5)}
            for i in ranked
        ],
    }
    MODELS.mkdir(exist_ok=True)
    joblib.dump({k: fitted[k] for k in ("nb", "rf")}, MODELS / "pipelines.joblib", compress=3)
    joblib.dump(test, MODELS / "test_index.joblib")
    METRICS.write_text(json.dumps(report, indent=2))
    print("top features:", [f["feature"] for f in report["rf_top_features"]])


if __name__ == "__main__":
    main()
