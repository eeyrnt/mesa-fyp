"""Train and evaluate text-only, speech-only and fused models on frozen embeddings, then save them.

Usage:  python -m ml.train --data data/raw
Per DASS subscale it runs leave-one-participant-out CV. Heads are ordinal (ml/heads.Ordinal): a ">= mild" model, which
is the binary normal vs elevated screen, and a ">= moderate" model, combined into the 3 bands. The fusion weight alpha is tuned on an inner
leave-one-out inside each training set, so no test participant influences it. Participants without usable audio
(text-only consent) train and test the text head only; speech, fusion and the paired tests use participants with
audio. --daic adds DAIC-WOZ (ml/daic.py) to the depression speech head's training data; it is off by default because
it gave no consistent gain on MESA (see ml.compare, row '+ DAIC-WOZ transfer').
Encoders: each modality averages two frozen encoders (embed.final_text: DistilBERT + emotion DistilRoBERTa;
embed.final_speech: Wav2Vec2 layer 6 + IEMOCAP Wav2Vec2), one head each (heads.Averaged). Chosen by the
leave-one-participant-out comparison in ml.boost; --single-encoder gives the earlier DistilBERT + Wav2Vec2 model.
"""
import argparse
import datetime
import json
from pathlib import Path

import joblib
import numpy as np
from scipy.stats import binomtest, wilcoxon
from sklearn.metrics import confusion_matrix

from . import config, daic, dass
from .embed import cached, file_key
from .evaluate import macro_f1, report
from .fusion import fuse, tune_alpha
from .heads import fit_clf, proba_full
from .ingest import build_table


def _loo(Xt, Xs, y, audio, pool, k, C, extra, pca=None, splits=(None, None)):
    """Leave one out inside `pool`: the text head trains on everyone else in the pool, the speech head on everyone
    else with audio (plus `extra`). Rows outside the pool, and speech rows without audio, stay zero."""
    Pt, Ps = np.zeros((len(y), k)), np.zeros((len(y), k))
    for j in pool:
        rest = pool[pool != j]
        Pt[j] = proba_full(fit_clf(Xt[rest], y[rest], C, pca=pca, split=splits[0]), Xt[[j]], k)[0]
        if audio[j]:
            ra = rest[audio[rest]]
            Ps[j] = proba_full(fit_clf(Xs[ra], y[ra], C, extra, split=splits[1]), Xs[[j]], k)[0]
    return Pt, Ps


def cross_validate(Xt, Xs, y, k, C=0.1, audio=None, extra=None, pca=None, splits=(None, None), log=None):
    """Out-of-fold probabilities for every participant (speech and fusion rows are zero where audio is False).
    pca = components for the text head (fitted inside each training fold)."""
    audio = np.ones(len(y), bool) if audio is None else np.asarray(audio, bool)
    everyone = np.arange(len(y))
    Pt, Ps = _loo(Xt, Xs, y, audio, everyone, k, C, extra, pca, splits)
    Pf, alphas = np.zeros_like(Pt), []
    for j in everyone[audio]:
        pool = everyone[everyone != j]
        it, is_ = _loo(Xt, Xs, y, audio, pool, k, C, extra, pca, splits)
        m = pool[audio[pool]]
        a = tune_alpha(it[m], is_[m], y[m], macro_f1)
        Pf[j] = fuse(Pt[j], Ps[j], a)
        alphas.append(a)
        if log:
            log(len(alphas), int(audio.sum()))
    return {"text": Pt, "speech": Ps, "fusion": Pf}, alphas


