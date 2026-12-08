#!/usr/bin/env bash
# Laptop -> GCS. Bronze is immutable, so rsync only sends new months.
set -euo pipefail; source "$(dirname "$0")/env.sh"; cd "$(dirname "$0")/.."
gcloud storage rsync -r data/bronze/bts   "gs://$BUCKET/bronze/bts"   --exclude='.*\.(log|pid|zip|bz2|tmp)$'
gcloud storage rsync -r data/bronze/ghcnh "gs://$BUCKET/bronze/ghcnh" --exclude='.*\.log$'
gcloud storage cp data/silver/dim_airport.parquet data/silver/dim_carrier.parquet "gs://$BUCKET/silver/"
gcloud storage du -s -r "gs://$BUCKET/bronze"
