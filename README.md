# MESA: Multimodal Emotion and Stress Assessment

Research prototype and counsellor-facing screening aid. Not a diagnosis tool.

## Setup (on your Mac)
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt   # app deps + pytest
    pytest                      # 32 tests, uses fake embedders, no downloads

## Collecting data (interview session)
**Recommended: one-computer session (same screen, script and order for every participant).** The whole session runs on your MacBook:

    python -m collect.run --local-only --data-dir "~/Library/CloudStorage/OneDrive-<your Sunway folder>/MESA/data/raw"

Open http://localhost:8000/session in Chrome. Flow: you set up the microphone and confirm the signed paper consent, hand the laptop over, the participant does demographics, DASS-21 and the three written prompts, then you read the opening script, press Start recording, and the questions Q1 to Q10 appear one per screen (right/left arrow keys or buttons move on), then you press Stop and save and read the closing script (so it is not recorded). The audio check runs straight away (repeat the interview if it fails), then you tick the checklist and click Start next participant. Question wording, order and timing are logged identically every time, and the microphone name is saved with each participant. The screen is kept awake while recording. Use the same microphone and room for every participant.

The two-device option below (participant on their own phone or laptop, you on /interview) still works.

### Two-device option
Data is written straight into a folder synced by the OneDrive desktop app (Sunway account), in the layout the analysis code reads.

1. In the OneDrive app, create a folder such as `MESA/data/raw` and set it to "Always keep on this device".
2. Start the server on your Mac (use a private Wi-Fi such as your phone hotspot, not shared campus Wi-Fi):

       python -m collect.run --data-dir "~/Library/CloudStorage/OneDrive-<your Sunway folder>/MESA/data/raw"

   It prints a participant link, an interviewer link and a 4-digit PIN. A warning appears if the folder is not inside OneDrive.
3. Participant: collect the signed paper consent form first, give them the PIN, and they open the participant link on a laptop or phone. They do demographics, DASS-21 (one item per screen, skippable) and the three written prompts, then see their code.
4. Interviewer (this Mac only): open http://localhost:8000/interview, pick the code, enable the mic, read the opening script, press Start, move through Q1 to Q10 with the arrow keys, press Stop and save, then read the closing script (so it is not recorded). The audio quality check runs straight away.
5. Tick the post-interview checklist and save.

Notes
- Names and signatures are never stored digitally. Keep the paper consent form separate from this folder, as in your ethics documents.
- Withdrawal (participant button or the interviewer page) deletes the folder. OneDrive keeps deleted files in its recycle bin, so empty it afterwards.
- Echo cancellation, noise suppression and auto gain are switched off in the recorder on purpose, to keep the voice signal unaltered.
- Recordings are saved at the microphone's native rate (usually 44.1 or 48 kHz), as 16-bit mono WAV.

## When your data is ready
1. Put one folder per participant in `data/raw/`:
       data/raw/STU001/dass.json   {"1": 0, ..., "21": 3}   (null = unanswered)
       data/raw/STU001/text.json   {"C1": "...", "C2": "...", "C3": "..."}
       data/raw/STU001/audio.wav
2. Check inclusion and text baseline:   python -m ml.run_baselines data/raw
3. Optional speech baseline:            python -m ml.speech_baseline data/raw
4. Train everything:                    python -m ml.train --data data/raw
   (first run downloads DistilBERT and Wav2Vec2 from Hugging Face; embeddings are cached in data/embeddings)
5. Read `results/results.md`, then serve:   uvicorn api.main:app --reload

## Layout
- `ml/config.py` models, paths, speech layer, segment length
- `ml/speech_prep.py` mono, 16 kHz, VAD, normalise, segment (optional diarisation, untested)
- `ml/embed.py` frozen DistilBERT and Wav2Vec2 embeddings with caching
- `ml/heads.py` small logistic regression classifiers on the embeddings
- `ml/train.py` nested CV, fusion, bootstrap CIs, saves models and results
- `ml/predict.py` loads saved models and scores new text or audio
- `models/mesa_heads.joblib` the trained classifiers (gitignored)
- `api/main.py` FastAPI: POST /predict with `text` and/or `audio` (wav)
- `data/`, `models/`, `results/` stay local and are gitignored (no participant data in git or cloud)

## Insights (after training)
    python -m ml.insights --data data/raw
Writes `results/insights.md` and `results/insights.json`: which modality carries the signal, where fusion helps or hurts, words linked to elevated scores, voice features vs DASS scores (with multiple-testing correction), and how well the DASS score itself can be predicted. Exploratory only, with a small sample.

## Useful options
    python -m ml.train --five-class        # use all 5 DASS bands
    python -m ml.train --C 0.01            # stronger regularisation for tiny samples
Speech layer and models: edit `ml/config.py`.
