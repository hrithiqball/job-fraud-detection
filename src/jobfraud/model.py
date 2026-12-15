"""Pure-Python scoring of the exported models. Runs inside the Worker.

File layout written by ml/export.py: b"JFM1", uint32 header length, JSON header,
then little-endian arrays back to back in the order listed in the header.
"""

import json
import math
import struct
import sys
from array import array
from collections import Counter

from .preprocess import clean_posting, combine_text, metadata_features, tokenize

MAGIC = b"JFM1"
LEAF = 0xFFFF
VALUE_SCALE = 65535

# Table 3.4 of the report.
LOW_BELOW = 0.35
HIGH_ABOVE = 0.65


def risk_category(probability: float) -> str:
    if probability < LOW_BELOW:
        return "low"
    return "high" if probability > HIGH_ABOVE else "medium"


def describe(feature: str, present: bool) -> str:
    """Readable sentence for a model feature."""
    fixed = {
        "missing_company_profile": ("Company profile is missing", "Company profile is provided"),
        "missing_salary_range": ("Salary range is missing", "Salary range is stated"),
        "missing_industry": ("Industry is missing", "Industry is stated"),
        "has_company_logo": ("Has a company logo", "No company logo"),
        "has_questions": ("Has screening questions", "No screening questions"),
        "telecommuting": ("Remote work", "Not remote work"),
        "emailtoken": ("Contains an email address", "No email address in the text"),
        "urltoken": ("Contains a web link", "No web link in the text"),
        "phonetoken": ("Contains a phone number", "No phone number in the text"),
        "moneytoken": ("Mentions an amount of money", "No amount of money in the text"),
    }
    if feature in fixed:
        return fixed[feature][0 if present else 1]
    if "=" in feature:
        field, value = feature.split("=", 1)
        field = field.replace("_", " ").capitalize()
        if value == "missing":
            return f"{field} is {'missing' if present else 'stated'}"
        return f'{field} is {"" if present else "not "}"{value}"'
    return f'{"Uses" if present else "Does not use"} the wording "{feature}"'


class FraudModel:
    def __init__(self, data: bytes):
        if data[:4] != MAGIC:
            raise ValueError("not a job-fraud model file")
        size = struct.unpack_from("<I", data, 4)[0]
        header = json.loads(data[8 : 8 + size])
        offset, arrays = 8 + size, {}
        for name, code, count in header["arrays"]:
            values = array(code)
            end = offset + count * values.itemsize
            values.frombytes(data[offset:end])
            if sys.byteorder == "big":
                values.byteswap()
            arrays[name], offset = values, end

        self.info = header["info"]
        self.features = header["features"]
        self.n_text = header["n_text"]
        self.index = {name: i for i, name in enumerate(self.features)}
        self.stop_words = frozenset(header["stop_words"])
        self.idf = arrays["idf"]
        self.nb_prior = header["nb_prior"]
        self.nb_weight = arrays["nb_weight"]
        self.roots = arrays["roots"]
        self.feature = arrays["feature"]
        self.threshold = arrays["threshold"]
        self.right = arrays["right"]
        self.value = arrays["value"]

    def vectorize(self, posting: dict) -> tuple[dict[int, float], dict[int, float]]:
        """Cleaned posting -> (TF-IDF, metadata) as sparse {column: value} dicts."""
        counts = Counter(tokenize(combine_text(posting), self.stop_words))
        tfidf = {}
        for term, n in counts.items():
            col = self.index.get(term)
            if col is not None and col < self.n_text:
                tfidf[col] = (1.0 + math.log(n)) * self.idf[col]
        norm = math.sqrt(sum(v * v for v in tfidf.values())) or 1.0
        tfidf = {c: v / norm for c, v in tfidf.items()}
        meta = {
            self.index[name]: v for name, v in metadata_features(posting).items()
            if name in self.index
        }
        return tfidf, meta

    def _naive_bayes(self, x):
        effects = {c: v * self.nb_weight[c] for c, v in x.items()}
        score = max(-700.0, min(700.0, self.nb_prior + sum(effects.values())))
        return 1.0 / (1.0 + math.exp(-score)), effects

    def _random_forest(self, x):
        """Average leaf probability, plus how much each feature moved it.

        At every split the change in fraud probability is credited to the
        feature tested there, so baseline + sum(effects) == probability.
        """
        feature, threshold, right, value = self.feature, self.threshold, self.right, self.value
        total, effects = 0, {}
        for root in self.roots:
            node, current = root, value[root]
            col = feature[node]
            while col != LEAF:
                # Trees are stored depth-first: the left child is the next node.
                node = node + 1 if x.get(col, 0.0) <= threshold[node] else root + right[node]
                after = value[node]
                effects[col] = effects.get(col, 0) + after - current
                current, col = after, feature[node]
            total += current
        scale = len(self.roots) * VALUE_SCALE
        return total / scale, {c: e / scale for c, e in effects.items()}

    def predict(self, raw: dict, model: str = "rf", top: int = 5) -> dict:
        tfidf, meta = self.vectorize(clean_posting(raw))
        if model == "nb":
            x = tfidf
            probability, effects = self._naive_bayes(x)
        elif model == "rf":
            x = {**tfidf, **meta}
            # scikit-learn trees compare 32-bit floats; do the same.
            x = dict(zip(x, array("f", x.values())))
            probability, effects = self._random_forest(x)
        else:
            raise ValueError(f"unknown model {model!r}")

        ranked = sorted(effects.items(), key=lambda kv: kv[1])

        def top_reasons(items):
            return [describe(self.features[c], c in x) for c, _ in items]

        return {
            "fraud_probability": round(probability, 4),
            "risk_category": risk_category(probability),
            "is_fraudulent": probability >= 0.5,
            "model_used": model,
            "raises_risk": top_reasons([e for e in reversed(ranked) if e[1] > 0][:top]),
            "lowers_risk": top_reasons([e for e in ranked if e[1] < 0][:top]),
        }
