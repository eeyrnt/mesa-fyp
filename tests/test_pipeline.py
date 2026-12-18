import zlib

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ml import speech_prep, synth, train
from ml.predict import Predictor


def fake_text(t):
    v = np.zeros(32)
    for w in t.lower().split():
        v[zlib.crc32(w.encode()) % 32] += 1
    return v


def fake_speech(path):
    x, sr = speech_prep.load_audio(path)
    zcr = ((x[:-1] * x[1:]) < 0).mean()
    return np.array([zcr * sr / 2, np.sqrt((x ** 2).mean())] + [0.0] * 6, dtype=np.float32)


def test_speech_prep_on_synthetic(tmp_path):
    synth.make(str(tmp_path), n=1)
    x = speech_prep.prepare(str(tmp_path / "STU001" / "audio.wav"))
    assert abs(len(x) - 2 * 16000) < 800                 # 44.1k -> 16k, little trimmed
    assert abs(np.abs(x).max() - 10 ** (-3 / 20)) < 1e-3  # peak at -3 dB
    segs = speech_prep.segments(np.zeros(16000 * 45, dtype=np.float32))
    assert [len(s) for s in segs] == [320000, 320000, 80000]


def test_vad_removes_silence():
    x = np.concatenate([np.zeros(16000), 0.5 * np.sin(np.linspace(0, 2000, 16000)), np.zeros(16000)]).astype(np.float32)
    assert len(speech_prep.vad_trim(x, 16000)) < 20000


def test_qc_ignores_loud_bumps(tmp_path):
    import soundfile as sf
    from ml.audio_qc import check_wav
    x = 0.02 * np.sin(np.linspace(0, 40000, 48000 * 5)).astype(np.float32)   # quiet but continuous speech-level tone
    x[::48000] = 0.99                                                        # a few loud knocks
    sf.write(tmp_path / "a.wav", x, 48000, subtype="PCM_16")
    assert check_wav(str(tmp_path / "a.wav"))["silence_frac"] < 0.2


def test_encoder_average_head():
    from ml.heads import fit_clf, proba_full
    rng = np.random.default_rng(0)
    y = np.array([0, 1, 2] * 10)
    X = np.hstack([rng.normal(size=(30, 4)) + y[:, None], rng.normal(size=(30, 6))])
    clf = fit_clf(X, y, split=4)
    P = proba_full(clf, X, 3)
    assert np.allclose(P.sum(1), 1) and (P.argmax(1) == y).mean() > 0.6
    a, b = clf.heads_
    assert np.allclose(P, (proba_full(a, X[:, :4], 3) + proba_full(b, X[:, 4:], 3)) / 2)


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    d = tmp_path_factory.mktemp("run")
    synth.make(str(d / "raw"), n=30, seed=3)
    (d / "raw" / "STU030" / "audio.wav").unlink()        # a text-only participant
    res = train.run(d / "raw", fake_text, fake_speech, models_dir=d / "models", results_dir=d / "results",
                    cache_dir=d / "emb", boot=30)
    return d, res


def test_train_outputs(trained):
    d, res = trained
    assert (d / "models" / "mesa_heads.joblib").exists() and (d / "results" / "results.md").exists()
    for sub in ("depression", "anxiety", "stress"):
        r = res["subscales"][sub]
        assert set(r["metrics"]) == {"text", "speech", "fusion"}
        assert all(0 <= m["macro_f1"] <= 1 for m in r["metrics"].values())
        assert all(0 <= a <= 1 for a in r["alpha_per_fold"]) and len(r["alpha_per_fold"]) == 29
        assert set(r["wilcoxon"]) == {"fusion_vs_text", "fusion_vs_speech"}
        assert all(0 <= w["p_two_sided"] <= 1 for w in r["wilcoxon"].values())
    assert res["n"] == 29 and res["n_text"] == 30 and res["daic_woz"] == 0
    assert sum(res["subscales"]["stress"]["class_counts_text"]) == 30


