"""Frozen embedding extractors (no training of the transformers) with on-disk caching.
Real models are loaded lazily, so importing this file does not need torch."""
import hashlib
from pathlib import Path

import numpy as np

from . import config, speech_prep


def _device() -> str:
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def file_key(path, tag: str) -> str:
    """Cache key that changes when the file is replaced or edited, not just when its path changes."""
    p = Path(path)
    s = p.stat()
    return f"{tag}|{p}|{s.st_size}|{s.st_mtime_ns}"


def cached(cache_dir, kind: str, pid: str, key: str, fn) -> np.ndarray:
    d = Path(cache_dir) / kind
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{pid}_{hashlib.sha1(key.encode()).hexdigest()[:12]}.npy"
    if f.exists():
        return np.load(f)
    v = np.asarray(fn(), dtype=np.float32)
    np.save(f, v)
    return v


class TextEmbedder:
    """DistilBERT, mean-pooled. Texts longer than 512 tokens are chunked and averaged."""

    def __init__(self, model_name: str = config.TEXT_MODEL):
        self.name = model_name
        self._m = None

    def _load(self):
        if self._m is None:
            from transformers import AutoModel, AutoTokenizer
            self.dev = _device()
            self.tok = AutoTokenizer.from_pretrained(self.name)
            self._m = AutoModel.from_pretrained(self.name).to(self.dev).eval()

    def __call__(self, text: str) -> np.ndarray:
        import torch
        self._load()
        ids = self.tok(text, add_special_tokens=False)["input_ids"] or [self.tok.unk_token_id]
        vecs, weights = [], []
        for i in range(0, len(ids), 510):
            chunk = [self.tok.cls_token_id] + ids[i:i + 510] + [self.tok.sep_token_id]
            x = torch.tensor([chunk], device=self.dev)
            with torch.no_grad():
                h = self._m(input_ids=x).last_hidden_state[0]
            vecs.append(h.mean(0).cpu().numpy())
            weights.append(len(chunk))
        return np.average(vecs, axis=0, weights=weights)


class SpeechEmbedder:
    """Wav2Vec2 (or HuBERT), one hidden layer mean-pooled over time, then averaged over segments."""

    def __init__(self, model_name: str = config.SPEECH_MODEL, layer: int = config.SPEECH_LAYER,
                 diarise: bool = config.USE_DIARISATION):
        self.model_name, self.layer, self.diarise = model_name, layer, diarise
        self.name = f"{model_name}-L{layer}"
        self._m = None

    def _load(self):
        if self._m is None:
            from transformers import AutoModel, Wav2Vec2FeatureExtractor   # AutoModel: also loads HuBERT
            self.dev = _device()
            self.fe = Wav2Vec2FeatureExtractor.from_pretrained(self.model_name)
            self._m = AutoModel.from_pretrained(self.model_name).to(self.dev).eval()

    def __call__(self, path: str) -> np.ndarray:
        import torch
        self._load()
        x = speech_prep.prepare(path, diarise=self.diarise)
        segs = speech_prep.segments(x)
        if not segs:
            raise ValueError(f"No usable speech found in {path}")
        vecs = []
        for s in segs:
            inp = self.fe(s, sampling_rate=config.SR, return_tensors="pt")
            with torch.no_grad():
                out = self._m(inp.input_values.to(self.dev), output_hidden_states=True)
            vecs.append(out.hidden_states[self.layer][0].mean(0).cpu().numpy())
        return np.mean(vecs, axis=0)


def _labels(model_name):
    """Emotion names from the model config only (no weights), so cached runs still know them."""
    from transformers import AutoConfig
    c = AutoConfig.from_pretrained(model_name)
    return [c.id2label[i] for i in range(c.num_labels)]


def _softmax(z):
    e = np.exp(z - z.max())
    return e / e.sum()