def bootstrap(y, preds: dict, B: int, seed: int = config.SEED):
    """Participant-level bootstrap: 95% CI of macro F1 and paired fusion-vs-single differences."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(y), size=(B, len(y)))
    f1 = {c: np.array([macro_f1(y[i], p[i]) for i in idx]) for c, p in preds.items()}
    ci = {c: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for c, v in f1.items()}
    diffs = {}
    for other in ("text", "speech"):
        d = f1["fusion"] - f1[other]
        diffs[f"fusion_minus_{other}"] = {
            "mean": float(d.mean()),
            "ci95": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))],
            "p_one_sided": float((d <= 0).mean()),  # share of resamples where fusion is not better
        }
    return ci, diffs


def mcnemar(y, preds: dict) -> dict:
    """Exact McNemar (Dietterich, 1998): fusion vs each single modality on the same participants.
    b = only fusion right, c = only the other right; two-sided exact binomial on the b + c discordant people."""
    out = {}
    for other in ("text", "speech"):
        f_ok, o_ok = preds["fusion"] == y, preds[other] == y
        b, c = int((f_ok & ~o_ok).sum()), int((~f_ok & o_ok).sum())
        out[f"fusion_vs_{other}"] = {"only_fusion_right": b, "only_other_right": c,
                                     "p_two_sided": float(binomtest(b, b + c, 0.5).pvalue) if b + c else 1.0}
    return out


def wilcoxon_test(y, probs: dict) -> dict:
    """CP1's Wilcoxon signed-rank test, paired on participants: the probability each model gives the true class."""
    true = {c: p[np.arange(len(y)), y] for c, p in probs.items()}
    out = {}
    for other in ("text", "speech"):
        d = true["fusion"] - true[other]
        nz = int((np.abs(d) > 1e-9).sum())
        p = float(wilcoxon(d, zero_method="wilcox").pvalue) if nz else 1.0
        out[f"fusion_vs_{other}"] = {"median_diff": float(np.median(d)), "n_nonzero": nz, "p_two_sided": p}
    return out


def speech_matrix(inc, embed, cache_dir, kind="speech"):
    """Embeddings for participants with audio; zero rows for the rest (never used for speech)."""
    name = getattr(embed, "name", kind)
    rows = [cached(cache_dir, kind, r.participant, file_key(r.audio_path, name), lambda r=r: embed(r.audio_path))
            if r.has_audio else None for r in inc.itertuples()]
    dim = next(v.shape for v in rows if v is not None)
    return np.stack([np.zeros(dim, np.float32) if v is None else v for v in rows])


def daic_extra(speech_embed, collapse, cache_dir=config.EMB_DIR):
    """DAIC-WOZ depression data mapped with the same collapse as MESA, or None."""
    d = daic.load(speech_embed, cache_dir=cache_dir)
    return None if d is None else (d[0], np.array([collapse[b] for b in d[1]]))


def _text_matrix(inc, embed, cache_dir):
    name = getattr(embed, "name", "text")
    return np.stack([cached(cache_dir, "text", r.participant, name + r.text, lambda r=r: embed(r.text)) for r in inc.itertuples()])


def _matrix(inc, embed, mod, cache_dir):
    """Features and the encoder-A width (None for one encoder). An embed.Average is built from each part's own
    cache, so the parts are not recomputed."""
    one = _text_matrix if mod == "text" else speech_matrix
    parts = getattr(embed, "parts", None)
    if not parts:
        return one(inc, embed, cache_dir), None
    A, B = (one(inc, m, cache_dir) for m in parts)
    return np.hstack([A, B[:, len(getattr(parts[1], "labels", [])):]]), A.shape[1]


def _features(inc, text_embed, speech_embed, cache_dir, with_splits=False):
    (Xt, st), (Xs, ss) = _matrix(inc, text_embed, "text", cache_dir), _matrix(inc, speech_embed, "speech", cache_dir)
    return (Xt, Xs, (st, ss)) if with_splits else (Xt, Xs)


