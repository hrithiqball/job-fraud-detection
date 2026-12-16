"""The exported Random Forest must give the same answers as scikit-learn."""

import joblib
import numpy as np
import pandas as pd
import pytest

from jobfraud.model import FraudModel, risk_category
from ml import ROOT
from ml.clean import CLEAN

BIN = ROOT / "src/jobfraud/model.bin"
PIPELINES = ROOT / "models/pipelines.joblib"


@pytest.mark.parametrize("p, tier", [
    (0, "low"), (0.3499, "low"), (0.35, "medium"), (0.65, "medium"), (0.6501, "high"), (1, "high"),
])
def test_risk_tiers_follow_table_3_4(p, tier):
    assert risk_category(p) == tier


@pytest.fixture(scope="module")
def model():
    return FraudModel(BIN.read_bytes())


@pytest.mark.skipif(not (PIPELINES.exists() and CLEAN.exists()), reason="run ml.clean and ml.train first")
def test_matches_sklearn_on_the_test_set(model):
    test = joblib.load(ROOT / "models/test_index.joblib")
    df = pd.read_csv(CLEAN, keep_default_na=False).iloc[test]
    expected = joblib.load(PIPELINES)["rf"].predict_proba(df)[:, 1]
    # Rebuild API-style input: the two fields stored only as flags need a value.
    got = []
    for r in df.to_dict("records"):
        for f in ("salary_range", "industry"):
            r[f] = "" if r[f"missing_{f}"] else "given"
        got.append(model.predict(r)["fraud_probability"])
    np.testing.assert_allclose(got, expected, atol=2e-4)


def test_forest_effects_add_up_to_the_probability(model):
    x = {0: 0.5, model.index["missing_company_profile"]: 1.0}
    p, effects = model._random_forest(x)
    baseline = sum(model.value[r] for r in model.roots) / len(model.roots) / 65535
    assert p == pytest.approx(baseline + sum(effects.values()))


def test_only_random_forest_is_shipped(model):
    assert list(model.info["models"]) == ["rf"]
    assert not hasattr(model, "nb_weight")
