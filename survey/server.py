"""MESA usability survey site (SUS), separate from data collection.

  /survey/student      student survey
  /survey/counsellor   counsellor survey
  /survey              researcher page: links, prep notes, live results

Saves each response to <survey dir>/sus_responses.csv (codes S01.., C01..) and <survey dir>/<code>.json (tasks, comments).
Survey dir: MESA_SURVEY_DIR, default data/usability. Online (Cloud Run "mesa-survey") it is the "usability" folder of the
private bucket: participants type the access code (MESA_PIN), and the results need a separate code (MESA_RESULTS_PIN).
On localhost no code is asked.
Run locally: uvicorn survey.server:app --port 8030
"""
import csv
import io
import json
import os
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from usability.score_sus import summarise, sus

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "collect" / "static"            # the look of the MESA pages: style.css and ribbon.svg
PREFIX = {"student": "S", "counsellor": "C"}
COLS = ["code"] + [f"q{i}" for i in range(1, 11)] + [f"e{i}" for i in range(1, 5)]
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}

_lock = threading.Lock()
_pin_fails: list = []
app = FastAPI(title="MESA survey")


@app.middleware("http")
async def no_cache(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    return resp


def survey_dir() -> Path:
    d = Path(os.environ.get("MESA_SURVEY_DIR", "data/usability")).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _local(request: Request) -> bool:
    return bool(request.client) and request.client.host in LOCAL_HOSTS


def _access(request: Request, env: str = "MESA_PIN"):
    """Researcher's laptop: open. Online: a code, locked for a minute after 10 wrong tries.
    MESA_PIN is the participants' access code; MESA_RESULTS_PIN (only the researcher has it) opens the results."""
    if _local(request):
        return
    now = time.time()
    _pin_fails[:] = [t for t in _pin_fails if now - t < 60]
    if len(_pin_fails) >= 10:
        raise HTTPException(429, "Too many wrong access codes. Wait a minute.")
    pin = os.environ.get(env, "")
    if not pin or not secrets.compare_digest(request.headers.get("x-pin") or "", pin):
        _pin_fails.append(now)
        raise HTTPException(403, "Wrong PIN")


def _rows() -> list:
    try:                                               # the bucket mount can briefly list a file that was just removed
        with open(survey_dir() / "sus_responses.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


def _write(path: Path, text: str):
    tmp = path.with_name(path.name + ".tmp")          # whole-file write: also safe on the Cloud Storage mount
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class SusIn(BaseModel):
    group: str
    sus: list[int]
    extra: list[Optional[int]] = []
    about: dict[str, str] = {}
    tasks: list[dict] = []
    comments: dict[str, str] = {}


@app.get("/api/sus/access")
def access(request: Request):
    """Tells the page whether to ask for the access code; with an X-Pin header it also checks the code."""
    if request.headers.get("x-pin") is not None:
        _access(request)
    return {"needs_pin": not _local(request)}


@app.post("/api/sus")
def save(body: SusIn, request: Request):
    _access(request)
    if body.group not in PREFIX:
        raise HTTPException(422, "Unknown group")
    if len(body.sus) != 10 or any(v not in range(1, 6) for v in body.sus):
        raise HTTPException(422, "Answer all 10 statements (1 to 5)")
    extra = body.extra if body.group == "counsellor" else []
    if len(extra) > 4 or any(v is not None and v not in range(1, 6) for v in extra):
        raise HTTPException(422, "Counsellor questions take 1 to 5")
    if len(json.dumps(body.model_dump())) > 50_000:
        raise HTTPException(413, "Too long")
    prefix = PREFIX[body.group]
    with _lock:
        rows = _rows()
        nums = [int(r["code"][1:]) for r in rows if r["code"][:1] == prefix and r["code"][1:].isdigit()]
        code = f"{prefix}{max(nums, default=0) + 1:02d}"
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(COLS)
        w.writerows([[r.get(c, "") for c in COLS] for r in rows])
        w.writerow([code, *body.sus, *[("" if v is None else v) for v in (extra + [None] * 4)[:4]]])
        _write(survey_dir() / "sus_responses.csv", buf.getvalue())
        record = {"code": code, "saved": datetime.now().isoformat(timespec="seconds"), **body.model_dump(), "extra": extra}
        _write(survey_dir() / f"{code}.json", json.dumps(record, ensure_ascii=False, indent=2))
    return {"code": code}


@app.get("/api/sus/summary")
def summary(request: Request):
    _access(request, "MESA_RESULTS_PIN")
    out = {}
    for group, prefix in PREFIX.items():
        rows = [r for r in _rows() if r["code"][:1] == prefix]
        if not rows:
            continue
        g = summarise([sus([r[f"q{i}"] for i in range(1, 11)]) for r in rows])
        g["extra"] = {e: round(float(sum(v) / len(v)), 2) for e in ("e1", "e2", "e3", "e4")
                      if (v := [int(r[e]) for r in rows if (r.get(e) or "").strip()])}
        out[group] = g
    return {"groups": out}


@app.get("/")
def root():
    return RedirectResponse("/survey")


@app.get("/survey")
@app.get("/survey/{group}")
def page(group: str = ""):
    if group and group not in PREFIX:
        raise HTTPException(404)
    return FileResponse(HERE / "static" / "index.html")


@app.get("/static/{name}")
def shared(name: str):
    if name not in ("style.css", "ribbon.svg"):
        raise HTTPException(404)
    return FileResponse(SHARED / name)


app.mount("/survey-static", StaticFiles(directory=HERE / "static"), name="survey-static")
