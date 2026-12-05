# Proof-of-concept app (api/) as a container, for Google Cloud Run or any container host. Deploy via ./deploy.sh.
FROM python:3.12-slim

RUN useradd -m -u 1000 user
USER user
ENV PATH=/home/user/.local/bin:$PATH HF_HOME=/home/user/.cache/huggingface PYTHONUNBUFFERED=1
WORKDIR /home/user/app

# CPU-only torch keeps the image small; opensmile is only for the offline baselines.
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user --index-url https://download.pytorch.org/whl/cpu torch==2.14.1 \
 && grep -v opensmile requirements.txt > /tmp/req.txt && pip install --no-cache-dir --user -r /tmp/req.txt

# Bake the frozen encoders into the image so the first prediction does not wait on a download.
RUN python -c "from transformers import AutoModel, AutoTokenizer, Wav2Vec2FeatureExtractor, Wav2Vec2Model; \
AutoTokenizer.from_pretrained('distilbert-base-uncased'); AutoModel.from_pretrained('distilbert-base-uncased'); \
Wav2Vec2FeatureExtractor.from_pretrained('facebook/wav2vec2-base'); Wav2Vec2Model.from_pretrained('facebook/wav2vec2-base'); \
from transformers import AutoFeatureExtractor, AutoModelForAudioClassification, AutoModelForSequenceClassification; \
AutoTokenizer.from_pretrained('j-hartmann/emotion-english-distilroberta-base'); AutoModelForSequenceClassification.from_pretrained('j-hartmann/emotion-english-distilroberta-base'); \
AutoFeatureExtractor.from_pretrained('superb/wav2vec2-base-superb-er'); AutoModelForAudioClassification.from_pretrained('superb/wav2vec2-base-superb-er'); \
from transformers import pipeline; pipeline('automatic-speech-recognition', model='openai/whisper-small.en')"

COPY --chown=user . .
CMD uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080}