def _markdown(res):
    L = [f"# MESA results (n={res['n']} with text and speech, {res['n_text']} with text; "
         f"{'3-class' if res['collapse3'] else '5-class'}, leave-one-participant-out)", "",
         "| Subscale | Condition | Macro F1 [95% CI] | Accuracy | W. precision | W. recall | Kappa | AUC |", "|---|---|---|---|---|---|---|---|"]
    for sub, r in res["subscales"].items():
        for c in ("text", "speech", "fusion"):
            m = r["metrics"][c]
            L.append(f"| {sub} | {c} | {m['macro_f1']:.3f} [{r['ci95'][c][0]:.3f}, {r['ci95'][c][1]:.3f}] | {m['accuracy']:.3f} | "
                     f"{m['precision_weighted']:.3f} | {m['recall_weighted']:.3f} | {m['kappa']:+.3f} | {m.get('auc_ovr', float('nan')):.3f} |")
    m = sum(len(r["paired"]) for r in res["subscales"].values())
    L += ["", f"Fusion vs single modality (paired bootstrap, one-sided p = share of resamples where fusion is not better; "
              f"Bonferroni p = p x {m}, capped at 1):", ""]
    for sub, r in res["subscales"].items():
        for name, d in r["paired"].items():
            L.append(f"- {sub} {name}: mean {d['mean']:+.3f}, CI [{d['ci95'][0]:+.3f}, {d['ci95'][1]:+.3f}], "
                     f"p={d['p_one_sided']:.3f}, Bonferroni p={min(1.0, d['p_one_sided'] * m):.3f}")
    L += ["", "Exact McNemar test (same participants; counts are people only one model got right; Bonferroni p = p x "
              f"{m}):", ""]
    for sub, r in res["subscales"].items():
        for name, d in r["mcnemar"].items():
            L.append(f"- {sub} {name}: only fusion right {d['only_fusion_right']}, only other right {d['only_other_right']}, "
                     f"p={d['p_two_sided']:.3f}, Bonferroni p={min(1.0, d['p_two_sided'] * m):.3f}")
    L += ["", "Wilcoxon signed-rank test, paired on participants (difference in the probability given to the true class; "
              f"Bonferroni p = p x {m}):", ""]
    for sub, r in res["subscales"].items():
        for name, d in r["wilcoxon"].items():
            L.append(f"- {sub} {name}: median difference {d['median_diff']:+.3f}, {d['n_nonzero']} non-zero pairs, "
                     f"p={d['p_two_sided']:.3f}, Bonferroni p={min(1.0, d['p_two_sided'] * m):.3f}")
    L += ["", "Text model on every participant (including text-only):", ""]
    for sub, r in res["subscales"].items():
        t = r["text_all"]
        L.append(f"- {sub}: macro F1 {t['macro_f1']:.3f}, accuracy {t['accuracy']:.3f} (n={res['n_text']})")
    if res.get("daic_woz"):
        L += ["", f"Depression speech head also trained on {res['daic_woz']} DAIC-WOZ interviews (PHQ-8 mapped to the same classes)."]
    return "\n".join(L)