def test_daic_woz_loader_and_extra_training_data(tmp_path):
    import pandas as pd
    import soundfile as sf
    from ml import daic
    root = tmp_path / "daic"
    t = np.linspace(0, 4, 4 * 16000, endpoint=False)
    for pid, score in ((300, 2), (301, 7), (302, 16)):
        (root / str(pid)).mkdir(parents=True)
        sf.write(root / str(pid) / f"{pid}_AUDIO.wav", (0.3 * np.sin(2 * np.pi * (150 + pid) * t)).astype(np.float32), 16000)
        pd.DataFrame({"start_time": [0.0, 2.0], "stop_time": [1.5, 3.5], "speaker": ["Ellie", "Participant"],
                      "value": ["hi", "hello"]}).to_csv(root / str(pid) / f"{pid}_TRANSCRIPT.csv", sep="\t", index=False)
    pd.DataFrame({"Participant_ID": [300, 301], "PHQ8_Score": [2, 7]}).to_csv(root / "train_split_Depression_AVEC2017.csv", index=False)
    pd.DataFrame({"Participant_ID": [302], "PHQ_Score": [16]}).to_csv(root / "full_test_split.csv", index=False)
    X, bands = daic.load(fake_speech, root=root, cache_dir=tmp_path / "emb")
    assert X.shape == (3, 8) and bands.tolist() == [0, 1, 3]                   # PHQ-8 cut-offs 5, 10, 15, 20
    assert abs(sf.info(root / "300" / "participant.wav").duration - 1.5) < 0.01  # interviewer turns removed
    rng = np.random.default_rng(0)
    Xt, Xs, y = rng.normal(size=(12, 4)), rng.normal(size=(12, 8)), np.array([0, 1, 2] * 4)
    probs, alphas = train.cross_validate(Xt, Xs, y, 3, extra=(X, np.array([0, 1, 2])))
    assert probs["fusion"].shape == (12, 3) and len(alphas) == 12


def test_cache_is_reused(trained):
    d, _ = trained
    assert len(list((d / "emb" / "text").glob("*.npy"))) == 30


def test_predictor_modalities(trained):
    d, _ = trained
    p = Predictor(d / "models", text_embed=fake_text, speech_embed=fake_speech)
    wav = str(d / "raw" / "STU001" / "audio.wav")
    both = p.predict(text="I feel overwhelmed and tired", audio_path=wav)
    assert both["stress"]["band"] in ("normal", "mild", "moderate_or_above")
    assert abs(sum(both["stress"]["probabilities"].values()) - 1) < 0.01
    assert p.predict(text="hello")["stress"]["modality_weights"] == {"text": 1.0, "speech": 0.0}
    assert p.predict(audio_path=wav)["stress"]["modality_weights"] == {"text": 0.0, "speech": 1.0}
    with pytest.raises(ValueError):
        p.predict()


def test_too_few_participants(tmp_path):
    synth.make(str(tmp_path / "raw"), n=5)
    with pytest.raises(SystemExit):
        train.run(tmp_path / "raw", fake_text, fake_speech, models_dir=tmp_path / "m", results_dir=tmp_path / "r",
                  cache_dir=tmp_path / "e")


def test_api(trained, monkeypatch):
    import api.main as m
    d, _ = trained
    monkeypatch.setattr(m, "_predictor", Predictor(d / "models", text_embed=fake_text, speech_embed=fake_speech))
    monkeypatch.setattr(m, "_warmed", False)
    c = TestClient(m.app)
    assert c.post("/api/warm").json() == {"ready": True} and m._warmed
    assert c.post("/predict").status_code == 400
    wav = d / "raw" / "STU001" / "audio.wav"
    r = c.post("/predict", data={"text": "I feel fine"}, files={"audio": ("a.wav", wav.read_bytes(), "audio/wav")})
    assert r.status_code == 200 and "disclaimer" in r.json() and "depression" in r.json()["results"]


def test_api_reads_spoken_words(trained, monkeypatch):
    """A voice-only answer is transcribed, so the text head scores it too."""
    import api.main as m
    d, _ = trained
    monkeypatch.setattr(m, "_predictor", Predictor(d / "models", text_embed=fake_text, speech_embed=fake_speech,
                                                   asr=lambda path: "I have been so stressed"))
    monkeypatch.setattr(m, "_warmed", True)
    wav = (d / "raw" / "STU001" / "audio.wav").read_bytes()
    j = TestClient(m.app).post("/predict", files={"audio": ("a.wav", wav, "audio/wav")}).json()
    assert j["transcript"] == "I have been so stressed"
    assert any(r["modality_weights"]["text"] > 0 for r in j["results"].values())   # fused, not speech-only


def test_api_without_models(monkeypatch, tmp_path):
    import api.main as m
    from ml import config
    monkeypatch.setattr(m, "_predictor", None)
    monkeypatch.setattr(config, "MODELS", tmp_path)
    monkeypatch.setattr("ml.predict.config.MODELS", tmp_path)
    r = TestClient(m.app).post("/predict", data={"text": "hi"})
    assert r.status_code == 503


