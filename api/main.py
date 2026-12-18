"""MESA app (proof of concept) and inference API. Run: uvicorn api.main:app --reload   (after python -m ml.train)

Pages: /student (self-check), /counsellor (screening tool), /research (model results). All three call /predict
or read the training outputs; nothing a user enters is stored on the server.
"""
import json
import os
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from typing import Literal

from pydantic import BaseModel, Field

from api import chat, demo
from ml import config

HERE = Path(__file__).resolve().parent

DISCLAIMER = "Screening aid for professional use. Not a diagnosis."
MAX_UPLOAD_MB = 50

app = FastAPI(title="MESA API")
app.add_middleware(CORSMiddleware, allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
                   allow_methods=["*"], allow_headers=["*"])

_predictor = None
_warm_lock, _warmed = threading.Lock(), False


def warm_predictor():
    """Load the predictor and its encoders once. The lock stops /api/warm and /predict loading two copies at once."""
    global _warmed
    with _warm_lock:
        p = get_predictor()
        if not _warmed:
            p.warm()
            _warmed = True
    return p


def get_predictor():
    global _predictor
    if _predictor is None:
        from ml.predict import ModelMismatch, Predictor
        try:
            from ml.transcribe import Transcriber
            _predictor = Predictor(asr=Transcriber())
        except FileNotFoundError:
            raise HTTPException(503, "Models not trained yet. Run: python -m ml.train")
        except ModelMismatch as e:
            raise HTTPException(503, str(e))
    return _predictor


@app.post("/api/warm")
def warm():
    """Called when the student or counsellor view opens, so the model loads while the user reads and types.
    On Cloud Run the CPU is only allocated during a request, which is why this is a request and not a startup thread."""
    warm_predictor()
    return {"ready": True}


@app.get("/health")
def health():
    return {"status": "ok"}


# Plain def, not async: FastAPI runs it in a worker thread so slow model inference doesn't block other requests.
@app.post("/predict")
def predict(text: str | None = Form(None), audio: UploadFile | None = File(None)):
    text = text.strip() if text else None
    if not text and audio is None:
        raise HTTPException(400, "Send text, an audio file, or both")
    path = None
    try:
        if audio is not None:  # audio is written to a temp file and deleted right after scoring
            data = audio.file.read(MAX_UPLOAD_MB * 2 ** 20 + 1)
            if len(data) > MAX_UPLOAD_MB * 2 ** 20:
                raise HTTPException(413, f"Audio larger than {MAX_UPLOAD_MB} MB")
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                f.write(data)
                path = f.name
        p = warm_predictor()
        transcript = p.transcribe(path)   # what was said is read by the text model too, not only how it sounded
        result = p.predict(text=" ".join(t for t in (text, transcript) if t) or None, audio_path=path)
    except ValueError as e:  # unreadable audio or no usable speech
        raise HTTPException(400, str(e))
    finally:
        if path and os.path.exists(path):
            os.remove(path)
    return {"results": result, "transcript": transcript, "disclaimer": DISCLAIMER}


def _read(path: Path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


class ChatMsg(BaseModel):
    role: Literal["user", "model"]
    text: str = Field(max_length=5000)


class ChatIn(BaseModel):
    messages: list[ChatMsg] = Field(min_length=1, max_length=60)
    signal: dict | None = None   # the latest /predict "results"; sets the tone of the reply


# Plain def: the LLM call blocks, so FastAPI runs it in a worker thread.
@app.post("/chat")
def chat_turn(body: ChatIn):
    if body.messages[-1].role != "user":
        raise HTTPException(400, "The last message must be from the user")
    if not chat.available():
        raise HTTPException(503, "AI chat is not configured on this server")
    try:
        return chat.reply([m.model_dump() for m in body.messages], body.signal)
    except Exception as e:  # provider errors: the page falls back to the scripted chat
        raise HTTPException(502, f"AI reply failed: {type(e).__name__}")


@app.get("/api/model")
def model_info():
    meta = _read(config.MODELS / "meta.json")
    return {"trained": meta is not None, "meta": meta,
            "demo": bool(meta) and "synthetic" in str(meta.get("data", "")), "ai_chat": chat.available()}


@app.get("/api/results")
def results():
    """Aggregate scores only. Files a server does not have come back as null and the page leaves that section out."""
    names = ("results", "insights", "binary", "comparison", "comparison_binary", "boost", "learning_curve")
    out = {n: _read(config.RESULTS / f"{n}.json") for n in names}
    for e in ((out["insights"] or {}).get("errors") or {}).values():   # per-person rows are not for the page
        e.pop("misclassified", None)
    return {**model_info(), **out}


class RunIn(BaseModel):
    command: Literal["predict", "train", "results"]
    text: str = Field("", max_length=3000)


@app.post("/api/run")
def run_demo(body: RunIn):
    """The research page's terminal: streams plain text, one line at a time."""
    text = body.text.strip()
    if body.command == "predict" and not text:
        raise HTTPException(400, "Type a sentence to score")
    if body.command == "results":
        lines = demo.results()
    else:
        p = warm_predictor()
        lines = demo.predict(p, text) if body.command == "predict" else demo.train(p)
    return StreamingResponse((f"{line}\n" for line in lines), media_type="text/plain; charset=utf-8",
                             headers={"X-Accel-Buffering": "no"})


@app.middleware("http")
async def no_cache(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    return resp


for _route in ("/", "/student", "/counsellor", "/research"):
    app.add_api_route(_route, lambda: FileResponse(HERE / "static" / "app.html"), include_in_schema=False)
app.mount("/app", StaticFiles(directory=HERE / "static"), name="app")
app.mount("/static", StaticFiles(directory=HERE.parent / "collect" / "static"), name="shared")   # style, recorder
