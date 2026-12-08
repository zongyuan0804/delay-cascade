#!/usr/bin/env bash
# What is running or stored right now (run this before you walk away).
set -uo pipefail; source "$(dirname "$0")/env.sh"
echo "== Dataproc Serverless batches (any RUNNING ones cost money until they finish)"
gcloud dataproc batches list --project "$PROJECT" --region "$REGION" --limit 10 --format="table(name.basename(),state,createTime)"
echo "== Dataproc clusters (should be none)"
gcloud dataproc clusters list --project "$PROJECT" --region "$REGION"
echo "== VMs (should be none)"
gcloud compute instances list --project "$PROJECT"
echo "== bucket size"
gcloud storage du -s -r "gs://$BUCKET" 2>/dev/null
