"""Learning curve: how macro F1 changes with the number of training participants.

Usage:  python -m ml.learning_curve --data data/raw [--draws 30]   (writes results/learning_curve.md, .json, .png)
For each sample size, `draws` random subsets of participants are taken and scored with the same
leave-one-participant-out primary heads as ml.train (text on everyone, speech on participants with audio).
The full sample is a single draw. If F1 is still rising at the largest size, more data is expected to help.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import config, dass
from .evaluate import macro_f1
from .heads import oof_proba
from .ingest import build_table
from .train import _features

CHANCE = 1 / 3


def _sizes(n: int, start: int = 10, step: int = 5) -> list:
    return sorted({*range(start, n, step), n}) if n >= start else [n]


def curve(X, y, k, draws, seed=config.SEED) -> list:
    """[{n, mean, sd, draws}] of macro F1 for growing random subsets of (X, y)."""
    rng, out = np.random.default_rng(seed), []
    for n in _sizes(len(y)):
        reps = 1 if n == len(y) else draws
        f1 = []
        for _ in range(reps):
            idx = rng.choice(len(y), n, replace=False)
            f1.append(macro_f1(y[idx], oof_proba(X[idx], y[idx], k).argmax(1)))
        out.append({"n": int(n), "mean": float(np.mean(f1)), "sd": float(np.std(f1)), "draws": reps})
    return out


def run(data_dir, text_embed, speech_embed, results_dir=config.RESULTS, cache_dir=config.EMB_DIR, draws=30):
    df = build_table(str(data_dir))
    inc = df[df.included].reset_index(drop=True)
    audio = inc.has_audio.to_numpy(bool)
    Xt, Xs = _features(inc, text_embed, speech_embed, cache_dir)
    out = {"n_text": int(len(inc)), "n_audio": int(audio.sum()), "draws": draws, "curves": {}}
    for sub in config.SUBSCALES:
        y = np.array([dass.COLLAPSE_3[v] for v in inc[f"{sub}_band"]])
        out["curves"][sub] = {"text": curve(Xt, y, 3, draws), "speech": curve(Xs[audio], y[audio], 3, draws)}
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "learning_curve.json").write_text(json.dumps(out, indent=2))
    (results_dir / "learning_curve.md").write_text(_markdown(out))
    _plot(out, results_dir / "learning_curve.png")
    print(_markdown(out))
    return out


def _markdown(out):
    L = ["# Learning curve (3-class macro F1, leave-one-participant-out)", "",
         f"{out['n_text']} participants with text, {out['n_audio']} with audio. Each size is the mean (SD) over "
         f"{out['draws']} random subsets; the largest size is the full sample. Chance is about 0.33.", ""]
    for sub, c in out["curves"].items():
        L += [f"## {sub}", "", "| Participants | Text | Speech |", "|---|---|---|"]
        rows = {p["n"]: [p, None] for p in c["text"]}
        for p in c["speech"]:
            rows.setdefault(p["n"], [None, None])[1] = p
        cell = lambda p: "" if p is None else f"{p['mean']:.2f} ({p['sd']:.2f})"
        L += [f"| {n} | {cell(t)} | {cell(s)} |" for n, (t, s) in sorted(rows.items())]
        L.append("")
    return "\n".join(L)


def _plot(out, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = {"depression": "#2a78d6", "anxiety": "#e8740c", "stress": "#1a9e6c"}   # fixed order, colorblind-safe
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, mod in zip(axes, ("text", "speech")):
        for sub, c in out["curves"].items():
            n = [p["n"] for p in c[mod]]
            m, sd = np.array([p["mean"] for p in c[mod]]), np.array([p["sd"] for p in c[mod]])
            ax.plot(n, m, marker="o", ms=4, lw=2, color=colors[sub], label=sub.capitalize())
            ax.fill_between(n, m - sd, m + sd, color=colors[sub], alpha=0.12, lw=0)
        ax.axhline(CHANCE, color="#888", ls="--", lw=1)
        ax.text(ax.get_xlim()[0], CHANCE + 0.01, " chance", color="#666", fontsize=8)
        ax.set_title(f"{mod.capitalize()} model", fontsize=11)
        ax.set_xlabel("Participants used")
        ax.grid(axis="y", color="#e5e5e5", lw=0.8)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Macro F1 (mean ± SD)")
    axes[0].set_ylim(0, 0.8)
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    ap.add_argument("--draws", type=int, default=30)
    a = ap.parse_args()
    from .embed import SpeechEmbedder, TextEmbedder
    run(a.data, TextEmbedder(), SpeechEmbedder(), draws=a.draws)


if __name__ == "__main__":
    main()
