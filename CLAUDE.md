# Delay Cascade: instructions for Claude Code

How one late aircraft ripples through the U.S. flight network. ADSP 32030 final project (Zongyuan Li).
Read `README.md` for the problem and architecture; this file is how an agent must work in the repo.

## Layout and layers (medallion)
- `data/bronze/`: sources as downloaded, never edited by hand (BTS months, GHCNh station-years, FAA XML/NDJSON, OpenSky JSON).
- `data/silver/`: cleaned, conformed tables: `fact_leg`, `fact_weather_hour`, `dim_airport`, `dim_carrier`.
- `data/gold/`: answers: `fact_cascade`, model scores and aggregates.
- The same three prefixes exist in `gs://$BUCKET/` for cloud runs. Atlas holds only live state.
- `data/` is git-ignored. Never commit data, and never delete bronze.

## Rules
1. **Secrets.** Atlas credentials come only from `env.sh` (git-ignored). Never print, echo, log or commit a connection
   string, password or token. Before any commit, run `git diff --cached | grep -iE "mongodb\+srv|password|token|secret"`.
2. **Cloud cost.** Follow `.claude/skills/cloud-cost-guard`. Use Dataproc Serverless batches only (no clusters, no VMs).
   Ask the user before every submit, and run `cloud/status.sh` after each one. Never touch billing settings.
3. **Numbers.** Every number in a slide, README or script comes from a JSON file the pipeline writes
   (`analysis/*.json`, `data/gold/spark_run.json`). Never type a number by hand. Follow `.claude/skills/verify-numbers`.
4. **Same code, local and cloud.** Spark jobs take `--master` and path arguments; don't fork a cloud copy.
5. **Small steps, checked.** After each pipeline stage, print row counts and one sanity number before moving on.
6. Do not commit or push unless the user asks.

## Skills in this repo
| Skill | Use it when |
|---|---|
| `run-pipeline` | running any stage, local or cloud, in order |
| `cloud-cost-guard` | anything that creates GCP resources or costs money |
| `verify-numbers` | before a number goes into a slide, README or the recording |
| `atlas-mcp` | answering questions through the MongoDB MCP server |
| `build-deck` | rebuilding the slides and the PDF |
