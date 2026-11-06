"""MESA data collection server.

Writes each session in the layout the analysis code reads:
  <data dir>/STU001/{demographics,dass,text}.json, audio.wav, interview_log.json, status.json
Set MESA_DATA_DIR to a folder synced by the OneDrive desktop app (Sunway account).
E-consent (remote /take sessions): the typed name and drawn signature go to <consent dir>/STU001.json,
outside the research data folder, so names never sit next to answers. In-person /session still uses paper consent.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import threading
import time
import wave
from datetime import datetime

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from typing import Optional
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ml.audio_qc import check_wav
from ml.speech_prep import load_audio

HERE = Path(__file__).resolve().parent
# interview question ids, in order (remote sessions upload one recording per question)
QIDS = [q["id"] for s in json.loads((HERE / "static" / "content.json").read_text())["interview"]["sections"] for q in s["questions"]]
CODE_RE = re.compile(r"^STU\d{3,4}$")
SECTIONS = ("demographics", "dass", "text")
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}
MAX_AUDIO_BYTES = 400 * 1024 * 1024
DEMO_KEYS = {"age", "gender", "year", "field", "living", "help_seeking"}
N_DECLARATIONS = 6                       # bullets in the approved consent form (content.json "consent")
MAX_SIGNATURE = 300_000                  # drawn signature, PNG data URL

_lock = threading.Lock()
_pin_fails: list = []

app = FastAPI(title="MESA collection")


@app.middleware("http")
async def no_cache(request: Request, call_next):
    """Local tool: always serve the current page, script and stylesheet, never a cached copy."""
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    return resp


def data_dir() -> Path:
    d = Path(os.environ.get("MESA_DATA_DIR", "data/raw")).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    return d


def consent_dir() -> Path:
    d = Path(os.environ.get("MESA_CONSENT_DIR") or data_dir().parent / "consent").expanduser()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _write_json(path: Path, obj):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _is_local(request: Request) -> bool:
    return bool(request.client) and request.client.host in LOCAL_HOSTS


def require_local(request: Request):
    if not _is_local(request):
        raise HTTPException(403, "Only available on the researcher's computer")


def _folder(code: str) -> Path:
    if not CODE_RE.match(code):
        raise HTTPException(400, "Bad participant code")
    d = data_dir() / code
    if not d.is_dir():
        raise HTTPException(404, "Unknown participant code")
    return d


def require_local_or_token(folder: Path, request: Request):
    if not _is_local(request):
        _check_token(folder, request.headers.get("x-token"))


def _check_token(folder: Path, token):
    want = _read_json(folder / "status.json", {}).get("token_sha256", "")
    if not want or not secrets.compare_digest(want, _sha(token or "")):
        raise HTTPException(403, "Invalid session token")


def _update_status(folder: Path, **changes):
    st = _read_json(folder / "status.json", {})
    st.update(changes, updated=_now())
    _write_json(folder / "status.json", st)
    return st


def _next_code() -> str:
    counter = data_dir() / ".counter"          # never reuse a code, even after a withdrawal
    existing = [int(p.name[3:]) for p in data_dir().iterdir() if p.is_dir() and CODE_RE.match(p.name)]
    try:
        last = int(counter.read_text().strip())
    except (FileNotFoundError, ValueError):
        last = 0
    floor = int(os.environ.get("MESA_CODE_START", "0"))   # online server starts at 100 so codes never clash with in-person ones
    n = max([last, floor] + existing) + 1
    counter.write_text(str(n))
    return f"STU{n:03d}"


def _validate(section: str, data):
    if section == "dass":
        ok = isinstance(data, dict) and set(data) == {str(i) for i in range(1, 22)} \
            and all(v in (0, 1, 2, 3, None) and not isinstance(v, bool) for v in data.values())
        if not ok:
            raise HTTPException(422, "DASS-21 needs items '1' to '21', each 0 to 3 or null")
    elif section == "text":
        ok = isinstance(data, dict) and set(data) <= {"C1", "C2", "C3"} \
            and all(v is None or (isinstance(v, str) and len(v) <= 20000) for v in data.values())
        if not ok:
            raise HTTPException(422, "Text needs keys C1 to C3 with strings")
    else:
        ok = isinstance(data, dict) and set(data) <= DEMO_KEYS \
            and all(v is None or (isinstance(v, (str, int)) and len(str(v)) <= 200) for v in data.values())
        if not ok:
            raise HTTPException(422, "Bad demographics")


class ConsentIn(BaseModel):
    name: str
    agreed: list
    signature: Optional[str] = None


class StartIn(BaseModel):
    pin: str
    consent_collected: bool = False
    consent: Optional[ConsentIn] = None


class StartLocalIn(BaseModel):
    consent_collected: bool


def _check_consent(c: Optional[ConsentIn]):
    if c is None:
        return
    if not (0 < len(c.name.strip()) <= 120) or c.agreed != [True] * N_DECLARATIONS:
        raise HTTPException(400, "Every consent statement must be agreed and your name typed")
    if not c.signature:
        raise HTTPException(400, "Please draw your signature")
    if len(c.signature) > MAX_SIGNATURE or not c.signature.startswith("data:image/png;base64,"):
        raise HTTPException(400, "Bad signature image")


def _create_participant(consent: Optional[ConsentIn] = None):
    with _lock:
        code = _next_code()
        folder = data_dir() / code
        folder.mkdir()
        token = secrets.token_urlsafe(16)
        _write_json(folder / "status.json", {"created": _now(), "sections": [], "token_sha256": _sha(token),
                                             "consent_confirmed": True, "consent": "electronic" if consent else "paper"})
        if consent:
            _write_json(consent_dir() / f"{code}.json", {"code": code, "name": consent.name.strip(), "signed": _now(),
                        "declarations_agreed": N_DECLARATIONS, "signature_png": consent.signature,
                        "researcher_name": None, "researcher_signed": None})
    return {"code": code, "token": token}


@app.post("/api/start")
def start(body: StartIn):
    now = time.time()
    _pin_fails[:] = [t for t in _pin_fails if now - t < 60]
    if len(_pin_fails) >= 10:
        raise HTTPException(429, "Too many wrong PIN attempts. Wait a minute.")
    pin = os.environ.get("MESA_PIN", "")
    if not pin or not secrets.compare_digest(body.pin, pin):
        _pin_fails.append(now)
        raise HTTPException(403, "Wrong PIN")
    if not body.consent_collected and body.consent is None:
        raise HTTPException(400, "Signed consent must be collected first")
    _check_consent(body.consent)
    return _create_participant(body.consent)


@app.post("/api/start_local")
def start_local(body: StartLocalIn, request: Request):
    """Single-computer session: the researcher is at the machine, so no PIN. Not reachable from other devices."""
    require_local(request)
    if not body.consent_collected:
        raise HTTPException(400, "Signed consent must be collected first")
    return _create_participant()


@app.post("/api/save/{code}/{section}")
async def save(code: str, section: str, request: Request):
    if section not in SECTIONS:
        raise HTTPException(404, "Unknown section")
    folder = _folder(code)
    _check_token(folder, request.headers.get("x-token"))
    try:
        data = await request.json()
    except ValueError:
        raise HTTPException(400, "Body must be JSON")
    _validate(section, data)
    if section == "text":
        data = {k: (v or "") for k, v in data.items()}
    _write_json(folder / f"{section}.json", data)
    done = set(_read_json(folder / "status.json", {}).get("sections", [])) | {section}
    _update_status(folder, sections=sorted(done))
    return {"ok": True}


@app.delete("/api/participant/{code}")
def withdraw(code: str, request: Request):
    folder = _folder(code)
    if not _is_local(request):
        _check_token(folder, request.headers.get("x-token"))
    shutil.rmtree(folder)
    (consent_dir() / f"{code}.json").unlink(missing_ok=True)
    return {"ok": True, "note": "Folder deleted. Empty the OneDrive recycle bin to remove it permanently."}


@app.post("/api/audio/{code}")
async def audio(code: str, request: Request):
    folder = _folder(code)
    require_local_or_token(folder, request)
    body = await request.body()
    if not body:
        raise HTTPException(400, "Empty recording")
    if len(body) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Recording too large")
    q = request.query_params.get("q")             # remote sessions: one recording per interview question
    if q is not None and q not in QIDS:
        raise HTTPException(400, "Unknown question")
    name = f"audio_{q}.wav" if q else "audio.wav"
    tmp = folder / (name + ".tmp")
    tmp.write_bytes(body)
    try:
        qc = check_wav(str(tmp))
    except Exception as e:
        qc = {"ok": False, "reason": str(e)}
    if "seconds" not in qc:                      # unreadable file: keep any earlier good recording
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, f"Not a readable audio file: {qc.get('reason', 'unknown error')}")
    os.replace(tmp, folder / name)               # latest recording replaces any earlier attempt
    device = request.query_params.get("device", "")[:120]
    if not q:
        _update_status(folder, audio_qc=qc, audio_device=device)
        return qc
    with _lock:
        _combine_answers(folder)
        by_q = {**_read_json(folder / "status.json", {}).get("audio_qc_by_q", {}), q: qc}
        _update_status(folder, audio_qc=check_wav(str(folder / "audio.wav")), audio_qc_by_q=by_q, audio_device=device)
    return qc


def _combine_answers(folder: Path):
    """Join the per-question answers, in question order, into audio.wav: the participant-level file training reads."""
    xs, rate = [], None
    for q in QIDS:
        p = folder / f"audio_{q}.wav"
        if not p.exists():
            continue
        x, r = load_audio(str(p))
        if rate is None:
            rate = r
        elif r != rate:                          # a participant switched microphones between answers
            from math import gcd
            from scipy.signal import resample_poly
            g = gcd(rate, r)
            x = resample_poly(x, rate // g, r // g).astype("float32")
        xs.append(x)
    if not xs:
        return
    import numpy as np
    y = (np.clip(np.concatenate(xs), -1, 1) * 32767).astype("<i2")
    tmp = folder / "audio.wav.tmp"
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(y.tobytes())
    os.replace(tmp, folder / "audio.wav")


@app.post("/api/interview_log/{code}")
async def interview_log(code: str, request: Request):
    folder = _folder(code)
    require_local_or_token(folder, request)
    data = await request.json()
    if not isinstance(data, list) or len(data) > 2000:
        raise HTTPException(422, "Log must be a list")
    _write_json(folder / "interview_log.json", data)
    return {"ok": True}


@app.post("/api/checklist/{code}")
async def checklist(code: str, request: Request):
    require_local(request)
    folder = _folder(code)
    data = await request.json()
    if not isinstance(data, dict):
        raise HTTPException(422, "Bad checklist")
    _write_json(folder / "interviewer_notes.json", data)
    _update_status(folder, checklist_done=all(bool(v) for k, v in data.items() if k != "notes"))
    return {"ok": True}


@app.get("/api/status")
def status(request: Request):
    require_local(request)
    rows = []
    for p in sorted(data_dir().iterdir()):
        if p.is_dir() and CODE_RE.match(p.name):
            st = _read_json(p / "status.json", {})
            rows.append({"code": p.name, "sections": st.get("sections", []), "audio": (p / "audio.wav").exists(),
                         "audio_qc": st.get("audio_qc"), "checklist_done": st.get("checklist_done", False)})
    return {"participants": rows, "data_dir": str(data_dir())}


@app.get("/")
def root():
    return RedirectResponse("/take")


@app.get("/survey")
def survey():
    return FileResponse(HERE / "static" / "survey.html")


@app.get("/session")
def session(request: Request):
    require_local(request)
    return FileResponse(HERE / "static" / "session.html")


@app.get("/take")
def take():
    """Remote, self-guided session on the participant's own device: e-consent, questionnaire, recorded interview."""
    return FileResponse(HERE / "static" / "session.html")


@app.get("/interview")
def interview(request: Request):
    require_local(request)
    return FileResponse(HERE / "static" / "interview.html")


app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
