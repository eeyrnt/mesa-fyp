"""Text baseline: TF-IDF + logistic regression, participant-level CV (leave one out)."""
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from . import dass
from .evaluate import make_folds, report


def text_baseline(df: pd.DataFrame, subscale: str, collapse3: bool = True) -> dict:
    d = df[df.included].reset_index(drop=True)
    y = d[f"{subscale}_band"].map(dass.COLLAPSE_3).to_numpy() if collapse3 else d[f"{subscale}_band"].to_numpy()
    pred = np.zeros_like(y)
    for tr, te in make_folds(y):
        m = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=1),
                          LogisticRegression(max_iter=1000, class_weight="balanced"))
        pred[te] = m.fit(d.text.iloc[tr], y[tr]).predict(d.text.iloc[te]) if len(set(y[tr])) > 1 else y[tr][0]
    return {"n": len(d), "classes": np.bincount(y).tolist(), **report(y, pred)}
