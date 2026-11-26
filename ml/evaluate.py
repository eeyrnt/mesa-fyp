"""Participant-level stratified CV and macro F1. One row = one participant, so no leakage."""
import numpy as np
from sklearn.metrics import accuracy_score, cohen_kappa_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold


def make_folds(y, n_splits=5, seed=42):
    """Falls back to fewer folds if the smallest class has fewer members than n_splits."""
    y = np.asarray(y)
    smallest = np.bincount(y)[np.bincount(y) > 0].min()
    k = max(2, min(n_splits, int(smallest)))
    return list(StratifiedKFold(n_splits=k, shuffle=True, random_state=seed).split(np.zeros(len(y)), y))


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
