"""Recording quality checks from the CP1 protocol: >= 44.1 kHz WAV, no clipping, no excessive silence."""
import numpy as np

from .speech_prep import load_audio

MIN_RATE = 44100
MAX_CLIP_FRAC = 0.001
MAX_SILENCE_FRAC = 0.6
FULL_SCALE = 32767 / 32768  # largest positive 16-bit sample, as a float


def check_wav(path: str) -> dict:
    try:
        x, rate = load_audio(path)  # any bit depth soundfile can read (16/24/32-bit, float)
    except ValueError as e:
        return {"ok": False, "reason": str(e), "rate": 0}
    peak = float(np.abs(x).max()) if x.size else 0.0
    clip = float((np.abs(x) >= FULL_SCALE).mean()) if x.size else 1.0
    # 40 dB below the speech level, as in the VAD step. The level is the 99.9th percentile, not the peak, so a few
    # loud bumps (mic knocks, pops) do not make quiet speech count as silence (STU133, STU137).
    level = float(np.percentile(np.abs(x), 99.9)) if x.size else 0.0
    thr = level * (10 ** (-40 / 20))
    silence = float((np.abs(x) < thr).mean()) if x.size else 1.0
    problems = []
    if rate < MIN_RATE:
        problems.append(f"sample rate {rate} < {MIN_RATE}")
    if clip > MAX_CLIP_FRAC:
        problems.append(f"clipping {clip:.4f}")
    if silence > MAX_SILENCE_FRAC:
        problems.append(f"silence {silence:.2f}")
    return {"ok": not problems, "reason": "; ".join(problems), "rate": rate,
            "seconds": round(x.size / rate, 1), "clip_frac": clip, "silence_frac": silence}
