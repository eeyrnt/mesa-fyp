# MESA: Multimodal Emotion and Stress Assessment

Research prototype and counsellor-facing screening aid. Not a diagnosis tool.

## Setup (on your Mac)
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt   # app deps + pytest
    pytest                      # uses fake embedders, no downloads

## Collecting data (interview session)
**One-computer, in-person session (same screen, script and order for every participant).** The whole session runs on your MacBook, nothing goes online:

    python -m collect.run --data-dir "~/Library/CloudStorage/OneDrive-<your Sunway folder>/MESA/data/raw"

Open http://localhost:8000/session in Chrome. Flow: you set up the microphone and confirm the signed paper consent, hand the laptop over, the participant does demographics, DASS-21 and the three written prompts, then you read the opening script, press Start recording, and the questions Q1 to Q10 appear one per screen (right/left arrow keys or buttons move on), then you press Stop and save and read the closing script (so it is not recorded). The audio check runs straight away (repeat the interview if it fails), then you tick the checklist and click Start next participant. Question wording, order and timing are logged identically every time, and the microphone name is saved with each participant. The screen is kept awake while recording. Use the same microphone and room for every participant.

Self-guided session on the same laptop: open http://localhost:8000/take instead (welcome and information sheet, e-consent, questionnaire, one recording per interview question). The participant types the access code printed when the server starts. Nothing goes online; answers save straight into the data folder.

The data folder should be inside the OneDrive desktop app's folder (set it to "Always keep on this device"); the server warns if it is not.

Notes
- /session uses paper consent; keep it separate from this folder, as in your ethics documents. /take e-consent is saved to the "consent" folder next to the data folder, never inside it.
- Withdrawal (the participant's button) deletes the folder. OneDrive keeps deleted files in its recycle bin, so empty it afterwards.
- Echo cancellation, noise suppression and auto gain are switched off in the recorder on purpose, to keep the voice signal unaltered.
- Recordings are saved at the microphone's native rate (usually 44.1 or 48 kHz), as 16-bit mono WAV.

## When your data is ready
1. Put one folder per participant in `data/raw/`:
       data/raw/STU001/dass.json   {"1": 0, ..., "21": 3}   (null = unanswered)
       data/raw/STU001/text.json   {"C1": "...", "C2": "...", "C3": "..."}
       data/raw/STU001/audio.wav
2. Train everything:                    python -m ml.train --data data/raw
   (first run downloads DistilBERT and Wav2Vec2 from Hugging Face; embeddings are cached in data/embeddings)
3. Compare against the baselines (TF-IDF, ComParE_2016 + SVM and the other models):   python -m ml.compare --data data/raw
4. Read `results/results.md`, then serve:   uvicorn api.main:app --reload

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
