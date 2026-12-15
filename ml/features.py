"""TF-IDF and metadata features as a scikit-learn transformer."""

import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from jobfraud.preprocess import metadata_features, tokenize

# The placeholder tokens are signals; everything else here is grammar.
STOP_WORDS = frozenset(ENGLISH_STOP_WORDS)


def analyzer(text):
    return tokenize(text, STOP_WORDS)


class JobFeatures(TransformerMixin, BaseEstimator):
    """DataFrame of cleaned postings -> sparse matrix [TF-IDF | metadata].

    Fitted on training rows only, so nothing leaks from the test set.
    """

    def __init__(self, use_text=True, use_metadata=True, max_features=5000, min_df=5):
        self.use_text = use_text
        self.use_metadata = use_metadata
        self.max_features = max_features
        self.min_df = min_df

    def fit(self, X, y=None):
        self.text_names_, self.meta_names_ = [], []
        if self.use_text:
            self.tfidf_ = TfidfVectorizer(
                analyzer=analyzer, max_features=self.max_features,
                min_df=self.min_df, sublinear_tf=True,
            ).fit(X["text"])
            self.text_names_ = self.tfidf_.get_feature_names_out().tolist()
        if self.use_metadata:
            seen = {name for row in X.to_dict("records") for name in metadata_features(row)}
            self.meta_names_ = sorted(seen)
        self.feature_names_ = self.text_names_ + self.meta_names_
        return self

    def transform(self, X):
        blocks = []
        if self.use_text:
            blocks.append(self.tfidf_.transform(X["text"]))
        if self.use_metadata:
            index = {n: i for i, n in enumerate(self.meta_names_)}
            meta = np.zeros((len(X), len(index)))
            for r, row in enumerate(X.to_dict("records")):
                for name, value in metadata_features(row).items():
                    if name in index:  # categories unseen in training are ignored
                        meta[r, index[name]] = value
            blocks.append(sparse.csr_matrix(meta))
        return sparse.hstack(blocks, format="csr")
