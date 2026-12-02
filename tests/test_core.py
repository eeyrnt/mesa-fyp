import numpy as np
import pytest
from ml import dass, fusion, evaluate


def test_score_all_zero_and_all_three():
    assert dass.score({i: 0 for i in range(1, 22)}) == {"depression": 0, "anxiety": 0, "stress": 0}
    assert dass.score({i: 3 for i in range(1, 22)}) == {"depression": 42, "anxiety": 42, "stress": 42}


def test_band_boundaries():
    assert dass.band_index("depression", 9) == 0 and dass.band_index("depression", 10) == 1
    assert dass.band_index("anxiety", 7) == 0 and dass.band_index("anxiety", 8) == 1
    assert dass.band_index("stress", 33) == 3 and dass.band_index("stress", 34) == 4


def test_bad_input():
    with pytest.raises(ValueError):
        dass.score({1: 0})
    with pytest.raises(ValueError):
        dass.score({i: 4 for i in range(1, 22)})


def test_fusion_and_alpha():
    pt, ps = np.array([[0.9, 0.1]]), np.array([[0.1, 0.9]])
    assert np.allclose(fusion.fuse(pt, ps, 1.0), pt)
    assert np.allclose(fusion.fuse(pt, ps, 0.5), [[0.5, 0.5]])
    with pytest.raises(ValueError):
        fusion.fuse(pt, ps, 1.5)


def test_folds_are_disjoint_and_cover():
    y = np.array([0] * 10 + [1] * 8 + [2] * 3)
    folds = evaluate.make_folds(y)
    assert len(folds) == len(y) and all(len(te) == 1 for _, te in folds)  # leave one participant out
    all_test = np.concatenate([te for _, te in folds])
    assert sorted(all_test) == list(range(len(y)))
    for tr, te in folds:
        assert not set(tr) & set(te)


def test_ingest_and_qc_on_synthetic(tmp_path):
    from ml import synth, ingest, baselines
    synth.make(str(tmp_path), n=20, seed=1)
    df = ingest.build_table(str(tmp_path))
    assert len(df) == 20 and df.included.all()
    assert set(["depression_band", "anxiety_band", "stress_band"]) <= set(df.columns)
    res = baselines.text_baseline(df, "stress")
    assert 0 <= res["macro_f1"] <= 1


def test_exclusion_rules(tmp_path):
    import json
    from ml import synth, ingest
    synth.make(str(tmp_path), n=2, seed=2)
    d = tmp_path / "STU001"
    json.dump({str(i): (None if i <= 4 else 1) for i in range(1, 22)}, open(d / "dass.json", "w"))
    df = ingest.build_table(str(tmp_path)).set_index("participant")
    assert not df.loc["STU001", "included"] and "DASS" in df.loc["STU001", "exclude_reason"]
    assert df.loc["STU002", "included"]


def test_ingest_rejects_bad_files_without_crashing(tmp_path):
    import json
    import soundfile as sf
    from ml import synth, ingest
    synth.make(str(tmp_path), n=5, seed=4)
    x, sr = sf.read(tmp_path / "STU001" / "audio.wav")
    sf.write(tmp_path / "STU001" / "audio.wav", x, sr, subtype="PCM_24")    # 24-bit recorder output is fine
    json.dump({str(i): 7 for i in range(1, 22)}, open(tmp_path / "STU002" / "dass.json", "w"))
    json.dump({"Q1": 0}, open(tmp_path / "STU003" / "dass.json", "w"))
    (tmp_path / "STU004" / "audio.wav").write_bytes(b"not a wav")
    json.dump(["a", "b"], open(tmp_path / "STU005" / "text.json", "w"))
    df = ingest.build_table(str(tmp_path)).set_index("participant")
    assert df.loc["STU001", "included"]
    assert "ratings" in df.loc["STU002", "exclude_reason"]
    assert "item numbers" in df.loc["STU003", "exclude_reason"]
    assert df.loc["STU004", "included"] and not df.loc["STU004", "has_audio"]   # text-only participant
    assert "cannot read audio" in df.loc["STU004", "audio_issue"]
    assert "text.json" in df.loc["STU005", "exclude_reason"]
    assert not df.loc[["STU002", "STU003", "STU005"], "included"].any()


def test_text_baseline_single_class(tmp_path):
    import pandas as pd
    from ml import baselines
    df = pd.DataFrame({"included": True, "text": ["calm day"] * 6, "stress_band": [0] * 6})
    assert baselines.text_baseline(df, "stress")["accuracy"] == 1.0


def test_excluded_session_is_left_out(tmp_path, monkeypatch):
    from ml import config, ingest, synth
    synth.make(str(tmp_path), n=3, seed=1)
    monkeypatch.setattr(config, "EXCLUDED", {"STU002": "duplicate"})
    df = ingest.build_table(str(tmp_path)).set_index("participant")
    assert not df.loc["STU002", "included"] and df.loc["STU002", "exclude_reason"] == "duplicate"
    assert df.loc["STU001", "included"]


def test_ordinal_head_probabilities():
    from ml.heads import fit_clf, proba_full
    rng = np.random.default_rng(0)
    y = np.repeat([0, 1, 2], 10)
    X = rng.normal(size=(30, 4)) + 3 * y[:, None]               # severity shifts every feature
    P = proba_full(fit_clf(X, y), X, 3)
    assert np.allclose(P.sum(1), 1) and (P >= 0).all()
    sev = P @ np.arange(3)                                        # expected band rises with the true band
    assert sev[y == 0].mean() < sev[y == 1].mean() < sev[y == 2].mean()
    b = np.minimum(y, 1)                                          # 2 classes: same as a plain logistic head
    assert np.allclose(proba_full(fit_clf(X, b), X, 2), proba_full(fit_clf(X, b, ordinal=False), X, 2))
