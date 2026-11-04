"""Participant-level stratified CV and macro F1. One row = one participant, so no leakage."""
import numpy as np
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedKFold


def make_folds(y, n_splits=5, seed=42):
    """Falls back to fewer folds if the smallest class has fewer members than n_splits."""
    y = np.asarray(y)
    smallest = np.bincount(y)[np.bincount(y) > 0].min()
    k = max(2, min(n_splits, int(smallest)))
    return list(StratifiedKFold(n_splits=k, shuffle=True, random_state=seed).split(np.zeros(len(y)), y))


def macro_f1(y_true, y_pred) -> float:
    return float(f1_score(y_true, y_pred, average="macro", zero_division=0))


def report(y_true, y_pred) -> dict:
    return {"macro_f1": macro_f1(y_true, y_pred), "accuracy": float(accuracy_score(y_true, y_pred))}
