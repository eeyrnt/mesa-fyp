"""Load trained heads and score a new text and/or audio file."""
import json
from pathlib import Path

import joblib

from . import config, dass
from .embed import SpeechEmbedder, TextEmbedder
from .fusion import fuse
from .heads import proba_full


class ModelMismatch(RuntimeError):
    """The embedders configured now differ from the ones the heads were trained on."""


class Predictor:
    def __init__(self, models_dir=None, text_embed=None, speech_embed=None, asr=None):
        d = Path(models_dir or config.MODELS)                    # read at call time, so config can change
        self.heads = joblib.load(d / "mesa_heads.joblib")      # FileNotFoundError if not trained yet
        self.meta = json.loads((d / "meta.json").read_text())
        self._te = text_embed or TextEmbedder()                 # cheap: models load on first call
        self._se = speech_embed or SpeechEmbedder()
        self._asr = asr                                         # optional Transcriber: spoken words also go to the text head
        for key, emb in (("text_model", self._te), ("speech_model", self._se)):
            trained, now = self.meta.get(key), getattr(emb, "name", None)
            if trained not in (None, "?") and now is not None and trained != now:
                raise ModelMismatch(f"Models were trained with {trained} but ml/config.py now gives {now}. "
                                    "Retrain (python -m ml.train) or revert the config.")

    def warm(self):
        """Load both encoders now (a few seconds locally, up to a minute on a cold cloud CPU) so the first real
        prediction is fast. Safe to call repeatedly."""
        self._te("warm up")
        for m in (self._se, self._asr):
            load = getattr(m, "_load", None)
            if load:
                load()

    def transcribe(self, audio_path) -> str:
        return self._asr(audio_path) if self._asr and audio_path else ""

    def predict(self, text=None, audio_path=None) -> dict:
        if not text and not audio_path:
            raise ValueError("Provide text, audio, or both")
        vt = self._te(text)[None] if text else None
        vs = self._se(audio_path)[None] if audio_path else None
        out = {}
        for sub, h in self.heads.items():
            k = h["k"]
            pt = proba_full(h["text"], vt, k)[0] if vt is not None else None
            ps = proba_full(h["speech"], vs, k)[0] if vs is not None else None
            if pt is not None and ps is not None:
                a = h["alpha"]
                p, w = fuse(pt, ps, a), {"text": a, "speech": 1 - a}
            elif pt is not None:
                p, w = pt, {"text": 1.0, "speech": 0.0}
            else:
                p, w = ps, {"text": 0.0, "speech": 1.0}
            labels = dass.BANDS_3 if h["collapse3"] else dass.BANDS
            i = int(p.argmax())
            out[sub] = {"band": labels[i], "confidence": round(float(p[i]), 3),
                        "probabilities": {l: round(float(v), 3) for l, v in zip(labels, p)},
                        "modality_weights": {m: round(float(v), 3) for m, v in w.items()}}
        return out
