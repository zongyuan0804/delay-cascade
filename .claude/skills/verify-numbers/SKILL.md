---
name: verify-numbers
description: Check a number before it goes into the slides, README or recording. Covers the BTS cross-check and "ask it twice" across Spark, DuckDB and MQL.
---
# Verify numbers

1. **Source.** Every number must be read from a pipeline JSON (`analysis/results.json`, `analysis/queries/*.json`,
   `analysis/ask_it_twice.json`, `data/gold/spark_run.json`, `data/gold/model_metrics.json`). If it is not in one, add it to the script that computes it.
2. **Against the source.** Inherited delay is never computed from BTS's `LateAircraftDelay`, so that field is the
   independent check: correlation, minutes ratio and yes/no agreement (`results.json > check_vs_bts`). Report all three, by year as well.
3. **Ask it twice.** The ORD Dec 2025 mean inherited delay must match to 4 decimals in Spark (`spark_run.json`),
   DuckDB SQL and Atlas MQL (`analysis/ask_it_twice.py`). If one differs, find out why before publishing anything.
4. **Local vs cloud.** The cloud full-history run must reproduce the local 2025-only value for the same slice.
5. **Rounding.** Slides round for speech ("about 230 million"); the JSON keeps full precision. Never round in the JSON.
6. **AI answers.** Every answer Claude gives over the MongoDB MCP server is re-run as an MQL query
   (`analysis/mcp_checks.py`) and the two are shown side by side.
