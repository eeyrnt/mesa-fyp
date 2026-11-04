"""Speech preprocessing per CP1: mono, 16 kHz, drop silence (VAD), peak-normalise to -3 dB, segment."""
import os
import wave
from math import gcd

import numpy as np
from scipy.signal import resample_poly

from . import config


def load_audio(path: str):
    """Return (mono float32 signal in [-1, 1], sample rate). Raises ValueError if the file is not readable audio."""
    try:
        import soundfile as sf
    except ImportError:
        sf = None
    if sf is not None:
        try:
            x, sr = sf.read(path, dtype="float32", always_2d=True)
        except sf.SoundFileError as e:
            raise ValueError(f"cannot read audio: {e}") from e
        return x.mean(axis=1), sr
    try:
        with wave.open(path, "rb") as w:
            sr, width, ch = w.getframerate(), w.getsampwidth(), w.getnchannels()
            raw = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as e:
        raise ValueError(f"cannot read audio: {e}") from e
    if width != 2:
        raise ValueError("Install soundfile to read non 16-bit WAV files")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def resample(x: np.ndarray, sr: int, target: int = config.SR) -> np.ndarray:
    if sr == target:
        return x
    g = gcd(sr, target)
    return resample_poly(x, target // g, sr // g).astype(np.float32)


def vad_trim(x: np.ndarray, sr: int, db: float = config.VAD_DB, frame_ms: int = 25) -> np.ndarray:
    """Energy-based voice activity detection: keep frames within `db` of the loudest frame."""
    n = int(sr * frame_ms / 1000)
    m = len(x) // n
    if m == 0:
        return x
    frames = x[: m * n].reshape(m, n)
    rms = np.sqrt((frames ** 2).mean(axis=1)) + 1e-12
    keep = rms >= rms.max() * 10 ** (db / 20)
    return frames[keep].reshape(-1)


def normalise_peak(x: np.ndarray, db: float = -3.0) -> np.ndarray:
    peak = float(np.abs(x).max()) if x.size else 0.0
    return x if peak == 0 else (x * (10 ** (db / 20) / peak)).astype(np.float32)


def participant_only(x: np.ndarray, sr: int, hf_token: str | None = None) -> np.ndarray:
    """OPTIONAL and UNTESTED. Keep only the participant's speech using pyannote diarisation.
    Assumes the participant is the speaker who talks the most. Needs: pip install pyannote.audio,
    a Hugging Face token (env HF_TOKEN) and accepting the model terms on huggingface.co.
    The argument name for the token differs between pyannote versions, so adjust if it errors."""
    import torch
    from pyannote.audio import Pipeline
    pipe = Pipeline.from_pretrained("pyannote/speaker-diarization-3.1",
                                    use_auth_token=hf_token or os.environ["HF_TOKEN"])
    dia = pipe({"waveform": torch.from_numpy(x)[None], "sample_rate": sr})
    turns = [(t.start, t.end, s) for t, _, s in dia.itertracks(yield_label=True)]
    talk = {}
    for a, b, s in turns:
        talk[s] = talk.get(s, 0.0) + (b - a)
    if not talk:
        return x
    main = max(talk, key=talk.get)
    pieces = [x[int(a * sr): int(b * sr)] for a, b, s in turns if s == main]
    return np.concatenate(pieces) if pieces else x


def prepare(path: str, diarise: bool = config.USE_DIARISATION) -> np.ndarray:
    x, sr = load_audio(path)
    x = resample(x, sr)
    if diarise:
        x = participant_only(x, config.SR)
    return normalise_peak(vad_trim(x, config.SR))


def segments(x: np.ndarray, sr: int = config.SR, seconds: float = config.SEG_SECONDS,
             min_seconds: float = config.MIN_SEG_SECONDS) -> list:
    step = int(seconds * sr)
    out = [x[i:i + step] for i in range(0, len(x), step)]
    if len(out) > 1 and len(out[-1]) < min_seconds * sr:
        out.pop()
    return [s for s in out if len(s) >= min(min_seconds * sr, len(x))]
