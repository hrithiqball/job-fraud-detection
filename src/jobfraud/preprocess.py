"""Text cleaning and tokenising, shared by training (ml/) and the Worker.

Standard library only. Training and serving must import THIS module, so that a
posting is turned into features the same way in both places.
"""

import html
import re

TEXT_FIELDS = ("title", "company_profile", "description", "requirements", "benefits")
CATEGORICAL_FIELDS = ("employment_type", "required_experience", "required_education", "function")
FLAG_FIELDS = ("telecommuting", "has_company_logo", "has_questions")
MISSING_FIELDS = ("salary_range", "industry", "company_profile")

_TAG = re.compile(r"<[^>]{0,2000}>")
_SPACE = re.compile(r"\s+")

# EMSCAD replaced real contact details with e.g. "#URL_ab12...#". Real postings
# contain the real thing, so both forms are mapped to the same token.
_URL = re.compile(r"#URL_[0-9a-f]+#|https?://\S+|www\.\S+", re.I)
_EMAIL = re.compile(r"#EMAIL_[0-9a-f]+#|[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.I)
_PHONE = re.compile(
    r"#PHONE_[0-9a-f]+#"
    r"|(?<![\d$])(?:\+\d[\d\s().-]{7,16}\d"
    r"|\(?\d{2,4}\)?[\s.-]\d{3,4}[\s.-]?\d{3,4}"
    r"|\d{10,11})(?!\d)",
    re.I,
)
_MONEY = re.compile(r"(?:[$€£]|\b(?:usd|eur|gbp|myr|rm)\b)\s?\d[\d,.]*k?", re.I)
_TOKEN = re.compile(r"[^\W\d_]{2,}")


def clean_text(value) -> str:
    """Strip HTML, decode entities, replace contact details and collapse spaces."""
    if not value:
        return ""
    text = html.unescape(_TAG.sub(" ", str(value)))
    text = _EMAIL.sub(" emailtoken ", text)
    text = _URL.sub(" urltoken ", text)
    text = _MONEY.sub(" moneytoken ", text)
    text = _PHONE.sub(" phonetoken ", text)
    return _SPACE.sub(" ", text).strip()


def clean_category(value) -> str:
    return _SPACE.sub(" ", str(value or "")).strip()


def combine_text(posting) -> str:
    """Join the (already cleaned) text fields into one document."""
    return " ".join(posting[f] for f in TEXT_FIELDS if posting[f])


def tokenize(text: str, stop_words=frozenset()) -> list[str]:
    """Lowercase words plus two-word phrases, with stop words removed first."""
    words = [w for w in _TOKEN.findall(text.lower()) if w not in stop_words]
    return words + [f"{a} {b}" for a, b in zip(words, words[1:])]


def clean_posting(raw: dict) -> dict:
    """Clean one raw posting (from the CSV or from the API)."""
    out = {f: clean_text(raw.get(f)) for f in TEXT_FIELDS}
    out.update({f: clean_category(raw.get(f)) for f in CATEGORICAL_FIELDS})
    out.update({f: int(bool(raw.get(f))) for f in FLAG_FIELDS})
    for f in MISSING_FIELDS:
        value = out[f] if f in out else clean_category(raw.get(f))
        out[f"missing_{f}"] = int(not value)
    return out


def metadata_features(posting: dict) -> dict[str, float]:
    """Non-zero metadata features of a cleaned posting, keyed by feature name."""
    feats = {}
    for f in CATEGORICAL_FIELDS:
        feats[f"{f}={posting[f].lower() or 'missing'}"] = 1.0
    for f in (*FLAG_FIELDS, *(f"missing_{m}" for m in MISSING_FIELDS)):
        if posting[f]:
            feats[f] = 1.0
    return feats
