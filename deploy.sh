#!/usr/bin/env bash
# Publish to Google Cloud Run (built by Cloud Build). One-time setup: gcloud auth login, gcloud config set project <id>
#   ./deploy.sh            proof-of-concept app (api/), service "mesa", us-central1
#   ./deploy.sh survey     usability survey site (/survey), service "mesa-survey", Singapore, bucket folder "usability"
#   ./deploy.sh collect    online data collection (/take), service "mesa-collect", Singapore, data in a private bucket
#                          first time: MESA_PIN=<access code> ./deploy.sh collect   (later deploys keep the code)
set -euo pipefail
cd "$(dirname "$0")"
PROJECT=$(gcloud config get-value project 2>/dev/null)
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
echo "__pycache__/" > "$STAGE/.gcloudignore"

if [ "${1:-}" = "survey" ]; then
  # Usability survey site (/survey), its own service "mesa-survey". It can only see the "usability" folder of the bucket,
  # never participant data. First time: MESA_PIN=<access code> MESA_RESULTS_PIN=<results code> ./deploy.sh survey
  # (later deploys keep both; pass either one again to change it)
  REGION=${REGION:-asia-southeast1}
  BUCKET=${BUCKET:-$PROJECT-data}
  mkdir -p "$STAGE/collect/static" "$STAGE/usability"
  cp -R survey "$STAGE/"
  cp collect/static/style.css collect/static/ribbon.svg "$STAGE/collect/static/"
  cp usability/__init__.py usability/score_sus.py "$STAGE/usability/"
  grep -E "^(numpy|fastapi|uvicorn)==" requirements.txt > "$STAGE/requirements.txt"   # same pinned versions as the rest
  cat > "$STAGE/Dockerfile" <<'DOCKER'
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY . .
CMD uvicorn survey.server:app --host 0.0.0.0 --port ${PORT:-8080}
DOCKER
  ENV="MESA_SURVEY_DIR=/data"
  [ -n "${MESA_PIN:-}" ] && ENV="$ENV,MESA_PIN=$MESA_PIN"
  [ -n "${MESA_RESULTS_PIN:-}" ] && ENV="$ENV,MESA_RESULTS_PIN=$MESA_RESULTS_PIN"
  if [ -z "${MESA_PIN:-}${MESA_RESULTS_PIN:-}" ] && ! gcloud run services describe mesa-survey --region "$REGION" >/dev/null 2>&1; then
    echo "First deploy: set both codes, e.g.  MESA_PIN=482913 MESA_RESULTS_PIN=917305 ./deploy.sh survey"; exit 1
  fi
  # One instance: response codes are numbered by a single process.
  gcloud run deploy mesa-survey --source "$STAGE" --region "$REGION" --memory 512Mi --cpu 1 \
    --max-instances 1 --allow-unauthenticated --quiet --execution-environment gen2 \
    --clear-volumes --clear-volume-mounts \
    --add-volume "name=data,type=cloud-storage,bucket=$BUCKET,mount-options=only-dir=usability" --add-volume-mount "volume=data,mount-path=/data" \
    --update-env-vars "$ENV"
  echo "Survey links: <service URL>/survey/student and /survey/counsellor; your page: /survey"
  exit 0
fi

if [ "${1:-}" = "collect" ]; then
  REGION=${REGION:-asia-southeast1}
  BUCKET=${BUCKET:-$PROJECT-data}
  # Only code goes up: collect/ and ml/ (for the audio checks). Never data/, models/ or results/.
  cp Dockerfile.collect "$STAGE/Dockerfile"
  cp -R requirements.txt collect ml "$STAGE/"
  ENV="MESA_DATA_DIR=/data/raw,MESA_CONSENT_DIR=/data/consent,MESA_CODE_START=100"
  if [ -n "${MESA_PIN:-}" ]; then ENV="$ENV,MESA_PIN=$MESA_PIN"
  elif ! gcloud run services describe mesa-collect --region "$REGION" >/dev/null 2>&1; then
    echo "First deploy: set an access code, e.g.  MESA_PIN=482913 ./deploy.sh collect"; exit 1
  fi
  # One instance: participant codes are numbered by a single process. The bucket is mounted at /data.
  gcloud run deploy mesa-collect --source "$STAGE" --region "$REGION" --memory 1Gi --cpu 1 \
    --max-instances 1 --timeout 900 --allow-unauthenticated --quiet --execution-environment gen2 \
    --clear-volumes --clear-volume-mounts \
    --add-volume "name=data,type=cloud-storage,bucket=$BUCKET" --add-volume-mount "volume=data,mount-path=/data" \
    --update-env-vars "$ENV"
  exit 0
fi

REGION=${REGION:-us-central1}   # a free-tier region
# Publishes the model trained on real participant data (approved by Dr. Teoh, 2026-11-30). Only the trained heads and
# aggregate results go up: never data/, demographics or participant codes. For the synthetic demo instead:
#   PUB_MODELS=models_demo PUB_RESULTS=results_demo ./deploy.sh
PUB_MODELS=${PUB_MODELS:-models} PUB_RESULTS=${PUB_RESULTS:-results}
n_model=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['n'])" "$PUB_MODELS/meta.json")
n_res=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['n'])" "$PUB_RESULTS/results.json")
[ "$n_model" = "$n_res" ] || { echo "$PUB_RESULTS (n=$n_res) does not match $PUB_MODELS (n=$n_model). Refusing to publish."; exit 1; }
daic=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('daic_woz', 0))" "$PUB_MODELS/meta.json")
[ "$daic" = "0" ] || { echo "$PUB_MODELS was trained with DAIC-WOZ, whose licence does not allow publishing it. Retrain without --daic."; exit 1; }

# Stage a clean copy instead of letting gcloud read .gitignore.
mkdir -p "$STAGE/collect/static" "$STAGE/results"
cp -R Dockerfile requirements.txt api ml "$STAGE/"
cp -R "$PUB_MODELS" "$STAGE/models"
cp "$PUB_RESULTS"/{results.json,results.md} "$STAGE/results/"
# Drop participant codes from the per-person error list (keep the bands) and the local folder path from meta.json.
python3 - "$PUB_RESULTS/insights.json" "$STAGE/results/insights.json" "$STAGE/models/meta.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for e in d.get("errors", {}).values():
    for row in e.get("misclassified", []):
        row.pop("participant", None)
json.dump(d, open(sys.argv[2], "w"))
m = json.load(open(sys.argv[3]))
if "synthetic" not in m.get("data", ""):
    m["data"] = "MESA participants"
json.dump(m, open(sys.argv[3], "w"), indent=2)
PY
! grep -rqE 'STU[0-9]{3}|OneDrive' "$STAGE/models" "$STAGE/results" || { echo "Participant codes or local paths in the staged files. Refusing to publish."; exit 1; }
cp collect/static/{style.css,recorder.js,content.json,ribbon.svg} "$STAGE/collect/static/"

# One instance max caps the cost; it scales to zero when idle (first visit after that takes ~30 s).
# GOOGLE_CLOUD_PROJECT turns on the AI chat (Gemini on Vertex AI); the service account needs roles/aiplatform.user.
gcloud run deploy mesa --source "$STAGE" --region "$REGION" --memory 4Gi --cpu 2 \
  --max-instances 1 --timeout 300 --allow-unauthenticated --quiet \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$PROJECT,GOOGLE_CLOUD_LOCATION=global"
