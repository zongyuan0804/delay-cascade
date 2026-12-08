#!/usr/bin/env bash
# After grading: delete the bucket (all layers). The code and README stay in the repo.
set -euo pipefail; source "$(dirname "$0")/env.sh"
read -r -p "Delete gs://$BUCKET and everything in it? [y/N] " ok; [ "$ok" = y ] || exit 0
gcloud storage rm -r "gs://$BUCKET"
