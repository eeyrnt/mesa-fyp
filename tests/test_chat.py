"""AI chat: tone follows MESA's result, crisis replies never reach the LLM, and the API fails safely."""
from fastapi.testclient import TestClient

from api import chat


def R(d, a, s):
    return {"depression": {"band": d}, "anxiety": {"band": a}, "stress": {"band": s}}


def test_tone_follows_signal():
    assert chat.tone(None) == ("steady", [])
    assert chat.tone(R("normal", "normal", "normal")) == ("steady", [])
    assert chat.tone(R("normal", "mild", "normal")) == ("gentle", ["anxiety"])
    assert chat.tone(R("moderate_or_above", "mild", "normal")) == ("careful", ["depression"])
    p = chat.system_prompt("careful", ["stress"])
    assert "clear signs of distress" in p and "stress" in p and "Never diagnose" in p


def test_crisis_skips_llm_and_turns_are_merged():
    def boom(system, turns):
        raise AssertionError("LLM must not be called on a crisis message")
    out = chat.reply([{"role": "user", "text": "honestly I want to die"}], None, generate=boom)
    assert out["crisis"] and "Befrienders" in out["reply"]

    def later(system, turns):
        assert "want to die" not in str(turns) and "support contacts" in turns[0]["text"]
        return "I am glad you are still here."
    assert not chat.reply([{"role": "user", "text": "honestly I want to die"}, {"role": "model", "text": "Please call."},
                           {"role": "user", "text": "ok thanks"}], None, generate=later)["crisis"]

    seen = {}
    def fake(system, turns):
        seen.update(system=system, turns=turns)
        return "That sounds like a lot—how are you sleeping?"
    out = chat.reply([{"role": "model", "text": "How have you been?"}, {"role": "user", "text": "tired"},
                      {"role": "user", "text": "[Voice message, 20 seconds]"}], R("mild", "normal", "normal"), generate=fake)
    assert out == {"reply": "That sounds like a lot, how are you sleeping?", "tone": "gentle", "crisis": False}
    assert [t["role"] for t in seen["turns"]] == ["user", "model", "user"]   # opener added, user runs merged
    assert seen["turns"][2]["text"] == "tired\n[Voice message, 20 seconds]"


def test_chat_endpoint(monkeypatch):
    import api.main as m
    c = TestClient(m.app)
    monkeypatch.setattr(chat, "_available", False)
    assert c.post("/chat", json={"messages": [{"role": "user", "text": "hi"}]}).status_code == 503
    assert c.get("/api/model").json()["ai_chat"] is False

    monkeypatch.setattr(chat, "_available", True)
    monkeypatch.setattr(chat, "_generate", lambda system, turns: "Hello there.")
    r = c.post("/chat", json={"messages": [{"role": "user", "text": "hi"}], "signal": R("normal", "normal", "normal")})
    assert r.status_code == 200 and r.json()["reply"] == "Hello there." and r.json()["tone"] == "steady"
    assert c.post("/chat", json={"messages": [{"role": "model", "text": "hi"}]}).status_code == 400
    assert c.post("/chat", json={"messages": [{"role": "system", "text": "hi"}]}).status_code == 422

    def down(system, turns):
        raise RuntimeError("quota")
    monkeypatch.setattr(chat, "_generate", down)
    assert c.post("/chat", json={"messages": [{"role": "user", "text": "hi"}]}).status_code == 502


def test_crisis_pattern_same_in_app_and_catches_variants():
    import re
    from pathlib import Path
    from api.chat import CRISIS
    js = re.search(r"^const CRISIS = /(.*)/i;$", (Path(__file__).parent.parent / "api/static/app.js").read_text(), re.M).group(1)
    assert js == CRISIS.pattern
    for t in ["I keep thinking about ending my life", "I want to kill myself", "sometimes I feel better off dead",
              "I have been cutting myself", "I don't want to be alive"]:
        assert CRISIS.search(t), t
    for t in ["this deadline is killing me", "I want to end this semester well", "I'm dead tired"]:
        assert not CRISIS.search(t), t
