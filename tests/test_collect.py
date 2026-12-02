import json

import pytest
from fastapi.testclient import TestClient

from ml import ingest, synth


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MESA_DATA_DIR", str(tmp_path / "raw"))
    monkeypatch.setenv("MESA_PIN", "1234")
    import collect.server as s
    s._pin_fails.clear()
    return s, TestClient(s.app), tmp_path


SIG = "data:image/png;base64,iVBORw0KGgo="


def start(c, pin="1234", consent=True):
    agreed = [True] * 6 if consent else [True] * 5 + [False]
    return c.post("/api/start", json={"pin": pin, "consent": {"name": "Test Person", "agreed": agreed, "signature": SIG}})


def full_dass(v=1):
    return {str(i): v for i in range(1, 22)}


def test_pin_and_consent_gate(env):
    s, c, _ = env
    assert start(c, pin="0000").status_code == 403
    assert start(c, consent=False).status_code == 400
    assert start(c).json()["code"] == "STU001"


def test_empty_pin_env_blocks_everything(env, monkeypatch):
    s, c, _ = env
    monkeypatch.setenv("MESA_PIN", "")
    assert start(c, pin="").status_code == 403


def test_pin_lockout(env):
    s, c, _ = env
    for _ in range(10):
        start(c, pin="bad")
    assert start(c).status_code == 429


def test_save_validation_and_token(env):
    s, c, _ = env
    r = start(c).json()
    h = {"X-Token": r["token"]}
    url = f"/api/save/{r['code']}/dass"
    assert c.post(url, json=full_dass()).status_code == 403                  # no token
    assert c.post(url, json=full_dass(), headers={"X-Token": "wrong"}).status_code == 403
    assert c.post(url, json={"1": 0}, headers=h).status_code == 422          # incomplete
    assert c.post(url, json=full_dass(5), headers=h).status_code == 422      # out of range
    bad = full_dass(); bad["3"] = True
    assert c.post(url, json=bad, headers=h).status_code == 422               # bool is not a rating
    ok = full_dass(); ok["4"] = None                                         # skipped item allowed
    assert c.post(url, json=ok, headers=h).status_code == 200
    assert c.post(f"/api/save/{r['code']}/nonsense", json={}, headers=h).status_code == 404
    assert c.post("/api/save/../../etc/dass", json={}, headers=h).status_code in (400, 404)


def test_other_participant_cannot_overwrite(env):
    s, c, _ = env
    a, b = start(c).json(), start(c).json()
    r = c.post(f"/api/save/{a['code']}/dass", json=full_dass(), headers={"X-Token": b["token"]})
    assert r.status_code == 403


def test_full_session_is_readable_by_analysis_code(env):
    s, c, tmp = env
    r = start(c).json(); h = {"X-Token": r["token"]}; code = r["code"]
    assert c.post(f"/api/save/{code}/demographics", json={"age": 21, "gender": "Female", "year": "Year 3"}, headers=h).status_code == 200
    assert c.post(f"/api/save/{code}/dass", json=full_dass(2), headers=h).status_code == 200
    assert c.post(f"/api/save/{code}/text", json={"C1": "I feel tired", "C2": "exams", "C3": None}, headers=h).status_code == 200
    synth.make(str(tmp / "synth"), n=1)
    wav = (tmp / "synth" / "STU001" / "audio.wav").read_bytes()
    qc = c.post(f"/api/audio/{code}", content=wav, headers={"Content-Type": "audio/wav"}).json()
    assert qc["ok"] and qc["rate"] == 44100
    assert c.post(f"/api/audio/{code}", content=b"not a wav").status_code == 400
    assert c.post(f"/api/interview_log/{code}", json=[{"t": 0, "event": "start"}]).status_code == 200
    assert c.post(f"/api/checklist/{code}", json={"recording_saved": True, "notes": ""}).status_code == 200

    df = ingest.build_table(str(tmp / "raw"))
    row = df.iloc[0]
    assert row.participant == code and bool(row.included), row.exclude_reason
    assert row.stress_score == 28 and row.stress_band == 3 and row.depression_band == 4   # 28: severe (stress), extremely severe (depression)
    st = json.loads((tmp / "raw" / code / "status.json").read_text())
    assert sorted(st["sections"]) == ["dass", "demographics", "text"] and st["checklist_done"] and (tmp / "raw" / code / "audio.wav").exists()


def test_local_only_endpoints(env):
    s, c, _ = env
    code = start(c).json()["code"]
    remote = TestClient(s.app, client=("10.0.0.5", 50000))
    assert remote.get("/session").status_code == 403 and c.get("/session").status_code == 200
    assert remote.post(f"/api/audio/{code}", content=b"x").status_code == 403
    assert remote.get("/take").status_code == 200
    assert c.get("/survey").status_code == 404 and c.get("/interview").status_code == 404      # old two-device flow is gone


def test_withdraw_deletes_and_code_is_not_reused(env):
    s, c, tmp = env
    r = start(c).json()
    remote = TestClient(s.app, client=("10.0.0.5", 50000))
    assert remote.delete(f"/api/participant/{r['code']}").status_code == 403
    assert remote.delete(f"/api/participant/{r['code']}", headers={"X-Token": r["token"]}).status_code == 200
    assert not (tmp / "raw" / r["code"]).exists()
    assert start(c).json()["code"] == "STU002"


