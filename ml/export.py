"""Step 3: pack the trained models for the Worker.   uv run python -m ml.export"""

import gzip
import json
import struct

import joblib
import numpy as np

from jobfraud.model import LEAF, MAGIC, VALUE_SCALE
from ml.features import STOP_WORDS
from ml.train import METRICS, MODELS, ROOT

OUT = ROOT / "src/jobfraud/model.bin"


def round_down_f32(x):
    """Largest float32 <= x, so `float32_feature <= threshold` never changes outcome."""
    y = x.astype(np.float32)
    return np.where(y.astype(np.float64) > x, np.nextafter(y, np.float32(-np.inf)), y).astype(np.float32)


def pack_forest(forest) -> dict:
    roots, feature, threshold, right, value = [], [], [], [], []
    offset = 0
    for est in forest.estimators_:
        t = est.tree_
        leaf = t.children_left == -1
        inner = np.flatnonzero(~leaf)
        if not np.array_equal(t.children_left[inner], inner + 1):
            raise ValueError("trees are not stored depth-first")
        if t.node_count > 0xFFFF or forest.n_features_in_ >= LEAF:
            raise ValueError("model too large for 16-bit indices")
        roots.append(offset)
        feature.append(np.where(leaf, LEAF, t.feature))
        threshold.append(np.where(leaf, 0, round_down_f32(t.threshold)))
        right.append(np.where(leaf, 0, t.children_right))
        fraud = t.value[:, 0, 1] / t.value[:, 0, :].sum(axis=1)
        value.append(np.rint(fraud * VALUE_SCALE))
        offset += t.node_count
    return {
        "roots": ("I", roots), "feature": ("H", np.concatenate(feature)),
        "threshold": ("f", np.concatenate(threshold)), "right": ("H", np.concatenate(right)),
        "value": ("H", np.concatenate(value)),
    }


def main():
    models = joblib.load(MODELS / "pipelines.joblib")
    nb, rf = models["nb"], models["rf"]
    feats = rf["features"]
    if nb["features"].feature_names_ != feats.text_names_:
        raise ValueError("NB and RF must share one TF-IDF vocabulary")

    log_prob = nb["clf"].feature_log_prob_
    prior = nb["clf"].class_log_prior_
    arrays = {
        "idf": ("d", feats.tfidf_.idf_),
        "nb_weight": ("d", log_prob[1] - log_prob[0]),
        **pack_forest(rf["clf"]),
    }
    metrics = json.loads(METRICS.read_text())
    info = {
        "train": metrics["train"], "test": metrics["test"],
        "risk_thresholds": metrics["risk_thresholds"],
        "models": {k: metrics["models"][k] for k in ("nb", "rf")},
        "rf_top_features": metrics["rf_top_features"],
    }
    dtypes = {"I": "<u4", "H": "<u2", "f": "<f4", "d": "<f8"}
    header = json.dumps({
        "info": info, "features": feats.feature_names_, "n_text": len(feats.text_names_),
        "stop_words": sorted(STOP_WORDS), "nb_prior": float(prior[1] - prior[0]),
        "arrays": [[name, code, len(a)] for name, (code, a) in arrays.items()],
    }, separators=(",", ":")).encode()
    blob = MAGIC + struct.pack("<I", len(header)) + header
    blob += b"".join(np.asarray(a).astype(dtypes[code]).tobytes() for code, a in arrays.values())
    OUT.write_bytes(blob)
    print(f"{OUT.relative_to(ROOT)}: {len(blob)/1e6:.2f} MB, {len(gzip.compress(blob))/1e6:.2f} MB gzipped")


if __name__ == "__main__":
    main()
