"""Model comparison from CP1 Table 15, on the same leave-one-participant-out folds as ml.train.

Usage:  python -m ml.compare --data data/raw [--binary]   (writes results/comparison[_binary].md and .json)
--binary: normal vs elevated (mild or above), more stable than 3 classes when bands have 2 or 3 people.
All transformers are frozen (n is too small to fine-tune). The emotion-tuned rows are the CP1 two-stage
transfer: stage 1 is the public emotion fine-tuning (IEMOCAP for speech), stage 2 the head trained here; every row uses the same ordinal
logistic head unless named otherwise, so differences come from the representation ('multinomial head' is the CP1 plan's head). Text rows use every participant (including
text-only consent); speech and multimodal rows use participants with audio. For depression, a "+ DAIC-WOZ transfer" row
adds the DAIC-WOZ interviews to the primary speech head's training data (tried, not in the primary model).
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
from .embed import cached
from .evaluate import macro_f1, make_folds, report
from .heads import fit_clf, oof_proba, proba_full
from .ingest import build_table
from .train import cross_validate, daic_extra, speech_matrix

TEXT_MODELS = {"DistilBERT (primary)": "distilbert-base-uncased", "BERT-base": "bert-base-uncased",
               "RoBERTa-large": "roberta-large", "MentalBERT": "mental/mental-bert-base-uncased"}   # MentalBERT is gated: hf auth login
SPEECH_MODELS = {"Wav2Vec2-base (primary)": "facebook/wav2vec2-base", "HuBERT-base": "facebook/hubert-base-ls960"}
EMOTION_TEXT = "DistilRoBERTa emotion-tuned"
EMOTION_SPEECH = "Wav2Vec2-base IEMOCAP-tuned"
PCA_K = 10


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
            if mod == "text":
                X = np.stack([cached(cache_dir, mod, r.participant, n + r.text, lambda r=r: emb(r.text)) for r in inc.itertuples()])
            else:                                         # zero rows where there is no audio (never scored)
                X = speech_matrix(inc, emb, cache_dir)
            labels = getattr(emb, "labels", None)
            if labels:                                    # emotion models: [probabilities | embedding]
                prof.update({f"{mod}_{e}": X[:, i] for i, e in enumerate(labels)})
                X = X[:, len(labels):]
            F[label] = (mod, X)
    if compare_fn is not None:
        class _Compare:
            name = "ComParE_2016"
            __call__ = staticmethod(compare_fn)
        F["ComParE_2016 + SVM"] = ("speech", speech_matrix(inc, _Compare(), cache_dir, kind="opensmile"))
    return F, pd.DataFrame(prof)


def run(data_dir, text_embedders, speech_embedders, compare_fn=None, results_dir=config.RESULTS, cache_dir=config.EMB_DIR, binary=False,
        asr=None):
    df = build_table(str(data_dir))
    inc = df[df.included].reset_index(drop=True)
    audio = inc.has_audio.to_numpy(bool)
    everyone = np.ones(len(inc), bool)
    F, prof = features(inc, text_embedders, speech_embedders, compare_fn, cache_dir)
    Xt = next(X for m, X in F.values() if m == "text")         # primary pair = first entry of each dict
    primary = next(n for n, (m, X) in F.items() if m == "speech" and "SVM" not in n)
    Xs = F[primary][1]
    texts = inc.text.to_numpy()
    if asr is not None:   # what people said in the interview, read by the primary text model (written answers are separate)
        from .transcribe import cached_transcript
        emb = next(iter(text_embedders.values()))
        n = getattr(emb, "name", "text")
        spoken = [cached_transcript(cache_dir, r.participant, r.audio_path, asr) or "(no speech)" if r.has_audio else "(no speech)"
                  for r in inc.itertuples()]
        tx = lambda strs: np.stack([cached(cache_dir, "text", p, n + t, lambda t=t: emb(t)) for p, t in zip(inc.participant, strs)])
        F["Primary text model on spoken transcript"] = ("speech->text", tx(spoken))
        F["Primary text model on written + spoken"] = ("text+transcript", tx([f"{w} {s}" for w, s in zip(texts, spoken)]))
    collapse, k = (dass.COLLAPSE_2, 2) if binary else (dass.COLLAPSE_3, 3)
    extra = daic_extra(next(iter(speech_embedders.values())), collapse, cache_dir) if speech_embedders else None
    out = {"n": int(audio.sum()), "n_text": int(len(inc)), "binary": binary, "daic_woz": 0 if extra is None else int(len(extra[1])),
           "subscales": {}}
    for sub in config.SUBSCALES:
        y = np.array([collapse[v] for v in inc[f"{sub}_band"]])
        ex = extra if sub == "depression" else None
        rows = {"Majority class": ("-", np.tile(np.eye(k)[np.bincount(y, minlength=k).argmax()], (len(y), 1)), everyone),
                "TF-IDF + logistic": ("text", _tfidf_proba(texts, y, k), everyone)}
        for n, (mod, X) in F.items():
            m = everyone if mod == "text" else audio
            if "SVM" in n:
                rows[n] = (mod, None, m)
                continue
            rows[n] = (mod, oof_proba(X[m], y[m], k), m)
            if n == primary and ex is not None:
                rows[f"{n} + DAIC-WOZ transfer"] = (mod, oof_proba(X[m], y[m], k, extra=ex), m)
        cv, _ = cross_validate(Xt, Xs, y, k, audio=audio)
        rows["Late fusion (primary)"] = ("text+speech", cv["fusion"][audio], audio)
        rows["Early fusion (concatenate)"] = ("text+speech", oof_proba(np.hstack([Xt, Xs])[audio], y[audio], k), audio)
        if "Primary text model on spoken transcript" in F:   # voice only, as when someone just talks to the app
            cvt, _ = cross_validate(F["Primary text model on spoken transcript"][1][audio], Xs[audio], y[audio], k)
            rows["Late fusion (spoken transcript + voice)"] = ("speech->text+speech", cvt["fusion"], audio)
        rows[f"DistilBERT + PCA ({PCA_K}) head"] = ("text", oof_proba(Xt, y, k, pca=PCA_K), everyone)   # fewer weights for a small n
        if k > 2:                                          # ordinal and multinomial are identical for 2 classes
            rows["DistilBERT + multinomial head (CP1 plan)"] = ("text", oof_proba(Xt, y, k, ordinal=False), everyone)
        if not prof.empty:                                 # interpretable stand-in for the CP1 LIWC baseline
            rows[f"Emotion profile ({prof.shape[1]} probabilities)"] = ("emotion", oof_proba(prof.to_numpy()[audio], y[audio], k), audio)
        res = {"_class_counts": np.bincount(y[audio], minlength=k).tolist(), "_class_counts_text": np.bincount(y, minlength=k).tolist()}
        for n, (mod, P, m) in rows.items():
            yy = y[m]
            pred = _svm_pred(F[n][1][m], yy) if P is None else P.argmax(1)
            res[n] = {"modality": mod, "n": int(m.sum()), **report(yy, pred, P), "ci95": _ci(yy, pred)}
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
    L = [f"# MESA model comparison ({'binary: normal vs elevated' if b else '3-class'}, leave-one-participant-out)", "",
         f"{out['n_text']} participants with text, {out['n']} of them with audio. Frozen transformers + logistic head unless named. "
         f"Chance macro F1 is about {0.5 if b else 0.33}; 'Majority class' is the floor."
         + (f" The '+ DAIC-WOZ transfer' row adds {out['daic_woz']} DAIC-WOZ interviews to the depression speech head." if out.get("daic_woz") else ""), ""]
    for sub, res in out["subscales"].items():
        res = dict(res)
        counts, counts_text = res.pop("_class_counts"), res.pop("_class_counts_text", None)
        L += [f"## {sub}", "", f"Class counts: {counts_text} (text), {counts} (with audio)", "",
              "| Model | Modality | n | Macro F1 [95% CI] | Accuracy | Kappa | AUC |", "|---|---|---|---|---|---|---|"]
        for n, m in res.items():
            auc = f"{m['auc_ovr']:.2f}" if "auc_ovr" in m else "n/a"
            L.append(f"| {n} | {m['modality']} | {m.get('n', '')} | {m['macro_f1']:.2f} [{m['ci95'][0]:.2f}, {m['ci95'][1]:.2f}] | {m['accuracy']:.2f} | {m['kappa']:+.2f} | {auc} |")
        L.append("")

    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    ap.add_argument("--binary", action="store_true", help="normal vs elevated instead of 3 bands")
    a = ap.parse_args()
    from .embed import EmotionSpeech, EmotionText, EmpathFeatures, GloveAverage, SpeechEmbedder, TextEmbedder
    from .speech_baseline import EGeMAPS, compare_features
    from .transcribe import Transcriber
    run(a.data, {**{k: TextEmbedder(v) for k, v in TEXT_MODELS.items()}, EMOTION_TEXT: EmotionText(),
                 "Empath categories (LIWC substitute)": EmpathFeatures(), "GloVe average": GloveAverage()},
        {**{k: SpeechEmbedder(v) for k, v in SPEECH_MODELS.items()}, EMOTION_SPEECH: EmotionSpeech(), "eGeMAPS (88 voice features)": EGeMAPS()},
        compare_features, binary=a.binary,
        asr=Transcriber())


if __name__ == "__main__":
    main()
