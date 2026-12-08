# Delay Cascade

How one late aircraft ripples through the U.S. flight network, and which flights it will hit next.
Zongyuan (Mike) Li · Final project · Week 8 check-in deck: `checkin/Week8_Checkin_Delay_Cascade.pdf` (+ `.pptx`).

## Layout

| Path | What it does |
|---|---|
| `ingest/download_bts.py` | BTS on-time PREZIP, month by month, 27 of 110 columns → `data/raw/bts/*.parquet` (zip deleted) |
| `ingest/build_dims.py` | `dim_airport` (IATA ↔ ICAO ↔ IANA tz ↔ weather station, top-30 weather set), `dim_carrier` (IATA ↔ ICAO) |
| `ingest/download_weather.py` | NOAA GHCNh Parquet for the airport stations only (ISD was frozen in Aug 2025) |
| `spark/build_legs.py` | **Spark batch**: rotations by tail + UTC, slack, inherited vs own delay, cascades → `fact_leg`, `fact_cascade` |
| `spark/build_weather.py` | **Spark batch**: observations → `fact_weather_hour` (airport × UTC hour) |
| `stream/faa_poller.py` | FAA NAS status every 60 s → atomic NDJSON in `data/landing/faa/` |
| `stream/faa_stream.py` | **Spark Structured Streaming** → Atlas `airport_status`, `nas_events`, `airport_windows` |
| `stream/opensky_snapshot.py` | one ADS-B snapshot; measures the ICAO-callsign → BTS flight join |
| `analysis/eda.py` | **DuckDB**: EDA, checks vs BTS, results → `analysis/results.json`, `figures/` |
| `analysis/ask_it_twice.py` | same number in Spark, DuckDB SQL and **Atlas MQL** |
| `checkin/rebuild.sh` | refresh live stats → rebuild deck → export PDF (Keynote) |

## Run (2025)

```bash
uv venv .venv --python 3.13 && uv pip install --python .venv/bin/python pyspark airportsdata duckdb 'pandas<3' pyarrow matplotlib pymongo requests
.venv/bin/python ingest/download_bts.py 2025 1 12
.venv/bin/python ingest/build_dims.py
.venv/bin/python ingest/download_weather.py 2025
.venv/bin/python spark/build_legs.py --master "local[8]"
.venv/bin/python spark/build_weather.py
.venv/bin/python analysis/eda.py
source env.sh && .venv/bin/python analysis/ask_it_twice.py
```

Live (background): `nohup .venv/bin/python stream/faa_poller.py &` and `source env.sh && nohup .venv/bin/python stream/faa_stream.py &`.
`env.sh` (git-ignored) reuses the Atlas credentials from Assignment 4; database `delay_cascade`.
