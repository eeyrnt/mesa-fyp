"""DAIC-WOZ (Gratch et al., 2014) as extra training data for the depression speech head (CP1 two-stage transfer).

Expected layout (download kept outside the repo, never committed):
  <DAIC_DIR>/train_split_Depression_AVEC2017.csv, dev_split_Depression_AVEC2017.csv, full_test_split.csv
  <DAIC_DIR>/300/300_AUDIO.wav, 300_TRANSCRIPT.csv, ...
Only the participant's turns are kept (the virtual interviewer is cut out), then the audio goes through the same
preprocessing and encoder as MESA. PHQ-8 is mapped to the five DASS-style bands by its standard cut-offs
(0-4, 5-9, 10-14, 15-19, 20+), so the same COLLAPSE_3 / COLLAPSE_2 maps apply.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf

from . import config
from .embed import cached, file_key

SPLITS = (("train_split_Depression_AVEC2017.csv", "PHQ8_Score"), ("dev_split_Depression_AVEC2017.csv", "PHQ8_Score"),
          ("full_test_split.csv", "PHQ_Score"))


def phq_band(score: float) -> int:
    return int(min(score // 5, 4))


def scores(root) -> dict:
    out = {}
    for f, col in SPLITS:
        p = Path(root) / f
        if p.exists():
            d = pd.read_csv(p)
            out.update(zip(d.Participant_ID.astype(int), d[col].astype(float)))
    return out


def participant_wav(folder: Path) -> Path:
    """Participant turns only, written once next to the original."""
    out = folder / "participant.wav"
    if out.exists():
        return out
    pid = folder.name
    x, sr = sf.read(folder / f"{pid}_AUDIO.wav", dtype="float32")
    t = pd.read_csv(folder / f"{pid}_TRANSCRIPT.csv", sep="\t")
    t = t[t.speaker.astype(str).str.strip().str.lower() == "participant"]
    parts = [x[int(a * sr): int(b * sr)] for a, b in zip(t.start_time, t.stop_time) if b > a]
    if not parts:
        raise ValueError(f"no participant speech in {folder}")
    sf.write(out, np.concatenate(parts), sr)
    return out


def load(speech_embed, root=None, cache_dir=config.EMB_DIR):
    """(X, bands) for every labelled session with audio, or None if DAIC-WOZ is not on this machine."""
    root = Path(config.DAIC_DIR if root is None else root)
    if not root.is_dir():
        return None
    name = getattr(speech_embed, "name", "speech")
    X, bands = [], []
    lab = sorted(scores(root).items())
    for i, (pid, score) in enumerate(lab, 1):
        folder = root / str(pid)
        if not (folder / f"{pid}_AUDIO.wav").exists() or not (folder / f"{pid}_TRANSCRIPT.csv").exists():
            continue
        try:
            wav = participant_wav(folder)
            X.append(cached(cache_dir, "daic", str(pid), file_key(wav, name), lambda: speech_embed(str(wav))))
        except Exception as e:   # one bad session should not stop the run
            print(f"DAIC-WOZ {pid} skipped: {e}", file=sys.stderr)
            continue
        bands.append(phq_band(score))
        print(f"DAIC-WOZ {pid} ({i}/{len(lab)})", flush=True)
    return (np.stack(X), np.array(bands)) if X else None


if __name__ == "__main__":   # precompute the embeddings: python -m ml.daic
    from .embed import SpeechEmbedder
    d = load(SpeechEmbedder())
    print("none found" if d is None else f"{len(d[1])} sessions, bands {np.bincount(d[1], minlength=5).tolist()}")
