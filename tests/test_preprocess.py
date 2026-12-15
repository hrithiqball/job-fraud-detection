import pandas as pd
import pytest

from ml.clean import clean, to_binary
from jobfraud.preprocess import clean_posting, clean_text, metadata_features, tokenize


def test_html_and_entities_are_removed():
    assert clean_text("<p>Sales &amp; Support</p>\r\n<ul><li>Fast\xa0pace</li></ul>") == "Sales & Support Fast pace"


@pytest.mark.parametrize("masked, real, token", [
    ("#URL_ab12#", "https://example.com/apply", "urltoken"),
    ("#EMAIL_ab12#", "hr.team@example.com", "emailtoken"),
    ("#PHONE_ab12#", "+60 12-345 6789", "phonetoken"),
    ("#PHONE_ab12#", "012-345 6789", "phonetoken"),
])
def test_real_contacts_match_the_dataset_placeholders(masked, real, token):
    assert clean_text(f"Contact {masked} now") == clean_text(f"Contact {real} now") == f"Contact {token} now"


def test_money_is_tokenised_but_years_are_not_phones():
    assert clean_text("Earn $5,000 weekly") == "Earn moneytoken weekly"
    assert clean_text("From 2012-2014") == "From 2012-2014"


def test_tokenize_makes_bigrams_after_stop_words():
    assert tokenize("Work from HOME 24/7", {"from"}) == ["work", "home", "work home"]


def test_missing_values_become_features():
    feats = metadata_features(clean_posting({"title": "Clerk", "company_profile": "<p> </p>"}))
    assert feats["missing_company_profile"] == feats["missing_salary_range"] == 1
    assert feats["employment_type=missing"] == 1
    assert "has_company_logo" not in feats


def row(**kw):
    base = dict(title="", company_profile="", description="", requirements="", benefits="",
                salary_range="", industry="", employment_type="", required_experience="",
                required_education="", function="", telecommuting="f", has_company_logo="t",
                has_questions="f", fraudulent="f", in_balanced_dataset="t")
    return base | kw


def test_clean_drops_duplicates_conflicts_and_sampling_column():
    df, report = clean(pd.DataFrame([
        row(title="Clerk", description="<b>Type fast</b>"),
        row(title="clerk", description="Type  fast!"),
        row(title="Agent", description="Send cash", fraudulent="t"),
        row(title="Cook", description="Make food", fraudulent="t"),
        row(title="Cook", description="Make food", fraudulent="f"),
    ]))
    assert df["title"].tolist() == ["Clerk", "Agent"]
    assert df["fraudulent"].tolist() == [0, 1]
    assert report["duplicate_rows_removed"] == 1
    assert report["conflicting_label_rows_removed"] == 2
    assert "in_balanced_dataset" not in df


def test_unknown_label_is_an_error():
    with pytest.raises(ValueError):
        to_binary(pd.Series(["t", "maybe"], name="fraudulent"))
