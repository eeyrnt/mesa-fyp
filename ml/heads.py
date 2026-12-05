"""Small classifiers trained on frozen embeddings."""
import numpy as np
from sklearn.decomposition import PCA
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


class Ordinal:
    """Ordinal head (Frank & Hall, 2001): one yes/no model per threshold, P(y >= c) for each class above the lowest.
    With 3 bands that is ">= mild" (the binary normal vs elevated screen) and ">= moderate"; class probabilities are
    the differences. Bands are ordered, and every threshold model learns from everyone, so a small middle band
    (mild) is not learned on its own. With 2 classes it is the same as a plain logistic head."""

    def __init__(self, C=0.1, pca=None):
        self.C, self.pca = C, pca

    def fit(self, X, y):
        self.classes_ = np.unique(y)
        self.models_ = [_logistic(X, y, self.C, self.pca).fit(X, (y >= c).astype(int)) for c in self.classes_[1:]]
        return self

    def predict_proba(self, X):
        ge = np.column_stack([np.ones(len(X))] + [m.predict_proba(X)[:, 1] for m in self.models_])
        ge = np.minimum.accumulate(ge, axis=1)                 # P(>= mild) can't be below P(>= moderate)
        return -np.diff(np.column_stack([ge, np.zeros(len(X))]), axis=1)


def _logistic(X, y, C, pca):
    steps = [StandardScaler()] + ([PCA(min(pca, len(y) - 1, X.shape[1]), random_state=0)] if pca else [])
    return make_pipeline(*steps, LogisticRegression(C=C, max_iter=2000, class_weight="balanced"))


class Averaged:
    """Encoder average (the final model): X = [encoder A | encoder B]; one head per encoder, class probabilities
    averaged. `split` = number of encoder A columns."""

    def __init__(self, split, **kw):
        self.split, self.kw = split, kw

    def fit(self, X, y):
        self.classes_ = np.unique(y)
        self.heads_ = [fit_clf(X[:, :self.split], y, **self.kw), fit_clf(X[:, self.split:], y, **self.kw)]
        return self

    def predict_proba(self, X):
        k = int(self.classes_.max()) + 1
        P = (proba_full(self.heads_[0], X[:, :self.split], k) + proba_full(self.heads_[1], X[:, self.split:], k)) / 2
        return P[:, self.classes_]


def fit_clf(X, y, C: float = 0.1, extra=None, pca=None, ordinal=True, split=None):
    """split = encoder A width when X holds two encoders (heads.Averaged).
    extra = (X, y) added to the training data only, e.g. DAIC-WOZ for the depression speech head.
    pca = number of components fitted on the training fold before the head (fewer weights for a small n).
    ordinal=False gives the multinomial head of the CP1 plan (kept as a comparison row)."""
    if extra is not None:
        X, y = np.vstack([X, extra[0]]), np.concatenate([y, extra[1]])
    if len(np.unique(y)) < 2:
        return Constant(int(y[0]))
    if split:
        if extra is not None:
            raise ValueError("extra training data is not supported with an encoder average")
        return Averaged(split, C=C, pca=pca, ordinal=ordinal).fit(X, y)
    return (Ordinal(C, pca) if ordinal else _logistic(X, y, C, pca)).fit(X, y)


def proba_full(clf, X, k: int) -> np.ndarray:
    """Probabilities with one column per class 0..k-1, even if the fold never saw some classes."""
    P = np.zeros((len(X), k))
    P[:, clf.classes_] = clf.predict_proba(X)
    return P


def oof_proba(X, y, k: int, C: float = 0.1, extra=None, pca=None, ordinal=True) -> np.ndarray:
    P = np.zeros((len(y), k))
    for tr, te in make_folds(y):
        P[te] = proba_full(fit_clf(X[tr], y[tr], C, extra, pca, ordinal), X[te], k)
    return P
