---
name: run-pipeline
description: Run the Delay Cascade pipeline stages in order, locally or on Dataproc Serverless, with a check after each stage.
---
# Run the pipeline

Order matters: each stage reads the previous layer. Use `.venv/bin/python`.

| # | Stage | Command | Check before moving on |
|---|---|---|---|
| 1 | Bronze BTS | `python ingest/download_bts.py 1987-10 2026-09 --workers 5` then `python ingest/download_bts_1990s.py 1990 1999` then `python ingest/bts_schema.py` | 468 files `bts_YYYY_MM.parquet`; `bts_schema.py` prints "conformed 0 files" on a second run |
| 2 | Dims | `python ingest/build_dims.py` | `dims_summary.json`: `legs_without_tz` near 0 |
| 3 | Bronze weather | `for y in $(seq 1987 2026); do python ingest/download_weather.py $y; done` | about 30 files a year (DEN starts 1995) |
| 4 | Upload | `cloud/upload.sh` | `gcloud storage du` matches local bronze size |
| 5 | Silver + gold legs | cloud: `cloud/run_batch.sh legs`; local for one year: `python spark/build_legs.py --master "local[8]" --glob "bts_2025_*.parquet"` | `spark_run.json`: legs, cascades, ask_twice_spark |
| 6 | Silver weather | `cloud/run_batch.sh weather` | hours per year about 30 x 8,760 |
| 7 | Gold model | `cloud/run_batch.sh model` | AUC on the held-out years beats the slack-only baseline |
| 8 | Pull gold | `gcloud storage rsync -r gs://$BUCKET/gold data/gold` (and silver/fact_leg if needed) | |
| 9 | Analysis | `python analysis/eda.py`, `python queries/run_all.py`, `source env.sh && python analysis/ask_it_twice.py` | ask_it_twice `agree: true` |
| 10 | Live | `stream/faa_poller.py` + `stream/faa_stream.py` (or `cloud/run_batch.sh stream`) | `airport_status` updates every minute |

If a stage fails, fix the cause and rerun that stage only; bronze is never re-downloaded unless missing.
