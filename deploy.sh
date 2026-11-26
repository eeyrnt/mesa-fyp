#!/usr/bin/env bash
# Publish to Google Cloud Run (built by Cloud Build). One-time setup: gcloud auth login, gcloud config set project <id>
#   ./deploy.sh            proof-of-concept app (api/), service "mesa", us-central1
#   ./deploy.sh collect    online data collection (/take), service "mesa-collect", Singapore, data in a private bucket
#                          first time: MESA_PIN=<access code> ./deploy.sh collect   (later deploys keep the code)
set -euo pipefail
cd "$(dirname "$0")"
PROJECT=$(gcloud config get-value project 2>/dev/null)
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
echo "__pycache__/" > "$STAGE/.gcloudignore"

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
# Ethics: models and results from participant data must not leave the laptop. The app is always published from the
# synthetic demo copies (models_demo/, results_demo/), never from models/ or results/, which may hold real-data output.
# Make the demo copies with: python -m ml.synth && python -m ml.train --data data/synthetic && python -m ml.insights --data data/synthetic,
# then copy models/ and results/ to models_demo/ and results_demo/.
DEMO_MODELS=${DEMO_MODELS:-models_demo} DEMO_RESULTS=${DEMO_RESULTS:-results_demo}
grep -q '"data": *"[^"]*synthetic' "$DEMO_MODELS/meta.json" \
  || { echo "$DEMO_MODELS is not the synthetic demo model. Real-participant models must not be published."; exit 1; }
n_model=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['n'])" "$DEMO_MODELS/meta.json")
n_res=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['n'])" "$DEMO_RESULTS/results.json")
[ "$n_model" = "$n_res" ] || { echo "$DEMO_RESULTS (n=$n_res) does not match $DEMO_MODELS (n=$n_model). Refusing to publish."; exit 1; }

# Stage a clean copy instead of letting gcloud read .gitignore.
mkdir -p "$STAGE/collect/static"
cp -R Dockerfile requirements.txt api ml "$STAGE/"
cp -R "$DEMO_MODELS" "$STAGE/models" && cp -R "$DEMO_RESULTS" "$STAGE/results"
rm -f "$STAGE/results/demographics.md"   # never part of the demo
cp collect/static/{style.css,recorder.js,content.json,ribbon.svg} "$STAGE/collect/static/"

# One instance max caps the cost; it scales to zero when idle (first visit after that takes ~30 s).
# GOOGLE_CLOUD_PROJECT turns on the AI chat (Gemini on Vertex AI); the service account needs roles/aiplatform.user.
gcloud run deploy mesa --source "$STAGE" --region "$REGION" --memory 4Gi --cpu 2 \
  --max-instances 1 --timeout 300 --allow-unauthenticated --quiet \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$PROJECT,GOOGLE_CLOUD_LOCATION=global"
