"""Model comparison from CP1 Table 15, on the same participant-level folds as ml.train.

Usage:  python -m ml.compare --data data/raw     (writes results/comparison.md and .json)
All transformers are frozen (n is too small to fine-tune); every row uses the same logistic head
unless named otherwise, so differences come from the representation.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from . import config, dass
from .embed import cached, file_key
from .evaluate import macro_f1, make_folds, report
from .fusion import fuse, tune_alpha
from .heads import fit_clf, oof_proba, proba_full
from .ingest import build_table

TEXT_MODELS = {"DistilBERT (primary)": "distilbert-base-uncased", "BERT-base": "bert-base-uncased"}
SPEECH_MODELS = {"Wav2Vec2-base (primary)": "facebook/wav2vec2-base", "HuBERT-base": "facebook/hubert-base-ls960"}


def _tfidf_proba(texts, y, k):
    P = np.zeros((len(y), k))
    for tr, te in make_folds(y):
        vec = TfidfVectorizer(ngram_range=(1, 2)).fit(texts[tr])   # fit on the training fold only
        P[te] = proba_full(fit_clf(vec.transform(texts[tr]).toarray(), y[tr]), vec.transform(texts[te]).toarray(), k)
    return P


def _svm_pred(X, y):
    pred = np.zeros_like(y)
    for tr, te in make_folds(y):
        m = make_pipeline(StandardScaler(), SVC(kernel="rbf", class_weight="balanced"))
        pred[te] = m.fit(X[tr], y[tr]).predict(X[te]) if len(set(y[tr])) > 1 else y[tr][0]
    return pred


def _late_fusion(Xt, Xs, y, k):
    """Same as ml.train: alpha tuned on an inner CV inside each training fold."""
    P = np.zeros((len(y), k))
    for tr, te in make_folds(y):
        a = tune_alpha(oof_proba(Xt[tr], y[tr], k), oof_proba(Xs[tr], y[tr], k), y[tr], macro_f1)
        P[te] = fuse(proba_full(fit_clf(Xt[tr], y[tr]), Xt[te], k), proba_full(fit_clf(Xs[tr], y[tr]), Xs[te], k), a)
    return P


def _ci(y, pred, B=1000, seed=config.SEED):
    idx = np.random.default_rng(seed).integers(0, len(y), size=(B, len(y)))
    v = [macro_f1(y[i], pred[i]) for i in idx]
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]


def features(inc, text_embedders, speech_embedders, compare_fn, cache_dir=config.EMB_DIR):
    """name -> (modality, X). Same cache keys as ml.train, so the primary embeddings are not recomputed."""
    F = {}
    for label, emb in text_embedders.items():
        n = getattr(emb, "name", label)
        F[label] = ("text", np.stack([cached(cache_dir, "text", r.participant, n + r.text, lambda r=r: emb(r.text)) for r in inc.itertuples()]))
    for label, emb in speech_embedders.items():
        n = getattr(emb, "name", label)
        F[label] = ("speech", np.stack([cached(cache_dir, "speech", r.participant, file_key(r.audio_path, n), lambda r=r: emb(r.audio_path))
                                        for r in inc.itertuples()]))
    if compare_fn is not None:
        F["ComParE_2016 + SVM"] = ("speech", np.stack([cached(cache_dir, "opensmile", r.participant, file_key(r.audio_path, "ComParE_2016"),
                                                              lambda r=r: compare_fn(r.audio_path)) for r in inc.itertuples()]))
    return F


def run(data_dir, text_embedders, speech_embedders, compare_fn=None, results_dir=config.RESULTS, cache_dir=config.EMB_DIR):
    df = build_table(str(data_dir))
    inc = df[df.included].reset_index(drop=True)
    F = features(inc, text_embedders, speech_embedders, compare_fn, cache_dir)
    Xt = next(X for m, X in F.values() if m == "text")         # primary pair = first entry of each dict
    Xs = next(X for n, (m, X) in F.items() if m == "speech" and "SVM" not in n)
    texts = inc.text.to_numpy()
    out = {"n": int(len(inc)), "subscales": {}}
    for sub in config.SUBSCALES:
        y = np.array([dass.COLLAPSE_3[v] for v in inc[f"{sub}_band"]])
        k = 3
        rows = {"Majority class": ("-", np.tile(np.eye(k)[np.bincount(y, minlength=k).argmax()], (len(y), 1))),
                "TF-IDF + logistic": ("text", _tfidf_proba(texts, y, k))}
        for n, (mod, X) in F.items():
            rows[n] = (mod, None if "SVM" in n else oof_proba(X, y, k))
        rows["Late fusion (primary)"] = ("text+speech", _late_fusion(Xt, Xs, y, k))
        rows["Early fusion (concatenate)"] = ("text+speech", oof_proba(np.hstack([Xt, Xs]), y, k))
        res = {}
        for n, (mod, P) in rows.items():
            pred = _svm_pred(F[n][1], y) if P is None else P.argmax(1)
            res[n] = {"modality": mod, **report(y, pred, P), "ci95": _ci(y, pred)}
        out["subscales"][sub] = res
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "comparison.json").write_text(json.dumps(out, indent=2))
    (results_dir / "comparison.md").write_text(_markdown(out))
    print(_markdown(out))
    return out


def _markdown(out):
    L = [f"# MESA model comparison (n={out['n']}, 3-class, participant-level CV)", "",
         "Frozen transformers + logistic head unless named. Chance macro F1 is about 0.33; 'Majority class' is the floor.", ""]
    for sub, res in out["subscales"].items():
        L += [f"## {sub}", "", "| Model | Modality | Macro F1 [95% CI] | Accuracy | Kappa | AUC |", "|---|---|---|---|---|---|"]
        for n, m in res.items():
            auc = f"{m['auc_ovr']:.2f}" if "auc_ovr" in m else "n/a"
            L.append(f"| {n} | {m['modality']} | {m['macro_f1']:.2f} [{m['ci95'][0]:.2f}, {m['ci95'][1]:.2f}] | {m['accuracy']:.2f} | {m['kappa']:+.2f} | {auc} |")
        L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    a = ap.parse_args()
    from .embed import SpeechEmbedder, TextEmbedder
    from .speech_baseline import compare_features
    run(a.data, {k: TextEmbedder(v) for k, v in TEXT_MODELS.items()},
        {k: SpeechEmbedder(v) for k, v in SPEECH_MODELS.items()}, compare_features)


if __name__ == "__main__":
    main()
