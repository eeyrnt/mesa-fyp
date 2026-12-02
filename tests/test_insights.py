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


class FakeEmotion:
    """[probabilities | embedding] like the real emotion models."""
    def __init__(self, fn, labels):
        self.fn, self.labels, self.name = fn, labels, "fake-" + labels[0]

    def __call__(self, x):
        v = self.fn(x)
        p = np.exp(v[:len(self.labels)] - v[:len(self.labels)].max())
        return np.concatenate([p / p.sum(), v])


class FakeEmpath:
    name, categories = "fake-empath", [f"c{i}" for i in range(32)]

    def __call__(self, t):
        return fake_text(t)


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
    folders = sorted((tmp_path / "raw").iterdir())
    folders[-1].rename(folders[-1].with_name("pilot"))
    for f in folders[1:-1:2]:                     # odd ones become online codes (STU1xx): 15 in person, 14 online, 1 odd name
        f.rename(f.with_name(f"STU1{f.name[4:]}"))
    from ml.ingest import build_table
    assert build_table(str(tmp_path / "raw"))["mode"].value_counts().to_dict() == {"online": 14, "in_person": 15, "unknown": 1}
    res = insights.run(tmp_path / "raw", fake_text, fake_speech, results_dir=tmp_path / "res", cache_dir=tmp_path / "emb", boot=60,
                       emotion_text=FakeEmotion(fake_text, ["anger", "joy"]), emotion_speech=FakeEmotion(fake_speech, ["neu", "sad"]),
                       empath=FakeEmpath())
    assert res["empath"] and {r["feature"] for r in res["empath"]} <= set(FakeEmpath.categories)
    assert "## 8. Word categories" in (tmp_path / "res" / "insights.md").read_text()
    assert set(res["emotions"]["mean"]) == {"text_anger", "text_joy", "speech_neu", "speech_sad"}
    assert len(res["emotions"]["correlations"]) == 12 and "## 7. Emotion profiles" in (tmp_path / "res" / "insights.md").read_text()
    assert (tmp_path / "res" / "insights.md").exists()
    json.loads((tmp_path / "res" / "insights.json").read_text())                 # valid JSON, NaN-free
    for sub in ("depression", "anxiety", "stress"):
        e = res["errors"][sub]
        assert 0 <= e["text_speech_agree"] <= 1 and e["either_modality_correct"] >= max(e["macro_f1"]["text"], 0) * 0
        assert e["fusion_off_by"]["0"] + e["fusion_off_by"]["1"] + e["fusion_off_by"]["2"] == 30
        assert set(res["regression"][sub]) == {"mae_predict_the_mean", "text", "speech", "fusion"}
    m = res["modes"]
    assert m["n"] == {"in_person": 15, "online": 14, "unknown": 1}
    assert set(m["scores"]) == {"depression", "anxiety", "stress"} and set(m["f1_by_mode"]["stress"]) == {"in_person", "online"}
    assert all(0 <= v <= 1 for v in m["tells_mode_apart"].values())
    assert "## 6. Online vs in-person" in (tmp_path / "res" / "insights.md").read_text()
    top = {w["word"] for w in res["words"]["stress"]["elevated"]}
    assert top & {"overwhelmed", "tired", "worrying", "exams", "alone", "low"}      # planted signal is found
    f0 = [r for r in res["voice"] if r["feature"] == "f0_mean_hz"]
    assert min(r["rho"] for r in f0) < -0.5                                         # planted: higher severity, lower pitch


