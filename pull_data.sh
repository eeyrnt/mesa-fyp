#!/usr/bin/env bash
# Copy the online usability survey responses (SUS) from the private Cloud Storage bucket into OneDrive.
# Usage: ./pull_data.sh   (safe to run any time; it only adds or updates files, it never deletes)
set -euo pipefail
BUCKET=${BUCKET:-$(gcloud config get-value project 2>/dev/null)-data}
DEST=${DEST:-"$HOME/OneDrive - Sunway Education Group/MESA/data"}
[ -d "$DEST" ] || { echo "OneDrive data folder not found: $DEST"; exit 1; }
gcloud storage rsync -r "gs://$BUCKET/usability" "$DEST/usability_online" 2>/dev/null || echo "(no usability responses yet)"
echo "Copied to $DEST/usability_online. When the survey ends, delete the cloud copy: gcloud storage rm -r gs://$BUCKET/usability"
