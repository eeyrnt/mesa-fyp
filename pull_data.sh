#!/usr/bin/env bash
# Copy online participants' data from the private Cloud Storage bucket into the OneDrive folders.
# Usage: ./pull_data.sh   (safe to run any time; it only adds or updates files, it never deletes)
# Consent records go to the "consent" folder next to "raw", the same place in-person e-consent uses.
set -euo pipefail
BUCKET=${BUCKET:-$(gcloud config get-value project 2>/dev/null)-data}
DEST=${DEST:-"$HOME/OneDrive - Sunway Education Group/MESA/data"}
[ -d "$DEST/raw" ] || { echo "OneDrive data folder not found: $DEST/raw"; exit 1; }
mkdir -p "$DEST/consent"
gcloud storage rsync -r "gs://$BUCKET/raw" "$DEST/raw"
gcloud storage rsync -r "gs://$BUCKET/consent" "$DEST/consent" 2>/dev/null || echo "(no consent records yet)"
echo "Copied to $DEST. When collection ends, delete the cloud copy: gcloud storage rm -r gs://$BUCKET/raw gs://$BUCKET/consent"
