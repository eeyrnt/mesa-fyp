"""Turn data/raw/<STUxxx>/ session folders into one row per participant.

Folder layout (all local, never committed):
  data/raw/STU001/dass.json   {"1": 0, ..., "21": 3}  (null = unanswered)
  data/raw/STU001/text.json   {"C1": "...", "C2": "...", "C3": "..."}
  data/raw/STU001/audio.wav
"""
import json
from pathlib import Path
import pandas as pd
from . import config, dass
from .audio_qc import check_wav

MAX_MISSING_DASS = 3      # CP1 exclusion rule
MIN_PROMPTS = 2           # CP1 exclusion rule


def _score_with_proration(raw: dict):
    """Missing items (<= 3) are prorated within their subscale. ASSUMPTION: confirm with supervisor."""
    try:
        resp = {int(k): v for k, v in raw.items()}
    except (AttributeError, ValueError):
        return None, "DASS file must map item numbers 1-21 to ratings"
    if set(resp) - set(range(1, 22)):
        return None, f"unknown DASS items {sorted(set(resp) - set(range(1, 22)))}"
    if any(v not in (None, 0, 1, 2, 3) for v in resp.values()):
        return None, "DASS ratings must be 0, 1, 2, 3 or null"
    missing = [i for i in range(1, 22) if resp.get(i) is None]
    if len(missing) > MAX_MISSING_DASS:
        return None, f"{len(missing)} DASS items missing"
    scores = {}
    for sub, items in dass.ITEMS.items():
        answered = [resp[i] for i in items if resp.get(i) is not None]
        scores[sub] = round(2 * sum(answered) * len(items) / len(answered))
    return scores, ""


def session_mode(folder: Path) -> str:
    """From the code: STU001-STU099 are in person (MacBook mic), STU101 onward were collected online (/take on Cloud Run, now closed)."""
    digits = folder.name.removeprefix("STU")
    if not digits.isdigit():
        return "unknown"
    return "online" if int(digits) >= 100 else "in_person"


def load_session(folder: Path) -> dict:
    row = {"participant": folder.name, "included": True, "exclude_reason": "", "has_audio": False, "audio_issue": "",
           "mode": session_mode(folder)}
    if folder.name in config.EXCLUDED:
        return {**row, "included": False, "exclude_reason": config.EXCLUDED[folder.name]}
    try:
        scores, why = _score_with_proration(json.loads((folder / "dass.json").read_text()))
        prompts = json.loads((folder / "text.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError) as e:
        return {**row, "included": False, "exclude_reason": f"unreadable: {e}"}
    if not isinstance(prompts, dict):
        return {**row, "included": False, "exclude_reason": "text.json must map prompt ids to answers"}
    answered = [t.strip() for t in prompts.values() if isinstance(t, str) and t.strip()]
    wav = folder / "audio.wav"
    qc = check_wav(str(wav)) if wav.exists() else {"ok": False, "reason": "audio missing"}
    reasons = [r for r in (why, "fewer than 2 prompts" if len(answered) < MIN_PROMPTS else "") if r]
    if scores:
        for sub, v in scores.items():
            row[f"{sub}_score"] = v
            row[f"{sub}_band"] = dass.band_index(sub, v)
    # Unusable audio does not exclude: these participants agreed to text-only use, so they train and test the
    # text model; speech and fusion use only participants with has_audio.
    row.update(text=" ".join(answered), audio_path=str(wav), has_audio=bool(qc["ok"]),
               audio_issue="" if qc["ok"] else qc["reason"], included=not reasons, exclude_reason="; ".join(reasons))
    return row


def build_table(root: str) -> pd.DataFrame:
    folders = sorted(p for p in Path(root).iterdir() if p.is_dir())
    return pd.DataFrame([load_session(f) for f in folders])
