#!/usr/bin/env bash
# Publish the proof-of-concept app to Google Cloud Run (built from the Dockerfile by Cloud Build).
# Usage: ./deploy.sh   (one-time setup: gcloud auth login, gcloud config set project <id>)
set -euo pipefail
cd "$(dirname "$0")"
REGION=${REGION:-us-central1}   # a free-tier region

# Ethics: models trained on participant data must not leave the laptop. Only the synthetic demo model is published.
grep -q '"data": *"[^"]*synthetic' models/meta.json \
  || { echo "models/ is not the synthetic demo model. Real-participant models must not be published."; exit 1; }

# models/ and results/ are gitignored, so stage a clean copy instead of letting gcloud read .gitignore.
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/collect/static"
cp -R Dockerfile requirements.txt api ml models results "$STAGE/"
cp collect/static/{style.css,recorder.js,content.json,ribbon.svg} "$STAGE/collect/static/"
echo "__pycache__/" > "$STAGE/.gcloudignore"

# One instance max caps the cost; it scales to zero when idle (first visit after that takes ~30 s).
# GOOGLE_CLOUD_PROJECT turns on the AI chat (Gemini on Vertex AI); the service account needs roles/aiplatform.user.
gcloud run deploy mesa --source "$STAGE" --region "$REGION" --memory 4Gi --cpu 2 \
  --max-instances 1 --timeout 300 --allow-unauthenticated --quiet \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$(gcloud config get-value project 2>/dev/null),GOOGLE_CLOUD_LOCATION=global"
