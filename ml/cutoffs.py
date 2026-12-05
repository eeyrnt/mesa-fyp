"""Experiment: tuned ordinal cut-offs instead of argmax (not the primary model).

Usage:  python -m ml.cutoffs --data data/raw   (writes results/cutoffs.md and .json)
The primary model picks the band with the highest probability. Here each training fold also picks its own cut-offs on
P(>= mild) and P(>= moderate), by an inner leave-one-out on that fold only (the same nesting as the fusion weight),
and the held-out participant is classified with them. No test participant influences its own cut-offs.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import config, dass
from .evaluate import macro_f1, report
from .fusion import fuse, tune_alpha
from .ingest import build_table
from .train import _features, _loo, bootstrap

GRID = np.round(np.arange(0.2, 0.81, 0.05), 2)


def decode(P, t1=0.5, t2=0.5):
    """3-band prediction from cut-offs on the cumulative probabilities P(>= mild) and P(>= moderate)."""
    P = np.atleast_2d(P)
    ge1, ge2 = P[:, 1] + P[:, 2], P[:, 2]
    return (ge1 >= t1).astype(int) + ((ge1 >= t1) & (ge2 >= t2))


def tune_cutoffs(P, y):
    """Cut-offs with the best macro F1 on validation data; ties go to the pair closest to (0.5, 0.5)."""
    best, pick = -1.0, (0.5, 0.5)
    for t1 in GRID:
        for t2 in GRID:
            s = macro_f1(y, decode(P, t1, t2))
            if s > best + 1e-12 or (abs(s - best) <= 1e-12 and abs(t1 - .5) + abs(t2 - .5) < abs(pick[0] - .5) + abs(pick[1] - .5)):
                best, pick = s, (float(t1), float(t2))
    return pick


def run(data_dir, text_embed, speech_embed, results_dir=config.RESULTS, cache_dir=config.EMB_DIR, C=0.1, boot=1000):
    inc = build_table(str(data_dir))
    inc = inc[inc.included].reset_index(drop=True)
    audio = inc.has_audio.to_numpy(bool)
    Xt, Xs = _features(inc, text_embed, speech_embed, cache_dir)
    everyone, out = np.arange(len(inc)), {"n": int(audio.sum()), "n_text": int(len(inc)), "subscales": {}}
    for sub in config.SUBSCALES:
        y = np.array([dass.COLLAPSE_3[v] for v in inc[f"{sub}_band"]])
        Pt, Ps = _loo(Xt, Xs, y, audio, everyone, 3, C, None)            # outer out-of-fold probabilities
        tuned = {c: np.zeros(len(y), int) for c in ("text", "speech", "fusion")}
        Pf, cuts = np.zeros_like(Pt), {c: [] for c in tuned}
        for j in everyone:
            pool = everyone[everyone != j]
            it, is_ = _loo(Xt, Xs, y, audio, pool, 3, C, None)             # inner out-of-fold, training fold only
            c = tune_cutoffs(it[pool], y[pool])
            tuned["text"][j] = decode(Pt[j], *c)[0]
            cuts["text"].append(c)
            if audio[j]:
                m = pool[audio[pool]]
                a = tune_alpha(it[m], is_[m], y[m], macro_f1)
                Pf[j] = fuse(Pt[j], Ps[j], a)
                for name, inner, outer in (("speech", is_[m], Ps[j]), ("fusion", fuse(it[m], is_[m], a), Pf[j])):
                    c = tune_cutoffs(inner, y[m])
                    tuned[name][j] = decode(outer, *c)[0]
                    cuts[name].append(c)
        ya, probs = y[audio], {"text": Pt, "speech": Ps, "fusion": Pf}
        argmax = {c: p[audio].argmax(1) for c, p in probs.items()}
        tuned_a = {c: p[audio] for c, p in tuned.items()}
        out["subscales"][sub] = {
            "argmax": {c: report(ya, argmax[c]) for c in argmax}, "tuned": {c: report(ya, tuned_a[c]) for c in tuned_a},
            "text_all": {"argmax": report(y, Pt.argmax(1)), "tuned": report(y, tuned["text"])},
            "ci95_tuned": bootstrap(ya, tuned_a, boot)[0],
            "cutoffs_mean": {c: np.mean(v, axis=0).round(2).tolist() for c, v in cuts.items()},
        }
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "cutoffs.json").write_text(json.dumps(out, indent=2))
    (results_dir / "cutoffs.md").write_text(_markdown(out))
    return out


def _markdown(r):
    L = ["# Experiment: tuned ordinal cut-offs vs highest probability (3-class macro F1, leave-one-participant-out)", "",
         f"{r['n_text']} participants with text, {r['n']} with audio. Cut-offs are tuned inside each training fold only.", "",
         "| Subscale | Condition | n | Highest probability (primary) | Tuned cut-offs [95% CI] | Kappa (primary, tuned) | Mean cut-offs (>= mild, >= moderate) |",
         "|---|---|---|---|---|---|---|"]
    for sub, s in r["subscales"].items():
        rows = [("text (all)", r["n_text"], s["text_all"]["argmax"], s["text_all"]["tuned"], None)]
        rows += [(c, r["n"], s["argmax"][c], s["tuned"][c], s["ci95_tuned"][c]) for c in ("text", "speech", "fusion")]
        for c, n, a, t, ci in rows:
            ci_s = f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else ""
            cut = s["cutoffs_mean"]["text" if c.startswith("text") else c]
            L.append(f"| {sub} | {c} | {n} | {a['macro_f1']:.2f} | {t['macro_f1']:.2f}{ci_s} | {a['kappa']:+.2f}, {t['kappa']:+.2f} | {cut[0]:.2f}, {cut[1]:.2f} |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    ap.add_argument("--boot", type=int, default=1000)
    a = ap.parse_args()
    from .embed import SpeechEmbedder, TextEmbedder
    print(_markdown(run(a.data, TextEmbedder(), SpeechEmbedder(), boot=a.boot)))


if __name__ == "__main__":
    main()