def test_single_computer_session_flow(env):
    s, c, tmp = env
    remote = TestClient(s.app, client=("10.0.0.5", 50000))
    assert remote.post("/api/start_local", json={"consent_collected": True}).status_code == 403   # other devices cannot use it
    assert remote.get("/session").status_code == 403
    assert c.get("/session").status_code == 200
    assert c.post("/api/start_local", json={"consent_collected": False}).status_code == 400
    r = c.post("/api/start_local", json={"consent_collected": True}).json()
    code, h = r["code"], {"X-Token": r["token"]}
    assert code == "STU001"
    assert c.post(f"/api/save/{code}/dass", json=full_dass(), headers=h).status_code == 200   # same token rules as the PIN flow
    assert c.post(f"/api/save/{code}/dass", json=full_dass()).status_code == 403
    synth.make(str(tmp / "synth"), n=1)
    wav = (tmp / "synth" / "STU001" / "audio.wav").read_bytes()
    assert c.post(f"/api/audio/{code}?device=MacBook%20Pro%20Microphone", content=wav).json()["ok"]
    st = json.loads((tmp / "raw" / code / "status.json").read_text())
    assert st["audio_device"] == "MacBook Pro Microphone" and st["consent_confirmed"] is True
    assert c.post("/api/start_local", json={"consent_collected": True}).json()["code"] == "STU002"   # codes keep counting up


def test_pages_are_never_cached(env):
    s, c, _ = env
    assert c.get("/static/style.css").headers["cache-control"] == "no-store"
    assert c.get("/session").headers["cache-control"] == "no-store"


def test_remote_econsent_kept_apart_and_token_uploads(env):
    s, c, tmp = env
    remote = TestClient(s.app, client=("203.0.113.5", 5000))
    ok = {"name": "Test Person", "agreed": [True] * 6, "signature": SIG}
    assert remote.post("/api/start", json={"pin": "1234", "consent": {**ok, "agreed": [True] * 5 + [False]}}).status_code == 400
    assert remote.post("/api/start", json={"pin": "1234", "consent": {**ok, "name": " "}}).status_code == 400
    assert remote.post("/api/start", json={"pin": "1234", "consent": {**ok, "signature": None}}).status_code == 400   # drawing required
    r = remote.post("/api/start", json={"pin": "1234", "consent": ok}).json()
    assert r["code"] == "STU001" and remote.get("/take").status_code == 200
    rec = json.loads((tmp / "consent" / "STU001.json").read_text())
    assert rec["name"] == "Test Person"
    assert "Test Person" not in "".join(p.read_text() for p in (tmp / "raw" / "STU001").iterdir())  # name never next to data
    wav = (tmp / "x"); synth.make(str(wav), 1); body = (wav / "STU001" / "audio.wav").read_bytes()
    assert remote.post("/api/audio/STU001", content=body).status_code == 403                       # needs the token
    assert remote.post("/api/audio/STU001", content=body, headers={"X-Token": r["token"]}).status_code == 200
    assert remote.delete("/api/participant/STU001", headers={"X-Token": r["token"]}).status_code == 200
    assert not (tmp / "consent" / "STU001.json").exists()


def test_per_question_answers_are_joined_for_training(env):
    import wave
    import numpy as np
    s, c, tmp = env
    remote = TestClient(s.app, client=("203.0.113.5", 5000))
    r = remote.post("/api/start", json={"pin": "1234", "consent": {"name": "P", "agreed": [True] * 6, "signature": SIG}}).json()
    h, code = {"X-Token": r["token"]}, r["code"]

    def clip(seconds, rate=48000):
        t = np.arange(int(seconds * rate)) / rate
        x = (0.3 * np.sin(2 * np.pi * 220 * t) * 32767).astype("<i2")
        p = tmp / f"c{seconds}_{rate}.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(x.tobytes())
        return p.read_bytes()

    assert remote.post(f"/api/audio/{code}?q=Q99", content=clip(1), headers=h).status_code == 400
    assert remote.post(f"/api/audio/{code}?q=Q3", content=clip(2), headers=h).status_code == 200
    assert remote.post(f"/api/audio/{code}?q=Q1", content=clip(1), headers=h).status_code == 200
    assert remote.post(f"/api/audio/{code}?q=Q1", content=clip(3), headers=h).status_code == 200   # re-record replaces
    assert remote.post(f"/api/audio/{code}?q=Q2", content=clip(1, 44100), headers=h).status_code == 200  # other rate is resampled
    folder = tmp / "raw" / code
    with wave.open(str(folder / "audio.wav")) as w:
        assert w.getframerate() == 48000 and abs(w.getnframes() / 48000 - 6.0) < 0.01   # 3 + 1 + 2 seconds
    st = json.loads((folder / "status.json").read_text())
    assert set(st["audio_qc_by_q"]) == {"Q1", "Q2", "Q3"} and st["audio_qc"]["seconds"] > 5.9
    log = [{"t": 0, "event": "mic_check", "rate": 48000}] + [{"t": i, "q": "Q1", "event": "pause"} for i in range(500)]
    assert remote.post(f"/api/interview_log/{code}", json=log, headers=h).status_code == 200
