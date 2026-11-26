"""Model comparison from CP1 Table 15, on the same participant-level folds as ml.train.

Usage:  python -m ml.compare --data data/raw [--binary]   (writes results/comparison[_binary].md and .json)
--binary: normal vs elevated (mild or above), more stable than 3 classes when bands have 2 or 3 people.
All transformers are frozen (n is too small to fine-tune). The emotion-tuned rows are the CP1 two-stage
transfer: stage 1 is the public emotion fine-tuning (IEMOCAP for speech), stage 2 the head trained here; every row uses the same logistic head
unless named otherwise, so differences come from the representation.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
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

TEXT_MODELS = {"DistilBERT (primary)": "distilbert-base-uncased", "BERT-base": "bert-base-uncased",
               "RoBERTa-large": "roberta-large", "MentalBERT": "mental/mental-bert-base-uncased"}   # MentalBERT is gated: hf auth login
SPEECH_MODELS = {"Wav2Vec2-base (primary)": "facebook/wav2vec2-base", "HuBERT-base": "facebook/hubert-base-ls960"}
EMOTION_TEXT = "DistilRoBERTa emotion-tuned"
EMOTION_SPEECH = "Wav2Vec2-base IEMOCAP-tuned"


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
    """name -> (modality, X), plus a DataFrame of emotion probabilities from any embedder with `labels`.
    Same cache keys as ml.train, so the primary embeddings are not recomputed."""
    F, prof = {}, {}
    for mod, embs in (("text", text_embedders), ("speech", speech_embedders)):
        for label, emb in embs.items():
            n = getattr(emb, "name", label)
            key = (lambda r: n + r.text) if mod == "text" else (lambda r: file_key(r.audio_path, n))
            arg = (lambda r: r.text) if mod == "text" else (lambda r: r.audio_path)
            X = np.stack([cached(cache_dir, mod, r.participant, key(r), lambda r=r: emb(arg(r))) for r in inc.itertuples()])
            labels = getattr(emb, "labels", None)
            if labels:                                    # emotion models: [probabilities | embedding]
                prof.update({f"{mod}_{e}": X[:, i] for i, e in enumerate(labels)})
                X = X[:, len(labels):]
            F[label] = (mod, X)
    if compare_fn is not None:
        F["ComParE_2016 + SVM"] = ("speech", np.stack([cached(cache_dir, "opensmile", r.participant, file_key(r.audio_path, "ComParE_2016"),
                                                              lambda r=r: compare_fn(r.audio_path)) for r in inc.itertuples()]))
    return F, pd.DataFrame(prof)


def run(data_dir, text_embedders, speech_embedders, compare_fn=None, results_dir=config.RESULTS, cache_dir=config.EMB_DIR, binary=False,
        asr=None):
    df = build_table(str(data_dir))
    inc = df[df.included].reset_index(drop=True)
    F, prof = features(inc, text_embedders, speech_embedders, compare_fn, cache_dir)
    Xt = next(X for m, X in F.values() if m == "text")         # primary pair = first entry of each dict
    Xs = next(X for n, (m, X) in F.items() if m == "speech" and "SVM" not in n)
    texts = inc.text.to_numpy()
    if asr is not None:   # what people said in the interview, read by the primary text model (written answers are separate)
        from .transcribe import cached_transcript
        emb = next(iter(text_embedders.values()))
        n = getattr(emb, "name", "text")
        spoken = [cached_transcript(cache_dir, r.participant, r.audio_path, asr) or "(no speech)" for r in inc.itertuples()]
        tx = lambda strs: np.stack([cached(cache_dir, "text", p, n + t, lambda t=t: emb(t)) for p, t in zip(inc.participant, strs)])
        F["Primary text model on spoken transcript"] = ("speech->text", tx(spoken))
        F["Primary text model on written + spoken"] = ("text+transcript", tx([f"{w} {s}" for w, s in zip(texts, spoken)]))
    collapse, k = (dass.COLLAPSE_2, 2) if binary else (dass.COLLAPSE_3, 3)
    out = {"n": int(len(inc)), "binary": binary, "subscales": {}}
    for sub in config.SUBSCALES:
        y = np.array([collapse[v] for v in inc[f"{sub}_band"]])
        rows = {"Majority class": ("-", np.tile(np.eye(k)[np.bincount(y, minlength=k).argmax()], (len(y), 1))),
                "TF-IDF + logistic": ("text", _tfidf_proba(texts, y, k))}
        for n, (mod, X) in F.items():
            rows[n] = (mod, None if "SVM" in n else oof_proba(X, y, k))
        rows["Late fusion (primary)"] = ("text+speech", _late_fusion(Xt, Xs, y, k))
        rows["Early fusion (concatenate)"] = ("text+speech", oof_proba(np.hstack([Xt, Xs]), y, k))
        if "Primary text model on spoken transcript" in F:   # voice only, as when someone just talks to the app
            rows["Late fusion (spoken transcript + voice)"] = ("speech->text+speech", _late_fusion(F["Primary text model on spoken transcript"][1], Xs, y, k))
        if not prof.empty:                                 # interpretable stand-in for the CP1 LIWC baseline
            rows[f"Emotion profile ({prof.shape[1]} probabilities)"] = ("emotion", oof_proba(prof.to_numpy(), y, k))
        res = {"_class_counts": np.bincount(y, minlength=k).tolist()}
        for n, (mod, P) in rows.items():
            pred = _svm_pred(F[n][1], y) if P is None else P.argmax(1)
            res[n] = {"modality": mod, **report(y, pred, P), "ci95": _ci(y, pred)}
        out["subscales"][sub] = res
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    stem = "comparison_binary" if binary else "comparison"
    (results_dir / f"{stem}.json").write_text(json.dumps(out, indent=2))
    (results_dir / f"{stem}.md").write_text(_markdown(out))
    print(_markdown(out))
    return out


def _markdown(out):
    b = out.get("binary")
    L = [f"# MESA model comparison (n={out['n']}, {'binary: normal vs elevated' if b else '3-class'}, participant-level CV)", "",
         f"Frozen transformers + logistic head unless named. Chance macro F1 is about {0.5 if b else 0.33}; 'Majority class' is the floor.", ""]
    for sub, res in out["subscales"].items():
        res = dict(res)
        counts = res.pop("_class_counts")
        L += [f"## {sub}", "", f"Class counts: {counts}", "", "| Model | Modality | Macro F1 [95% CI] | Accuracy | Kappa | AUC |", "|---|---|---|---|---|---|"]
        for n, m in res.items():
            auc = f"{m['auc_ovr']:.2f}" if "auc_ovr" in m else "n/a"
            L.append(f"| {n} | {m['modality']} | {m['macro_f1']:.2f} [{m['ci95'][0]:.2f}, {m['ci95'][1]:.2f}] | {m['accuracy']:.2f} | {m['kappa']:+.2f} | {auc} |")
        L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    ap.add_argument("--binary", action="store_true", help="normal vs elevated instead of 3 bands")
    a = ap.parse_args()
    from .embed import EmotionSpeech, EmotionText, EmpathFeatures, GloveAverage, SpeechEmbedder, TextEmbedder
    from .speech_baseline import compare_features
    from .transcribe import Transcriber
    run(a.data, {**{k: TextEmbedder(v) for k, v in TEXT_MODELS.items()}, EMOTION_TEXT: EmotionText(),
                 "Empath categories (LIWC substitute)": EmpathFeatures(), "GloVe average": GloveAverage()},
        {**{k: SpeechEmbedder(v) for k, v in SPEECH_MODELS.items()}, EMOTION_SPEECH: EmotionSpeech()}, compare_features, binary=a.binary,
        asr=Transcriber())


if __name__ == "__main__":
    main()
