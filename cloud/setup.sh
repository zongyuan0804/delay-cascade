#!/usr/bin/env bash
# One-time: APIs, the data bucket, and Private Google Access (Dataproc Serverless workers have no public IP).
set -euo pipefail; source "$(dirname "$0")/env.sh"
gcloud services enable dataproc.googleapis.com storage.googleapis.com compute.googleapis.com --project "$PROJECT"
gcloud storage buckets describe "gs://$BUCKET" --project "$PROJECT" >/dev/null 2>&1 ||
  gcloud storage buckets create "gs://$BUCKET" --project "$PROJECT" --location "$REGION" --uniform-bucket-level-access
gcloud compute networks subnets update default --region "$REGION" --enable-private-ip-google-access --project "$PROJECT"
echo "ready: gs://$BUCKET in $REGION"