def test_api_rejects_bad_input(trained, monkeypatch):
    import api.main as m
    d, _ = trained
    monkeypatch.setattr(m, "_predictor", Predictor(d / "models", text_embed=fake_text, speech_embed=fake_speech))
    c = TestClient(m.app)
    assert c.post("/predict", data={"text": "   "}).status_code == 400
    r = c.post("/predict", files={"audio": ("a.wav", b"not audio", "audio/wav")})
    assert r.status_code == 400 and "cannot read audio" in r.json()["detail"]
    monkeypatch.setattr(m, "MAX_UPLOAD_MB", 0)
    assert c.post("/predict", files={"audio": ("a.wav", b"x", "audio/wav")}).status_code == 413


def test_predictor_refuses_changed_embedder(trained):
    import json
    from ml.predict import ModelMismatch

    class Named:
        def __init__(self, fn, name):
            self.fn, self.name = fn, name

        def __call__(self, x):
            return self.fn(x)

    d, _ = trained
    meta = json.loads((d / "models" / "meta.json").read_text())
    (d / "models" / "meta.json").write_text(json.dumps({**meta, "speech_model": "wav2vec2-L6"}))
    try:
        Predictor(d / "models", text_embed=fake_text, speech_embed=Named(fake_speech, "wav2vec2-L6"))
        with pytest.raises(ModelMismatch):
            Predictor(d / "models", text_embed=fake_text, speech_embed=Named(fake_speech, "wav2vec2-L9"))
    finally:
        (d / "models" / "meta.json").write_text(json.dumps(meta))


def test_file_key_changes_when_audio_replaced(tmp_path):
    import os
    from ml.embed import file_key
    f = tmp_path / "a.wav"
    f.write_bytes(b"one")
    k1 = file_key(f, "tag")
    f.write_bytes(b"two!")
    os.utime(f, ns=(1, 1))
    assert file_key(f, "tag") != k1


def test_app_pages_and_results(trained, monkeypatch):
    import api.main as m
    from ml import config
    d, _ = trained
    monkeypatch.setattr(config, "MODELS", d / "models")
    monkeypatch.setattr(config, "RESULTS", d / "results")
    c = TestClient(m.app)
    for page in ("/", "/student", "/counsellor", "/research"):
        assert c.get(page).status_code == 200
    r = c.get("/api/results").json()
    assert r["trained"] and r["results"]["n"] >= 10 and "subscales" in r["results"]


def test_app_dass_scoring_matches_ml():
    """The student view scores the DASS-21 in the browser; it must use the same items and cut-offs as ml/dass.py."""
    import json
    import re
    from pathlib import Path
    from ml import dass
    js = Path("api/static/app.js").read_text()
    grab = lambda name: json.loads(re.sub(r"(\w+):", r'"\1":', re.search(rf"const {name} = (\{{.*?\}});", js).group(1)))
    assert {k: tuple(v) for k, v in grab("DASS_ITEMS").items()} == dass.ITEMS
    assert {k: tuple(v) for k, v in grab("DASS_CUT").items()} == dass.CUTOFFS


def test_run_endpoint(monkeypatch, tmp_path):
    """The research page's terminal: fixed commands only, real steps shown, crisis text never scored, saved results printed."""
    import api.main as m
    from api import demo
    from ml import config

    class P:
        meta = {"text_model": "fake"}
        heads = {}
        _te = staticmethod(lambda t: np.zeros(4))
        def predict(self, text):
            return {"stress": {"band": "mild", "probabilities": {"normal": .2, "mild": .7, "moderate_or_above": .1}}}
    monkeypatch.setattr(m, "warm_predictor", lambda: P())
    (tmp_path / "results.md").write_text("# Title\n| a | bb |\n|---|---|\n| 1 | 2 |\n")
    monkeypatch.setattr(config, "RESULTS", tmp_path)
    c = TestClient(m.app)
    run = lambda **b: c.post("/api/run", json=b)
    assert run(command="rm -rf").status_code == 422 and run(command="predict", text=" ").status_code == 400
    assert "STRESS: mild" in run(command="predict", text="busy week").text
    crisis = run(command="predict", text="I want to die").text
    assert "Befrienders" in crisis and "STRESS" not in crisis
    assert run(command="results").text.splitlines() == ["Title", "a  bb", "-  --", "1  2"]
    demo._busy.acquire()
    try:
        assert "Someone else" in run(command="train").text
    finally:
        demo._busy.release()
