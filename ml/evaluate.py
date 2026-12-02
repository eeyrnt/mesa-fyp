"""Leave-one-participant-out CV and the CP1 metrics. One row = one participant, so no leakage."""
import numpy as np
from sklearn.metrics import accuracy_score, cohen_kappa_score, f1_score, precision_score, recall_score, roc_auc_score


def make_folds(y):
    """Leave-one-participant-out: each participant is tested by a model trained on all the others.
    (Stratified 5-fold, the CP1 plan, is impossible when a class has fewer than 5 people.)"""
    idx = np.arange(len(y))
    return [(np.delete(idx, i), idx[i:i + 1]) for i in idx]


def macro_f1(y_true, y_pred) -> float:
    return float(f1_score(y_true, y_pred, average="macro", zero_division=0))


def report(y_true, y_pred, proba=None) -> dict:
    """CP1 section 3.10 metrics. AUC (one-vs-rest, macro) needs class probabilities."""
    out = {"macro_f1": macro_f1(y_true, y_pred), "accuracy": float(accuracy_score(y_true, y_pred)),
           "precision_weighted": float(precision_score(y_true, y_pred, average="weighted", zero_division=0)),
           "recall_weighted": float(recall_score(y_true, y_pred, average="weighted", zero_division=0)),
           "kappa": float(np.nan_to_num(cohen_kappa_score(y_true, y_pred)))}   # undefined (one label) = no agreement
    if proba is not None and len(np.unique(y_true)) == np.asarray(proba).shape[1]:
        P = np.asarray(proba) + 1e-12
        P = P / P.sum(1, keepdims=True)
        out["auc_ovr"] = float(roc_auc_score(y_true, P[:, 1]) if P.shape[1] == 2 else roc_auc_score(y_true, P, multi_class="ovr", average="macro"))
    return out
