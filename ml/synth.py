"""Synthetic sessions for plumbing tests ONLY. Signal is planted, so results mean nothing scientifically."""
import json, wave
from pathlib import Path
import numpy as np

LOW = ["I feel fine and calm", "classes are manageable", "I enjoy time with friends"]
HIGH = ["I feel overwhelmed and tired", "I cannot stop worrying about exams", "I feel alone and low"]


def make(root: str, n: int = 30, seed: int = 0):
    rng = np.random.default_rng(seed)
    for i in range(1, n + 1):
        d = Path(root) / f"STU{i:03d}"
        d.mkdir(parents=True, exist_ok=True)
        level = rng.choice([0.0, 0.5, 1.0], p=[0.5, 0.3, 0.2])
        dass = {str(k): int(np.clip(round(rng.normal(3 * level, 0.8)), 0, 3)) for k in range(1, 22)}
        (d / "dass.json").write_text(json.dumps(dass))
        pool = HIGH if level > 0.4 else LOW
        text = {f"C{j}": " ".join(rng.choice(pool, 3)) for j in (1, 2, 3)}
        (d / "text.json").write_text(json.dumps(text))
        t = np.arange(44100 * 2) / 44100
        f0 = 220 - 60 * level + rng.normal(0, 5)
        x = (0.3 * np.sin(2 * np.pi * f0 * t) * 32767).astype("<i2")
        with wave.open(str(d / "audio.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(x.tobytes())


if __name__ == "__main__":
    make("data/synthetic", 30)
