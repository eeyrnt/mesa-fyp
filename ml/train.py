"""Train and evaluate text-only, speech-only and fused models on frozen embeddings, then save them.

Usage:  python -m ml.train --data data/raw
Per DASS subscale it runs participant-level stratified CV. The fusion weight alpha is tuned on an
inner CV inside each training fold, so no test participant influences it.
"""
import argparse
import datetime
import json
from pathlib import Path

import joblib
import numpy as np
from scipy.stats import binomtest
from sklearn.metrics import confusion_matrix

from . import config, dass
from .embed import cached, file_key
from .evaluate import macro_f1, make_folds, report
from .fusion import fuse, tune_alpha
from .heads import fit_clf, oof_proba, proba_full
from .ingest import build_table


def cross_validate(Xt, Xs, y, k, C=0.1):
    n = len(y)
    Pt, Ps, Pf = (np.zeros((n, k)) for _ in range(3))
    alphas = []
    for tr, te in make_folds(y):
        a = tune_alpha(oof_proba(Xt[tr], y[tr], k, C), oof_proba(Xs[tr], y[tr], k, C), y[tr], macro_f1)
        pt = proba_full(fit_clf(Xt[tr], y[tr], C), Xt[te], k)
        ps = proba_full(fit_clf(Xs[tr], y[tr], C), Xs[te], k)
        Pt[te], Ps[te], Pf[te] = pt, ps, fuse(pt, ps, a)
        alphas.append(a)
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


def _features(inc, text_embed, speech_embed, cache_dir):
    tname, sname = getattr(text_embed, "name", "text"), getattr(speech_embed, "name", "speech")
    Xt, Xs = [], []
    for i, r in enumerate(inc.itertuples(), 1):
        print(f"embedding {r.participant} ({i}/{len(inc)})", flush=True)
        Xt.append(cached(cache_dir, "text", r.participant, tname + r.text, lambda r=r: text_embed(r.text)))
        Xs.append(cached(cache_dir, "speech", r.participant, file_key(r.audio_path, sname), lambda r=r: speech_embed(r.audio_path)))
    return np.stack(Xt), np.stack(Xs)


def _markdown(res):
    L = [f"# MESA results (n={res['n']}, {'3-class' if res['collapse3'] else '5-class'})", "",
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
    L += ["", "The planned Wilcoxon signed-rank test on per-fold scores is not reported: with at most 5 folds its smallest "
              "possible two-sided p-value is 2/2^5 = 0.0625, above alpha = 0.05."]
    return "\n".join(L)


def run(data_dir, text_embed, speech_embed, models_dir=config.MODELS, results_dir=config.RESULTS,
        cache_dir=config.EMB_DIR, collapse3=True, C=0.1, boot=1000):
    df = build_table(str(data_dir))
    inc = df[df.included].reset_index(drop=True)
    if len(inc) < 10:
        raise SystemExit(f"Only {len(inc)} usable participants. Need at least 10 to cross-validate.\n"
                         + df.loc[~df.included, ["participant", "exclude_reason"]].to_string(index=False))
    Xt, Xs = _features(inc, text_embed, speech_embed, cache_dir)

    k = 3 if collapse3 else 5
    heads, res = {}, {"n": int(len(inc)), "collapse3": collapse3, "C": C, "subscales": {}}
    for sub in config.SUBSCALES:
        y = inc[f"{sub}_band"].to_numpy()
        if collapse3:
            y = np.array([dass.COLLAPSE_3[v] for v in y])
        probs, alphas = cross_validate(Xt, Xs, y, k, C)
        preds = {c: p.argmax(axis=1) for c, p in probs.items()}
        ci, diffs = bootstrap(y, preds, boot)
        res["subscales"][sub] = {
            "class_counts": np.bincount(y, minlength=k).tolist(),
            "metrics": {c: report(y, preds[c], probs[c]) for c in preds},
            "ci95": ci, "paired": diffs, "mcnemar": mcnemar(y, preds), "alpha_per_fold": alphas,
            "confusion_fusion": confusion_matrix(y, preds["fusion"], labels=list(range(k))).tolist(),
        }
        alpha = tune_alpha(oof_proba(Xt, y, k, C), oof_proba(Xs, y, k, C), y, macro_f1)
        heads[sub] = {"text": fit_clf(Xt, y, C), "speech": fit_clf(Xs, y, C), "alpha": alpha, "k": k, "collapse3": collapse3}

    models_dir, results_dir = Path(models_dir), Path(results_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(heads, models_dir / "mesa_heads.joblib")
    meta = {"trained_at": datetime.datetime.now().isoformat(timespec="seconds"), "n": res["n"], "collapse3": collapse3, "data": str(data_dir),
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
    a = ap.parse_args()
    from .embed import SpeechEmbedder, TextEmbedder
    run(a.data, TextEmbedder(), SpeechEmbedder(), collapse3=not a.five_class, C=a.C, boot=a.boot)


if __name__ == "__main__":
    main()