def run(data_dir, text_embed, speech_embed, models_dir=config.MODELS, results_dir=config.RESULTS,
        cache_dir=config.EMB_DIR, collapse3=True, C=0.1, boot=1000, pca=None, daic=False, log=None):
    """log(subscale, rounds done, rounds in total) is called after each held-out participant (the app's live demo)."""
    df = build_table(str(data_dir))
    inc = df[df.included].reset_index(drop=True)
    audio = inc.has_audio.to_numpy(bool)
    if audio.sum() < 10:
        raise SystemExit(f"Only {int(audio.sum())} usable participants with audio. Need at least 10 to cross-validate.\n"
                         + df.loc[~df.included | ~df.has_audio, ["participant", "exclude_reason", "audio_issue"]].to_string(index=False))
    Xt, Xs, splits = _features(inc, text_embed, speech_embed, cache_dir, with_splits=True)

    k = 3 if collapse3 else 5
    collapse = dass.COLLAPSE_3 if collapse3 else list(range(5))
    extra = daic_extra(speech_embed, collapse, cache_dir) if daic else None
    heads, res = {}, {"n": int(audio.sum()), "n_text": int(len(inc)), "collapse3": collapse3, "C": C, "pca": pca,
                      "daic_woz": 0 if extra is None else int(len(extra[1])), "subscales": {}}
    for sub in config.SUBSCALES:
        y = np.array([collapse[v] for v in inc[f"{sub}_band"]])
        ex = extra if sub == "depression" else None
        probs, alphas = cross_validate(Xt, Xs, y, k, C, audio, ex, pca, splits,
                                        log=log and (lambda i, n, sub=sub: log(sub, i, n)))
        ya, pa = y[audio], {c: p[audio] for c, p in probs.items()}       # paired comparison: participants with audio
        preds = {c: p.argmax(axis=1) for c, p in pa.items()}
        ci, diffs = bootstrap(ya, preds, boot)
        res["subscales"][sub] = {
            "class_counts": np.bincount(ya, minlength=k).tolist(), "class_counts_text": np.bincount(y, minlength=k).tolist(),
            "metrics": {c: report(ya, preds[c], pa[c]) for c in preds},
            "text_all": report(y, probs["text"].argmax(1), probs["text"]),
            "ci95": ci, "paired": diffs, "mcnemar": mcnemar(ya, preds), "wilcoxon": wilcoxon_test(ya, pa),
            "alpha_per_fold": alphas,
            "confusion_fusion": confusion_matrix(ya, preds["fusion"], labels=list(range(k))).tolist(),
        }
        alpha = tune_alpha(pa["text"], pa["speech"], ya, macro_f1)
        heads[sub] = {"text": fit_clf(Xt, y, C, pca=pca, split=splits[0]), "speech": fit_clf(Xs[audio], ya, C, ex, split=splits[1]), "alpha": alpha, "k": k,
                      "collapse3": collapse3}

    models_dir, results_dir = Path(models_dir), Path(results_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(heads, models_dir / "mesa_heads.joblib")
    meta = {"trained_at": datetime.datetime.now().isoformat(timespec="seconds"), "n": res["n"], "n_text": res["n_text"],
            "daic_woz": res["daic_woz"], "collapse3": collapse3, "pca": pca, "head": "ordinal" if splits == (None, None) else "ordinal, encoder average", "data": str(data_dir),
            "text_model": getattr(text_embed, "name", "?"), "speech_model": getattr(speech_embed, "name", "?")}
    (models_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    (results_dir / "results.json").write_text(json.dumps(res, indent=2))
    (results_dir / "results.md").write_text(_markdown(res))
    print(_markdown(res))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    ap.add_argument("--five-class", action="store_true", help="use all 5 DASS bands instead of 3")
    ap.add_argument("--C", type=float, default=0.1, help="inverse L2 strength; smaller = more regularised")
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--pca", type=int, help="PCA components before the text head (e.g. 10); default none")
    ap.add_argument("--speech", choices=["wav2vec2", "egemaps"], default="wav2vec2", help="speech features")
    ap.add_argument("--daic", action="store_true", help="add DAIC-WOZ to the depression speech head (tried, not primary)")
    ap.add_argument("--single-encoder", action="store_true", help="DistilBERT and Wav2Vec2 only (the pre-final model)")
    ap.add_argument("--out", help="write models/ and results/ under this folder instead (e.g. a live demo on synthetic data)")
    a = ap.parse_args()
    from pathlib import Path
    from .embed import SpeechEmbedder, TextEmbedder, final_speech, final_text
    ap_single = a.single_encoder or a.speech == "egemaps" or a.daic
    dirs = {"models_dir": Path(a.out) / "models", "results_dir": Path(a.out) / "results"} if a.out else {}
    if a.speech == "egemaps":
        from .speech_baseline import EGeMAPS
    speech = EGeMAPS() if a.speech == "egemaps" else SpeechEmbedder() if ap_single else final_speech()
    run(a.data, TextEmbedder() if ap_single else final_text(), speech, collapse3=not a.five_class, C=a.C, boot=a.boot, pca=a.pca, daic=a.daic, **dirs)


if __name__ == "__main__":
    main()
