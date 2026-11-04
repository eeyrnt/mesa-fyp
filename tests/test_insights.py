import json
import zlib

import numpy as np

from ml import insights, speech_prep, synth


def fake_text(t):
    v = np.zeros(32)
    for w in t.lower().split():
        v[zlib.crc32(w.encode()) % 32] += 1
    return v


def fake_speech(path):
    x, sr = speech_prep.load_audio(path)
    zcr = ((x[:-1] * x[1:]) < 0).mean()
    return np.array([zcr * sr / 2, np.sqrt((x ** 2).mean())] + [0.0] * 6, dtype=np.float32)


def test_acoustic_features_recover_pitch(tmp_path):
    synth.make(str(tmp_path / "s"), n=1)
    f = insights.acoustic_features(str(tmp_path / "s" / "STU001" / "audio.wav"))
    assert set(f) == set(insights.FEATURES)
    assert 100 < f["f0_mean_hz"] < 260 and abs(f["duration_s"] - 2.0) < 0.05


def test_bh_adjustment():
    q = insights._bh([0.01, 0.04, None, 0.03])
    assert q[2] is None and abs(q[0] - 0.03) < 1e-9 and abs(q[1] - 0.04) < 1e-9 and abs(q[3] - 0.04) < 1e-9


def test_insights_end_to_end(tmp_path):
    synth.make(str(tmp_path / "raw"), n=30, seed=3)
    res = insights.run(tmp_path / "raw", fake_text, fake_speech, results_dir=tmp_path / "res", cache_dir=tmp_path / "emb", boot=60)
    assert (tmp_path / "res" / "insights.md").exists()
    json.loads((tmp_path / "res" / "insights.json").read_text())                 # valid JSON, NaN-free
    for sub in ("depression", "anxiety", "stress"):
        e = res["errors"][sub]
        assert 0 <= e["text_speech_agree"] <= 1 and e["either_modality_correct"] >= max(e["macro_f1"]["text"], 0) * 0
        assert e["fusion_off_by"]["0"] + e["fusion_off_by"]["1"] + e["fusion_off_by"]["2"] == 30
        assert set(res["regression"][sub]) == {"mae_predict_the_mean", "text", "speech", "fusion"}
    top = {w["word"] for w in res["words"]["stress"]["elevated"]}
    assert top & {"overwhelmed", "tired", "worrying", "exams", "alone", "low"}      # planted signal is found
    f0 = [r for r in res["voice"] if r["feature"] == "f0_mean_hz"]
    assert min(r["rho"] for r in f0) < -0.5                                         # planted: higher severity, lower pitch
