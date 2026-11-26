"""Speech to text with Whisper, run locally (no audio leaves the machine). Lets the text models read what people say,
not only what they write. Transcripts of participant audio are cached under data/ (gitignored) like the embeddings."""
import hashlib
from pathlib import Path

from . import config, speech_prep
from .embed import _device, file_key


class Transcriber:
    def __init__(self, model_name: str = config.ASR_MODEL):
        self.name = model_name
        self._p = None

    def _load(self):
        if self._p is None:
            from transformers import pipeline
            dev = _device()   # MPS was slower than CPU for Whisper in testing, so only CUDA is used
            self._p = pipeline("automatic-speech-recognition", model=self.name, device=dev if dev == "cuda" else "cpu")

    def __call__(self, path: str) -> str:
        x, sr = speech_prep.load_audio(path)
        x = speech_prep.resample(x, sr)
        if len(x) < config.SR or float(abs(x).max()) < 1e-3:   # under 1 s or silent: Whisper invents text on silence
            return ""
        x = speech_prep.normalise_peak(x)                     # mics without auto gain record quietly; Whisper needs level
        self._load()
        return self._p({"raw": x, "sampling_rate": config.SR}, chunk_length_s=30, batch_size=4)["text"].strip()


def cached_transcript(cache_dir, pid: str, audio_path: str, asr) -> str:
    d = Path(cache_dir) / "transcript"
    d.mkdir(parents=True, exist_ok=True)
    key = file_key(audio_path, getattr(asr, "name", "asr"))
    f = d / f"{pid}_{hashlib.sha1(key.encode()).hexdigest()[:12]}.txt"
    if not f.exists():
        f.write_text(asr(audio_path))
    return f.read_text()


if __name__ == "__main__":
    import sys
    print(Transcriber()(sys.argv[1]))
