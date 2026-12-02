#!/usr/bin/env bash
# Copy online participants' data from the private Cloud Storage bucket into the OneDrive folders.
# Usage: ./pull_data.sh   (safe to run any time; it only adds or updates files, it never deletes)
# Consent records go to the "consent" folder next to "raw", the same place in-person e-consent uses.
set -euo pipefail
BUCKET=${BUCKET:-$(gcloud config get-value project 2>/dev/null)-data}
DEST=${DEST:-"$HOME/OneDrive - Sunway Education Group/MESA/data"}
[ -d "$DEST/raw" ] || { echo "OneDrive data folder not found: $DEST/raw"; exit 1; }
mkdir -p "$DEST/consent"
# OneDrive sometimes touches gcloud's temp file mid-copy (hash mismatch); a second pass fixes it.
pull() { gcloud storage rsync -r -x '^\.counter$' "gs://$BUCKET/raw" "$DEST/raw"; }
before=$(ls "$DEST/raw" | sort)
pull || pull
new=$(comm -13 <(echo "$before") <(ls "$DEST/raw" | sort) | grep '^STU' | tr '\n' ' ' || true)
if [ -n "$new" ]; then   # Mac notification for each run that brings in new participants
  osascript -e "display notification \"New respondent: $new\" with title \"MESA\" sound name \"Glass\"" || true
fi
gcloud storage rsync -r "gs://$BUCKET/consent" "$DEST/consent" 2>/dev/null || echo "(no consent records yet)"
gcloud storage rsync -r "gs://$BUCKET/usability" "$DEST/usability_online" 2>/dev/null || echo "(no usability responses yet)"
echo "Copied to $DEST. When collection ends, delete the cloud copy: gcloud storage rm -r gs://$BUCKET/raw gs://$BUCKET/consent gs://$BUCKET/usability"
