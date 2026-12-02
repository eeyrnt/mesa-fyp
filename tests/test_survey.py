import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MESA_SURVEY_DIR", str(tmp_path / "usability"))
    monkeypatch.setenv("MESA_PIN", "1234")
    monkeypatch.setenv("MESA_RESULTS_PIN", "9876")
    import survey.server as s
    s._pin_fails.clear()
    return s, TestClient(s.app), tmp_path / "usability"


def test_saves_codes_by_group_and_summarises(env):
    s, c, d = env
    stu = {"group": "student", "sus": [5, 1] * 5, "about": {"year": "Year 2"}, "tasks": [{"task": "T1", "done": "yes", "note": ""}]}
    assert c.post("/api/sus", json={**stu, "sus": [5] * 9}).status_code == 422             # all 10 needed
    assert c.post("/api/sus", json={**stu, "group": "x"}).status_code == 422
    assert c.post("/api/sus", json=stu).json()["code"] == "S01"
    assert c.post("/api/sus", json=stu).json()["code"] == "S02"
    con = {"group": "counsellor", "sus": [3] * 10, "extra": [4, None, 5, 2], "comments": {"trust": "see the confidence"}}
    assert c.post("/api/sus", json=con).json()["code"] == "C01"
    assert (d / "sus_responses.csv").read_text().splitlines()[-1] == "C01,3,3,3,3,3,3,3,3,3,3,4,,5,2"
    assert json.loads((d / "C01.json").read_text())["comments"]["trust"] == "see the confidence"
    g = c.get("/api/sus/summary").json()["groups"]
    assert g["student"]["n"] == 2 and g["student"]["mean"] == 100 and g["counsellor"]["mean"] == 50
    assert g["counsellor"]["extra"] == {"e1": 4, "e3": 5, "e4": 2}
    assert all(c.get(u).status_code == 200 for u in ("/survey", "/survey/student", "/survey/counsellor", "/static/style.css"))
    assert c.get("/survey/x").status_code == 404 and c.get("/static/content.json").status_code == 404


def test_online_needs_the_access_code(env):
    s, _, _ = env
    remote = TestClient(s.app, client=("203.0.113.5", 5000))                 # not the researcher's laptop
    body = {"group": "student", "sus": [3] * 10}
    assert remote.get("/api/sus/access").json() == {"needs_pin": True}
    assert remote.get("/api/sus/access", headers={"X-Pin": "0000"}).status_code == 403
    assert remote.post("/api/sus", json=body).status_code == 403
    assert remote.get("/api/sus/summary").status_code == 403
    assert remote.post("/api/sus", json=body, headers={"X-Pin": "1234"}).json()["code"] == "S01"
    assert remote.get("/api/sus/summary", headers={"X-Pin": "1234"}).status_code == 403   # participant code can't see results
    assert remote.get("/api/sus/summary", headers={"X-Pin": "9876"}).json()["groups"]["student"]["n"] == 1
    assert remote.post("/api/sus", json=body, headers={"X-Pin": "9876"}).status_code == 403  # and the results code can't submit
