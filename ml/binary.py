"""Binary screen (normal vs elevated) of the final 3-class model.

Usage:  python -m ml.binary   (writes results/binary.json)
No new model is trained: each held-out participant is called elevated when the final model gives P(>= mild) of 0.5 or
more, with the fusion weight tuned on 3-class macro F1 as in ml.train. These are the binary scores in the report.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import config, dass
from .evaluate import report
from .ingest import build_table
from .train import _features, bootstrap, cross_validate


def screen(P):
    """3-class probabilities -> [P(normal), P(elevated)]."""
    e = P[:, 1:].sum(1)
    return np.column_stack([1 - e, e])


def run(data_dir, text_embed, speech_embed, results_dir=config.RESULTS, cache_dir=config.EMB_DIR, boot=1000):
    inc = build_table(str(data_dir))
    inc = inc[inc.included].reset_index(drop=True)
    audio = inc.has_audio.to_numpy(bool)
    Xt, Xs, splits = _features(inc, text_embed, speech_embed, cache_dir, with_splits=True)
    out = {"n": int(audio.sum()), "n_text": len(inc), "subscales": {}}
    for sub in config.SUBSCALES:
        y3 = np.array([dass.COLLAPSE_3[v] for v in inc[f"{sub}_band"]])
        y = (y3 > 0).astype(int)
        P = {c: screen(p) for c, p in cross_validate(Xt, Xs, y3, 3, audio=audio, splits=splits)[0].items()}
        call = {c: (p[:, 1] >= .5).astype(int) for c, p in P.items()}
        ci, diffs = bootstrap(y[audio], {c: v[audio] for c, v in call.items()}, boot)
        out["subscales"][sub] = {
            "class_counts": np.bincount(y[audio], minlength=2).tolist(),
            "metrics": {c: report(y[audio], call[c][audio], P[c][audio]) for c in P},
            "text_all": report(y, call["text"], P["text"]), "ci95": ci, "paired": diffs}
    Path(results_dir).mkdir(parents=True, exist_ok=True)
    (Path(results_dir) / "binary.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    from .embed import final_speech, final_text
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(config.DATA_RAW))
    r = run(ap.parse_args().data, final_text(), final_speech())
    for s, v in r["subscales"].items():
        print(s, {c: (round(m["macro_f1"], 2), [round(x, 2) for x in v["ci95"][c]], round(m["kappa"], 2)) for c, m in v["metrics"].items()})
