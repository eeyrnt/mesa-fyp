"""Central settings. Change models and paths here."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = ROOT / "data" / "raw"
EMB_DIR = ROOT / "data" / "embeddings"
MODELS = ROOT / "models"
DAIC_DIR = Path(os.environ.get("MESA_DAIC_DIR", Path.home() / "datasets" / "daic-woz"))   # optional, see ml/daic.py
RESULTS = ROOT / "results"
# Sessions kept on disk but left out of every analysis (code -> reason shown in the ingest table)
EXCLUDED = {"STU122": "duplicate: same person as STU128, whose complete second session is kept"}

TEXT_MODEL = "distilbert-base-uncased"
SPEECH_MODEL = "facebook/wav2vec2-base"
EMOTION_TEXT_MODEL = "j-hartmann/emotion-english-distilroberta-base"   # 7 emotions; card states no licence, cite it
EMOTION_SPEECH_MODEL = "superb/wav2vec2-base-superb-er"                # Wav2Vec2-base tuned on IEMOCAP, Apache-2.0
ASR_MODEL = "openai/whisper-small.en"                                 # speech-to-text, runs locally (MIT licence)
SPEECH_LAYER = 6            # hidden layer to pool; middle layers usually carry more paralinguistic info. Tune it.

SR = 16000                  # Wav2Vec2 input rate
SEG_SECONDS = 20.0          # long recordings are cut into chunks to limit memory
MIN_SEG_SECONDS = 2.0
VAD_DB = -40.0              # frames more than 40 dB below the loudest frame are dropped
USE_DIARISATION = False     # optional, needs pyannote + a Hugging Face token (see speech_prep.participant_only)

SUBSCALES = ("depression", "anxiety", "stress")
SEED = 42