class EmotionText:
    """Public text emotion classifier (7 Ekman-style emotions). Returns [emotion probabilities | mean-pooled last layer];
    `labels` names the first len(labels) values. Chunked like TextEmbedder, averaged by chunk length."""

    def __init__(self, model_name: str = config.EMOTION_TEXT_MODEL):
        self.name, self._m = model_name, None
        self.labels = _labels(model_name)

    def _load(self):
        if self._m is None:
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            self.dev = _device()
            self.tok = AutoTokenizer.from_pretrained(self.name)
            self._m = AutoModelForSequenceClassification.from_pretrained(self.name).to(self.dev).eval()

    def __call__(self, text: str) -> np.ndarray:
        import torch
        self._load()
        ids = self.tok(text, add_special_tokens=False)["input_ids"] or [self.tok.unk_token_id]
        vecs, weights = [], []
        for i in range(0, len(ids), 510):
            chunk = [self.tok.cls_token_id] + ids[i:i + 510] + [self.tok.sep_token_id]
            with torch.no_grad():
                out = self._m(input_ids=torch.tensor([chunk], device=self.dev), output_hidden_states=True)
            vecs.append(np.concatenate([_softmax(out.logits[0].cpu().numpy()), out.hidden_states[-1][0].mean(0).cpu().numpy()]))
            weights.append(len(chunk))
        return np.average(vecs, axis=0, weights=weights)


class EmotionSpeech:
    """Wav2Vec2-base fine-tuned on IEMOCAP (4 emotions). Returns [emotion probabilities | mean-pooled last layer],
    averaged over the same 20 s segments as SpeechEmbedder. Last layer, because fine-tuning changes the top layers most."""

    def __init__(self, model_name: str = config.EMOTION_SPEECH_MODEL):
        self.name, self._m = model_name, None
        self.labels = _labels(model_name)

    def _load(self):
        if self._m is None:
            from transformers import AutoFeatureExtractor, AutoModelForAudioClassification
            self.dev = _device()
            self.fe = AutoFeatureExtractor.from_pretrained(self.name)
            self._m = AutoModelForAudioClassification.from_pretrained(self.name).to(self.dev).eval()

    def __call__(self, path: str) -> np.ndarray:
        import torch
        self._load()
        segs = speech_prep.segments(speech_prep.prepare(path))
        if not segs:
            raise ValueError(f"No usable speech found in {path}")
        vecs = []
        for s in segs:
            inp = self.fe(s, sampling_rate=config.SR, return_tensors="pt")
            with torch.no_grad():
                out = self._m(inp.input_values.to(self.dev), output_hidden_states=True)
            vecs.append(np.concatenate([_softmax(out.logits[0].cpu().numpy()), out.hidden_states[-1][0].mean(0).cpu().numpy()]))
        return np.mean(vecs, axis=0)


class EmpathFeatures:
    """Empath (Fast et al., 2016): ~194 LIWC-style word categories, normalised by word count. Free substitute for
    LIWC-22. `categories` names the columns, for interpretation."""
    name = "empath"

    def __init__(self):
        from empath import Empath
        self._e = Empath()
        self.categories = sorted(self._e.analyze("x", normalize=True))

    def __call__(self, text: str) -> np.ndarray:
        r = self._e.analyze(text, normalize=True) if text.strip() else {}
        return np.array([r.get(c, 0.0) for c in self.categories], dtype=np.float32)


class GloveAverage:
    """Mean GloVe vector of the in-vocabulary words: the lightweight non-Transformer baseline (CP1's CNN-GloVe
    cannot be trained from scratch on this sample size)."""

    def __init__(self, model_name: str = "glove-wiki-gigaword-100"):
        self.name, self._kv = model_name, None

    def __call__(self, text: str) -> np.ndarray:
        import re
        if self._kv is None:
            import gensim.downloader
            self._kv = gensim.downloader.load(self.name)
        words = [w for w in re.findall(r"[a-z']+", text.lower()) if w in self._kv]
        return np.mean([self._kv[w] for w in words], axis=0) if words else np.zeros(self._kv.vector_size, np.float32)


class Average:
    """Two encoders for one modality (the final model): returns [a | b], b without its emotion probabilities;
    heads.Averaged trains a head on each part and averages them. Chosen over a single encoder by the
    leave-one-participant-out comparison in ml.boost."""

    def __init__(self, a, b):
        self.parts, self.name = (a, b), f"{a.name}+{b.name}"

    def _load(self):
        for m in self.parts:
            getattr(m, "_load", lambda: None)()

    def __call__(self, x):
        a, b = self.parts
        return np.concatenate([a(x), b(x)[len(getattr(b, "labels", [])):]])


def final_text():
    return Average(TextEmbedder(), EmotionText())


def final_speech():
    return Average(SpeechEmbedder(), EmotionSpeech())
