"""AI chat for the student view: MESA is the signal, an LLM (Gemini on Vertex AI) is the voice.

Each turn the browser sends the conversation plus MESA's latest result. The result sets the tone of the reply;
the LLM never sees scores and is told never to diagnose. A rule-based crisis check runs first, so support
numbers never depend on the LLM. Messages are sent to Google to write the reply and are not stored here.
"""
import os
import re

import logging

log = logging.getLogger("uvicorn.error")
# Tried in order until one answers (model names change over time); the first that works is kept.
MODELS = os.environ.get("MESA_LLM_MODEL", "gemini-3-flash-preview,gemini-3-flash,gemini-flash-latest,gemini-2.5-flash").split(",")
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")   # newer Gemini models are served from "global"

CRISIS = re.compile(r"suicid|kill(ing)? my ?self|kill me|end(ing)? (my (own )?life|it all)|take my (own )?life|self[- ]?harm|(hurt|cut)(ting)? my ?self"   # same pattern as CRISIS in api/static/app.js (tests check)
                    r"|want(ed)? to die|wanna die|(don'?t|do not) want to (live|be (here|alive))|no reason to live|better off dead|not worth living", re.I)
CRISIS_REPLY = ("Thank you for telling me. Your safety matters most right now. Please reach out to someone today: "
                "Befrienders Malaysia on 03-7627 2929 (24 hours), or 999 if you are in immediate danger. "
                "You can keep talking with me too.")

NOUN = {"depression": "low mood", "anxiety": "anxiety", "stress": "stress"}
TONES = {
    "steady": "The student seems to be doing okay. Be warm, light and curious.",
    "gentle": "There are some signs of strain. Be extra warm and validating, slow down, and ask one gentle question at a time.",
    "careful": ("There are clear signs of distress. Be calm, gentle and brief. Validate their feelings before anything else. "
                "Do not push for detail. Gently say that talking to a counsellor can help and that support contacts are on screen. "
                "Check how they are feeling right now."),
}

BASE = """You are Mesa, a supportive check-in companion for Malaysian university students, in a research proof of concept.
You are not a therapist and not a crisis service.
Rules:
- Never diagnose, never name conditions, and never mention scores, bands, models, signals or analysis.
- No medical or medication advice.
- Keep replies under 70 words, in plain, friendly language. Ask at most one question per reply. Do not use em dashes.
- Over the conversation, gently explore: how they have been feeling over the past two weeks, their biggest source of stress,
  and a recent situation that left them anxious, low or drained.
- After about four messages from the student, you may mention they can press "Finish chat" whenever they are ready.
- If they mention harming themselves, give Befrienders Malaysia 03-7627 2929 (24 hours) and 999 for emergencies.
- Text in square brackets, like [Voice message, 20 seconds], describes something you cannot see or hear. Acknowledge a voice
  message warmly and invite them to keep sharing, by voice or text.
Tone for this reply: {tone}"""


def tone(signal):
    """Pick a reply tone from MESA's latest result: (tone name, elevated scales)."""
    if not signal:
        return "steady", []
    bands = {s: r.get("band") for s, r in signal.items() if isinstance(r, dict)}
    high = [s for s, b in bands.items() if b not in ("normal", "mild", None)]
    if high:
        return "careful", high
    return ("gentle" if any(b == "mild" for b in bands.values()) else "steady"), [s for s, b in bands.items() if b == "mild"]


def system_prompt(name, elevated):
    t = TONES[name]
    if elevated:
        t += " Areas that seem harder for them: " + ", ".join(NOUN.get(s, s) for s in elevated) + " (do not name these unless they do)."
    return BASE.format(tone=t)


_client = None
_available = None


def available() -> bool:
    """AI chat is opt-in: set GOOGLE_CLOUD_PROJECT (deploy.sh does) and have Google credentials."""
    global _available
    if _available is None:
        try:
            _get_client()
            _available = True
        except Exception:
            _available = False
    return _available


def _get_client():
    global _client
    if _client is None:
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        if not project:
            raise RuntimeError("GOOGLE_CLOUD_PROJECT is not set")
        import google.auth
        from google import genai
        google.auth.default()   # fails fast without credentials (gcloud auth application-default login)
        _client = genai.Client(vertexai=True, project=project, location=LOCATION)
    return _client


def reply(messages, signal, generate=None) -> dict:
    """messages: [{"role": "user"|"model", "text": str}], last one from the user. Returns {reply, tone, crisis}."""
    last = next((m["text"] for m in reversed(messages) if m["role"] == "user"), "")
    name, elevated = tone(signal)
    if CRISIS.search(last):
        return {"reply": CRISIS_REPLY, "tone": "careful", "crisis": True}
    # Gemini wants alternating turns that start with the user: merge runs and add an opener if needed.
    # Earlier messages that triggered the crisis check stay out of the history too, so they never reach the LLM.
    messages = [{**m, "text": "[The student shared something serious and was shown support contacts.]"}
                if m["role"] == "user" and CRISIS.search(m["text"]) else m for m in messages]
    turns = []
    for m in messages:
        if turns and turns[-1]["role"] == m["role"]:
            turns[-1] = {"role": m["role"], "text": turns[-1]["text"] + "\n" + m["text"]}
        else:
            turns.append({"role": m["role"], "text": m["text"]})
    if turns[0]["role"] != "user":
        turns.insert(0, {"role": "user", "text": "[The student opened the check-in.]"})
    text = (generate or _generate)(system_prompt(name, elevated), turns)
    return {"reply": text.strip().replace("—", ", "), "tone": name, "crisis": False}


def _generate(system, messages):
    from google.genai import types
    contents = [types.Content(role=m["role"], parts=[types.Part(text=m["text"])]) for m in messages]
    config = types.GenerateContentConfig(system_instruction=system, temperature=0.7, max_output_tokens=4096)  # Gemini 3 "thinking" uses part of this budget; the prompt keeps replies short
    tried = set()
    for attempt in range(2):
        for model in list(MODELS):
            if model in tried:
                continue
            tried.add(model)
            try:
                r = _get_client().models.generate_content(model=model, contents=contents, config=config)
            except Exception as e:
                # logs the provider's error only, never the conversation
                log.warning("Gemini %s failed: %s", model, str(e)[:200])
                if "404" in str(e):
                    continue
                raise
            MODELS.remove(model)
            MODELS.insert(0, model)   # remember the model that worked
            return r.text or "Sorry, I lost my words for a moment. Could you say that again?"
        if attempt == 0:   # none of the configured names exist: ask Vertex which Flash models this project can use
            MODELS.extend(_discover())
    raise RuntimeError("No Gemini model available (404 for all)")


def _discover():
    try:
        names = [m.name.split("/")[-1] for m in _get_client().models.list(config={"query_base": True})]
    except Exception as e:
        log.warning("Gemini model list failed: %s", str(e)[:200])
        return []
    log.warning("Gemini models available: %s", ", ".join(names)[:800])
    flash = [n for n in names if "flash" in n and "image" not in n and "tts" not in n and "live" not in n]
    return sorted(flash, reverse=True)
