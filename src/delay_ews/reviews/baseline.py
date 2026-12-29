"""The simple classifier: which words and letter groups appear, and logistic regression."""

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline, make_pipeline, make_union


def build() -> Pipeline:
    """Settings are ordinary defaults, fixed before any label existed, and not tuned."""
    words = TfidfVectorizer(ngram_range=(1, 2), strip_accents="unicode", sublinear_tf=True)
    # Groups of 3 to 5 letters still match when a word is misspelled ("recebi", "recebir").
    letters = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), strip_accents="unicode", sublinear_tf=True
    )
    # Some complaints are rare. "balanced" makes a mistake on them count for more. Only the
    # label is used here, never a probability, so the distortion noted in Phase 3 is harmless.
    model = LogisticRegression(alpha=0.1, class_weight="balanced", max_iter=2000)
    return make_pipeline(make_union(words, letters), model)


def predict_unseen(texts, labels, folds: int = 5) -> np.ndarray:
    """Label each review with a model that was trained without it."""
    splitter = StratifiedKFold(folds, shuffle=True, random_state=2018)
    return cross_val_predict(build(), texts, labels, cv=splitter)
