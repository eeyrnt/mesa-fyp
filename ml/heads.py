"""Small classifiers trained on frozen embeddings."""
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .evaluate import make_folds


class Constant:
    """Used when a training fold contains only one class."""

    def __init__(self, c: int):
        self.classes_ = np.array([c])

    def predict_proba(self, X):
        return np.ones((len(X), 1))


def fit_clf(X, y, C: float = 0.1):
    if len(np.unique(y)) < 2:
        return Constant(int(y[0]))
    clf = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=2000, class_weight="balanced"))
    return clf.fit(X, y)


def proba_full(clf, X, k: int) -> np.ndarray:
    """Probabilities with one column per class 0..k-1, even if the fold never saw some classes."""
    P = np.zeros((len(X), k))
    P[:, clf.classes_] = clf.predict_proba(X)
    return P


def oof_proba(X, y, k: int, C: float = 0.1) -> np.ndarray:
    P = np.zeros((len(y), k))
    for tr, te in make_folds(y):
        P[te] = proba_full(fit_clf(X[tr], y[tr], C), X[te], k)
    return P
