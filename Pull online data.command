#!/usr/bin/env bash
# Double-click in Finder: copies new online participants (STU101 onward) from Google Cloud into OneDrive.
cd "$(dirname "$0")" && ./pull_data.sh
echo; read -n 1 -s -r -p "Done. Press any key to close."