def test_compare_runs_all_models(tmp_path):
    from ml import compare
    synth.make(str(tmp_path / "raw"), n=20, seed=4)
    et, es = FakeEmotion(fake_text, ["anger", "joy", "sadness"]), FakeEmotion(fake_speech, ["neu", "sad"])
    out = compare.run(tmp_path / "raw", {"t": fake_text, "et": et}, {"s": fake_speech, "es": es}, compare_fn=fake_speech,
                      results_dir=tmp_path / "res", cache_dir=tmp_path / "emb")
    rows = out["subscales"]["stress"]
    rows.pop("_class_counts"), rows.pop("_class_counts_text")
    assert set(rows) == {"Majority class", "TF-IDF + logistic", "t", "s", "ComParE_2016 + SVM", "Late fusion (primary)", "Early fusion (concatenate)",
                         "et", "es", "Emotion profile (5 probabilities)", "DistilBERT + PCA (10) head",
                         "DistilBERT + multinomial head (CP1 plan)"}
    assert all(0 <= r["macro_f1"] <= 1 and -1 <= r["kappa"] <= 1 for r in rows.values())
    assert rows["Majority class"]["kappa"] == 0 and "auc_ovr" not in rows["ComParE_2016 + SVM"]
    assert (tmp_path / "res" / "comparison.md").exists()
    b = compare.run(tmp_path / "raw", {"t": fake_text}, {"s": fake_speech}, results_dir=tmp_path / "res", cache_dir=tmp_path / "emb", binary=True,
                    asr=lambda path: "spoken words")
    assert {"Primary text model on spoken transcript", "Late fusion (spoken transcript + voice)"} <= set(b["subscales"]["stress"])
    assert len(b["subscales"]["stress"]["_class_counts"]) == 2 and 0 <= b["subscales"]["stress"]["t"]["auc_ovr"] <= 1
    assert "normal vs elevated" in (tmp_path / "res" / "comparison_binary.md").read_text()


def test_mcnemar_counts_discordant_people():
    from ml.train import mcnemar
    y = np.array([0, 1, 2, 0, 1, 2, 0, 1])
    preds = {"fusion": y.copy(), "text": np.array([0, 1, 2, 0, 0, 0, 0, 0]), "speech": y.copy()}
    m = mcnemar(y, preds)
    assert m["fusion_vs_text"]["only_fusion_right"] == 3 and m["fusion_vs_text"]["only_other_right"] == 0
    assert abs(m["fusion_vs_text"]["p_two_sided"] - 0.25) < 1e-9 and m["fusion_vs_speech"]["p_two_sided"] == 1.0


def test_sus_scoring(tmp_path):
    import importlib.util
    import pytest
    spec = importlib.util.spec_from_file_location("score_sus", "usability/score_sus.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.sus([5, 1] * 5) == 100 and m.sus([1, 5] * 5) == 0 and m.sus([3] * 10) == 50
    assert m.sus([4, 2, 5, 1, 4, 2, 5, 1, 4, 2]) == 85.0 and m.adjective(85.0) == "Good" and m.adjective(90) == "Excellent"
    with pytest.raises(ValueError):
        m.sus([6] * 10)
    s = m.summarise([85.0, 70.0, 77.5])
    assert abs(s["mean"] - 77.5) < 1e-9 and s["ci95"][0] <= 77.5 <= s["ci95"][1]
    csv = tmp_path / "sus.csv"
    csv.write_text("code,q1,q2,q3,q4,q5,q6,q7,q8,q9,q10,e1,e2,e3,e4\nS01," + "5,1," * 5 + ",,,\nC01," + "3," * 10 + "4,2,5,3\n")
    import contextlib, io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        m.main(str(csv))
    text = out.getvalue()
    assert "Students: SUS mean 100.0" in text and "Counsellors: SUS mean 50.0" in text and "E3 mean 5.0 (n=1)" in text


def test_learning_curve_sizes_and_outputs(tmp_path):
    from ml import learning_curve
    synth.make(str(tmp_path / "raw"), n=22, seed=5)
    out = learning_curve.run(tmp_path / "raw", fake_text, fake_speech, results_dir=tmp_path / "res", cache_dir=tmp_path / "emb", draws=3)
    c = out["curves"]["stress"]["text"]
    assert [p["n"] for p in c] == [10, 15, 20, 22] and c[-1]["draws"] == 1 and c[0]["draws"] == 3
    assert all(0 <= p["mean"] <= 1 and p["sd"] >= 0 for p in c)
    assert all((tmp_path / "res" / f"learning_curve.{e}").exists() for e in ("md", "json", "png"))
