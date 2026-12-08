# Delay Cascade

**How one late aircraft ripples through the U.S. flight network, and which flights it will hit next.**
Zongyuan (Mike) Li · ADSP 32030 Scalable Data Systems · Final project, December 2026

> Final deck: `final/Delay_Cascade_Final.pdf` · Recording: see the Canvas submission · Week 8 check-in: `checkin/`

## 1. The problem

A plane flies five or six legs a day. When one leg is late, the next one often leaves late too, because
it is the same aircraft. In BTS's own delay causes, *late-arriving aircraft* is the largest cause of
delay minutes, larger than weather or air traffic control.

**Audience.** Airline network planners, who decide how much ground time ("buffer") each turn gets,
and operations control, who decide which flights to protect on a bad day.

**What a good answer changes.** Buffer is expensive: every minute on the ground is a minute the
aircraft is not flying. If we know *where* a minute of buffer removes the most downstream delay, a
planner can move buffer from turns where it does nothing to turns where it stops cascades.
Live, ops control can see which of the next few hours' flights are about to inherit a delay.

**Questions.**
1. Where and when does delay propagate, and how much does turn buffer matter?
2. How much is weather, compared with the schedule?
3. Which flights are at risk right now?

<!-- RESULTS -->
**Findings** (every number below is written by `analysis/readme_results.py` from the pipeline's JSON)

| Question | Answer |
|---|---|
| Q1. Where does delay propagate? | On short turns. A minute of delay before a turn under 45 min causes **0.63** downstream minutes; before a turn of 2 h or more, **0.04**. Quick-turn hubs amplify most (DAL 0.43, MDW 0.29; MIA 0.10 at the bottom). |
| ... and over time? | Schedules tightened from 1995 to 2007 (turns with under 15 min slack 23% to 43%) and AF rose from 0.17 to 0.24. Padding from 2014 to 2019 brought it down to 0.20. Since 2021 tight turns are creeping back (26% to 35%). |
| Q2. How much is weather? | A thunderstorm hour starts a delay on **45%** of departures vs **15%** in calm weather, but those delays spread about the same (AF 0.20 vs 0.19). Weather is the trigger; the schedule is the amplifier. |
| Q3. Which flights are at risk now? | A Spark MLlib GBT trained on 2022-2024 and tested on 2025-2026 ranks turns from the schedule and the origin's weather (AUC **0.73** vs 0.64 for slack alone; riskiest decile inherits 29% of the time vs 1%). With the inbound's delay known, AUC is 0.96. The live model scores the expected schedule against the FAA feed and writes `flight_risk` to Atlas. |

**Recommendation.** Add buffer only to turns under an hour, starting at the hubs where a buffer minute removes
the most inherited delay (SAN 0.21, FLL 0.20, AUS 0.19 minutes per minute, 2025), and take it back from turns over two hours.

**Checks.** Late-arriving aircraft is 40% of BTS delay minutes in 2026. Our inherited delay
tracks BTS's late-aircraft minutes with correlation 0.81-0.94 in every year 2003-2026. The same
question (mean inherited delay, ORD departures, Dec 2025) gives **9.4438** in Spark, DuckDB SQL and Atlas MQL.
Plan-model drivers: `slack` (0.24), `dep_hour_local` (0.21), `month` (0.13).

**Scale.** 236M legs (1987-2026) and 26.8M cascades (from 1995, when tail numbers start), in one Dataproc Serverless batch:
44 min on 6 executors x 4 cores. Weather covers 30 hubs (65% of departures).
<!-- /RESULTS -->

## 2. Data sources

| Source | What | Size / rate | How it was obtained | Hard parts |
|---|---|---|---|---|
| BTS Reporting Carrier On-Time Performance | every domestic flight leg of the reporting carriers, Oct 1987 – Sep 2026 | **236,188,991 legs**, 468 months; about 106 GB of CSV as published (8.3 GB zipped for the PREZIP months) | `ingest/download_bts.py`: PREZIP monthly zips, 27 of 110 columns read straight out of the zip, Parquet, zip deleted | no 1990–1999 files on PREZIP; flaky server; garbled tail numbers Jan 2001 – Feb 2002 (kept: each code is still one aircraft); a few thousand repeated records (kept once); local times only; tail numbers sparse before 1995 |
| Harvard Dataverse, *Data Expo 2009* (CC0) | the same BTS records for 1990–1999 | 52.7 M legs, 0.64 GB bz2 | `ingest/download_bts_1990s.py`, renamed to the PREZIP columns | different column names and types; no state columns |
| NOAA GHCNh hourly | weather observations at the 30 hub airports, 1987–2026 | 1,193 station-years, 1.0 GB | `ingest/download_weather.py`, station list from `dim_airport` *before* download | ISD was frozen in Aug 2025; METAR text parsing; DEN station starts 1995 |
| FAA NAS Status | live airport programs: ground stops, GDPs, delays, closures | one XML snapshot per minute | `stream/faa_poller.py` | variable XML; most "closures" are GA-only NOTAMs |
| OpenSky Network | live aircraft positions (ADS-B) | one U.S. snapshot ≈ 700 aircraft | `stream/opensky_snapshot.py` | ICAO callsigns vs BTS IATA codes; 400 anonymous credits/day |

**Big-data rule.** Both halves: the history is ~106 GB of raw CSV and 236 M rows whose rotation logic
needs a full shuffle by aircraft, and the FAA feed is a live stream processed with Spark Structured Streaming.
The data is not in the repo; the scripts above re-download it.

## 3. Architecture

```mermaid
flowchart LR
  subgraph Sources
    BTS[BTS PREZIP<br/>1987-2026]
    DV[Dataverse<br/>1990s]
    NOAA[NOAA GHCNh<br/>30 hubs]
    FAA[FAA NAS status<br/>every 60 s]
    OS[OpenSky ADS-B]
  end
  subgraph Bronze["Bronze (GCS + laptop)"]
    B1[bts_YYYY_MM.parquet]
    B2[ghcnh station-years]
    B3[FAA XML + NDJSON landing]
  end
  subgraph Spark["Spark on Dataproc Serverless"]
    L[build_legs.py<br/>rotations, inherited vs own]
    W[build_weather.py]
    M[risk_model.py<br/>MLlib LR + GBT]
  end
  subgraph Silver
    FL[fact_leg]
    FW[fact_weather_hour]
    D[dim_airport, dim_carrier]
  end
  subgraph Gold
    FC[fact_cascade]
    RM[risk models, metrics]
    ES[expected schedule]
  end
  BTS --> B1; DV --> B1; NOAA --> B2; FAA --> B3
  B1 --> L --> FL --> FC
  B2 --> W --> FW
  FL --> M; FW --> M; M --> RM
  FL --> ES
  FC --> Q[DuckDB queries<br/>queries/sql]
  FL --> Q
  B3 --> SS[Spark Structured Streaming<br/>foreachBatch upserts]
  RM --> SS; ES --> SS
  SS --> ATL[(MongoDB Atlas<br/>airport_status, nas_events,<br/>airport_windows, flight_risk, hub_profile)]
  ATL --> MCP[Claude over the<br/>MongoDB MCP server]
  ATL --> APP[Streamlit dashboard]
  Q --> APP
```

**Each tool has one job.**
| Tool | Job | Why it fits |
|---|---|---|
| **Spark on Dataproc Serverless** (batch) | bronze → silver → gold: rotations by window functions over 236 M legs, weather, MLlib | the rotation rebuild is a full shuffle by tail number; serverless batches release their workers when done (no idle cluster) |
| **Spark Structured Streaming** | FAA snapshots → events, 15-min windows, live scoring | file source with checkpoints = exactly-once per snapshot; `foreachBatch` upserts |
| **Parquet + DuckDB** | silver/gold storage and the analysis queries | columnar scans of a few columns over all history, partition pruning by month, no server |
| **MongoDB Atlas** | live state only | variable-shape documents read by airport or flight key; history stays in Parquet |
| **Claude + MongoDB MCP server** | answers live questions in plain English | read-only; every answer replayed as MQL (`analysis/mcp_checks.py`) |

## 4. Layers and data model (medallion)

| Layer | Table | Grain | Key | Rows |
|---|---|---|---|---|
| bronze | `bts_YYYY_MM.parquet` | one BTS record | – | 236,188,991 |
| bronze | GHCNh station-year | one observation | – | 1,193 files |
| silver | `fact_leg` | one scheduled flight leg | `leg_id` = hash(date, carrier, flight no., origin, destination, sched. dep); repeated BTS records kept once | see `data/gold/spark_run.json` |
| silver | `fact_weather_hour` | airport × UTC hour | (`iata`, `hour_utc`) | |
| silver | `dim_airport` | one airport | `iata` | 443 |
| silver | `dim_carrier` | one carrier | `iata` | 22 |
| gold | `fact_cascade` | one root delay + what it causes | `cascade_id` = root `leg_id` | |
| gold | `risk_model_plan`, `risk_model_live` | Spark ML pipelines | – | |
| gold | `expected_schedule` | carrier × flight × origin × weekday | | |
| Atlas | `airport_status`, `nas_events`, `airport_windows`, `flight_risk`, `hub_profile` | live documents | `_id` | |

Definitions (all times converted to UTC with the airport's IANA zone):
- **sched_turn** = this leg's scheduled departure − previous leg's scheduled arrival, same tail.
- **slack** = max(sched_turn − minimum turn time, 0); minimum turn time = 5th percentile of hurried turns, per carrier and year.
- **inherited** = min(departure delay, max(inbound arrival delay − slack, 0)); **own** = departure delay − inherited.
- **root** = a leg with own ≥ 15 min. **AF** (amplification factor) = downstream inherited minutes ÷ root's own delay, capped at each hop.

## 5. How to run

```bash
# 0. environment
uv venv .venv --python 3.13
uv pip install --python .venv/bin/python pyspark airportsdata duckdb 'pandas<3' pyarrow matplotlib pymongo requests streamlit pydeck altair
cp cloud/env.example.sh cloud/env.sh        # GCP project + bucket (no secrets)
cp env.example.sh env.sh                    # then fill in MDB_URI for MongoDB Atlas (env.sh is git-ignored)

# 1. bronze (about 1 hour, resumable)
.venv/bin/python ingest/download_bts.py 1987-10 2026-09 --workers 8
.venv/bin/python ingest/download_bts_1990s.py 1990 1999
.venv/bin/python ingest/bts_schema.py
.venv/bin/python ingest/build_dims.py
for y in $(seq 1987 2026); do .venv/bin/python ingest/download_weather.py $y; done

# 2. silver + gold on Dataproc Serverless
bash cloud/setup.sh && bash cloud/upload.sh
bash cloud/run_batch.sh legs
bash cloud/run_batch.sh weather
bash cloud/run_batch.sh model
bash cloud/status.sh                      # nothing should be left running
gcloud storage rsync -r gs://$BUCKET/gold data/gold   # and silver/fact_leg for the queries

# (or one year locally: .venv/bin/python spark/build_legs.py --master "local[8]" --glob "bts_2025_*.parquet")

# 3. queries and checks
.venv/bin/python queries/run_all.py
.venv/bin/python analysis/build_expected_schedule.py
source env.sh && .venv/bin/python analysis/ask_it_twice.py && .venv/bin/python analysis/load_hub_profile.py

# 4. live
nohup .venv/bin/python stream/faa_poller.py &
source env.sh && nohup .venv/bin/python stream/faa_stream.py --score-every 5 &
source env.sh && .venv/bin/streamlit run app/streamlit_app.py
source env.sh && claude      # .mcp.json starts the MongoDB MCP server (read-only)
```

## 6. Repository

| Path | What |
|---|---|
| `ingest/` | bronze downloads and dims |
| `spark/` | Spark batch jobs (same code local and cloud): `build_legs.py`, `build_weather.py`, `risk_model.py` |
| `stream/` | FAA poller, Structured Streaming job, live scoring, OpenSky snapshot |
| `queries/sql/` | the analysis queries (DuckDB); `queries/run_all.py` saves results to `analysis/queries/` |
| `analysis/` | EDA, checks (ask it twice, MCP checks), Atlas loaders, result JSON |
| `app/` | Streamlit dashboard |
| `cloud/` | GCP setup, upload, serverless submit, status, teardown |
| `final/` | final deck builder, deck, speaker notes, recording script |
| `docs/` | MCP demo transcript, agent log |
| `CLAUDE.md`, `skills.md`, `.claude/skills/` | how the coding agent was instructed and controlled |
| `checkin/` | Week 8 check-in deck |

No keys, passwords or connection strings are in the repo: Atlas comes from `env.sh` (git-ignored) and `.mcp.json` reads it from the environment.
