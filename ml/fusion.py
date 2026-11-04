"""Weighted late fusion: P = alpha * P_text + (1 - alpha) * P_speech."""
import numpy as np


def fuse(p_text: np.ndarray, p_speech: np.ndarray, alpha: float) -> np.ndarray:
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha must be in [0, 1]")
    p_text, p_speech = np.asarray(p_text), np.asarray(p_speech)
    if p_text.shape != p_speech.shape:
        raise ValueError("Probability arrays must have the same shape")
    return alpha * p_text + (1 - alpha) * p_speech


def tune_alpha(p_text, p_speech, y_true, metric, grid=None) -> float:
    """Pick alpha on VALIDATION data only. metric(y_true, y_pred) -> float (higher is better)."""
    grid = np.linspace(0, 1, 11) if grid is None else grid
    scores = np.array([metric(y_true, fuse(p_text, p_speech, a).argmax(axis=1)) for a in grid])
    best = grid[scores >= scores.max() - 1e-12]
    return float(best[np.argmin(np.abs(best - 0.5))])  # ties go to the weight closest to 0.5
