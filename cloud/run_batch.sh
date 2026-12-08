#!/usr/bin/env bash
# Submit a Spark job to Dataproc Serverless. There is no cluster to forget: each batch gets its
# workers, runs, and releases them. --ttl is a hard cap on run time as a second safety net.
#   cloud/run_batch.sh legs | weather | model
set -euo pipefail; source "$(dirname "$0")/env.sh"; cd "$(dirname "$0")/.."
G="gs://$BUCKET"; ID="dc-$1-$(date +%m%d-%H%M)"
COMMON=(--project "$PROJECT" --region "$REGION" --version 2.2 --batch "$ID" --ttl 2h
        --deps-bucket "$G" --properties "${PROPS:-spark.executor.cores=4,spark.dynamicAllocation.maxExecutors=${MAXEXEC:-6}}")
case "$1" in
  legs)    gcloud dataproc batches submit pyspark spark/build_legs.py "${COMMON[@]}" -- \
             --bronze "$G/bronze" --silver "$G/silver" --gold "$G/gold" --shuffle 400 "${@:2}" ;;
  weather) gcloud dataproc batches submit pyspark spark/build_weather.py "${COMMON[@]}" -- \
             --bronze "$G/bronze" --silver "$G/silver" "${@:2}" ;;
  model)   gcloud dataproc batches submit pyspark spark/risk_model.py "${COMMON[@]}" -- \
             --silver "$G/silver" --gold "$G/gold" "${@:2}" ;;
  *) echo "usage: $0 legs|weather|model"; exit 1 ;;
esac
gcloud dataproc batches describe "$ID" --project "$PROJECT" --region "$REGION" \
  --format="table(state,createTime,stateTime,runtimeInfo.approximateUsage.milliDcuSeconds,runtimeInfo.approximateUsage.shuffleStorageGbSeconds)" | tee -a cloud/batches.log
