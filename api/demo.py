"""'Run it yourself' on the research page: three fixed commands whose output is streamed line by line.

predict  the trained model on the visitor's own sentence, every step shown
train    the real training code (ml.train) on made-up participants generated on the spot (ml.synth)
results  the saved output of the real training run
Participant data is never on the server, which is why a live training run uses made-up people. Nothing typed is stored,
and no shell is involved: the page can only name one of these commands.
"""
import queue
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from api import chat
from ml import config, dass

N_DEMO = 12                      # the pipeline needs at least 10; 12 keeps a run short on a small cloud CPU
BAND = {"normal": "normal", "mild": "mild", "moderate_or_above": "moderate or above"}
_busy = threading.Lock()


def _bar(p, width=24):
    n = round(float(p) * width)
    return "#" * n + "." * (width - n)


def _pretty(md):
    """Markdown report -> terminal text with aligned table columns."""
    out, table = [], []

    def flush():
        if table:
            w = [max(len(r[i]) for r in table) for i in range(len(table[0]))]
            for n, r in enumerate(table):
                out.append("  ".join(c.ljust(x) for c, x in zip(r, w)).rstrip())
                if n == 0:
                    out.append("  ".join("-" * x for x in w))
            table.clear()
    for line in md.splitlines():
        if line.startswith("|"):
            if not line.startswith("|---"):
                table.append([c.strip() for c in line.strip("|").split("|")])
        else:
            flush()
            out.append(line.lstrip("# "))
    flush()
    return out


def _encoders(head, x, k):
    """(probabilities per encoder) for an encoder-average head, or the single head on its own."""
    from ml.heads import proba_full
    if hasattr(head, "heads_"):
        a, b = head.heads_
        return [proba_full(a, x[:, :head.split], k)[0], proba_full(b, x[:, head.split:], k)[0]]
    return [proba_full(head, x, k)[0]]


def predict(p, text):
    if chat.CRISIS.search(text):      # same check as the chat: support first, no scoring
        yield "MESA does not score this kind of message."
        yield chat.CRISIS_REPLY
        return
    t0 = time.perf_counter()
    yield f"[1/4] Reading {len(text.split())} words"
    x = np.asarray(p._te(text))[None]
    names = p.meta.get("text_model", "?").split("+")
    yield f"[2/4] Turned into {x.shape[1]} numbers by {len(names)} frozen language model{'s' if len(names) > 1 else ''}:"
    for n in names:
        yield f"        {n}"
    yield "[3/4] Each trained head gives normal / mild / moderate or above, then the two are averaged"
    out = p.predict(text=text)
    for sub, h in p.heads.items():
        for tag, q in zip("AB", _encoders(h["text"], x, h["k"])):
            yield f"        {sub:<11} model {tag}   " + "  ".join(f"{v:.2f}" for v in q)
    yield "[4/4] Result"
    for sub, r in out.items():
        yield ""
        yield f"  {sub.upper()}: {BAND.get(r['band'], r['band'])}"
        for b, v in r["probabilities"].items():
            yield f"    {BAND.get(b, b):<18} {_bar(v)} {v:.2f}"
    yield ""
    yield f"Done in {time.perf_counter() - t0:.1f} s. Text only, so voice had no say here. An estimate, not a diagnosis."
    if len(text.split()) < 20:
        yield "Note: this was short. MESA learned from much longer answers, so treat it as a rough guess."


class _Tap:
    """Passes calls through to an encoder and reports each one."""

    def __init__(self, inner, put):
        self.inner, self.put, self.n = inner, put, 0
        self.name, self.labels = getattr(inner, "name", "encoder"), getattr(inner, "labels", [])

    def __call__(self, x):
        v = self.inner(x)
        self.n += 1
        if self.n % 4 == 0 or self.n == N_DEMO:
            self.put(f"        {self.name}: {self.n}/{N_DEMO}")
        return v


def _tapped(emb, put):
    from ml.embed import Average
    parts = getattr(emb, "parts", None)
    return Average(*(_Tap(m, put) for m in parts)) if parts else _Tap(emb, put)


def train(p):
    if not _busy.acquire(blocking=False):
        yield "Someone else is running the training demo right now. Try again in a minute."
        return
    q, t0 = queue.Queue(), time.perf_counter()

    def work():
        from ml import synth
        from ml import train as T
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                q.put(f"[1/4] Making {N_DEMO} pretend students (text, a 2 second tone as 'voice', DASS-21 answers)")
                synth.make(str(tmp / "raw"), n=N_DEMO, seed=int(time.time()) % 10000)
                q.put("[2/4] Turning every answer into numbers with the four frozen encoders")
                first = []

                def log(sub, i, n):
                    if not first:
                        first.append(1)
                        q.put("[3/4] Leave one out: hide one student, train on the rest, test on the hidden one, repeat")
                    if i % 4 == 0 or i == n:
                        q.put(f"        {sub:<11} {_bar(i / n)} {i}/{n}")
                res = T.run(tmp / "raw", _tapped(p._te, q.put), _tapped(p._se, q.put), models_dir=tmp / "m",
                            results_dir=tmp / "r", cache_dir=tmp / "e", boot=200, log=log)
            q.put("[4/4] Scores (pretend data, so they say nothing about real students)")
            q.put("")
            for line in _pretty(T._markdown(res)):
                q.put(line)
            q.put("")
            q.put(f"Done in {time.perf_counter() - t0:.0f} s. The same code produced the real scores: type  results")
        except Exception as e:
            q.put(f"The run stopped: {type(e).__name__}")
        finally:
            _busy.release()
            q.put(None)

    threading.Thread(target=work, daemon=True).start()
    while (line := q.get()) is not None:
        yield line


def results():
    f = config.RESULTS / "results.md"
    yield from (_pretty(f.read_text()) if f.exists() else ["No saved results on this server."])
