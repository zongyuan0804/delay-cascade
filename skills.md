# How I used Claude on this project

I built this project with Claude Code (Claude Opus) as a coding agent. I set the goals, made the design calls,
and approved every step that cost money or changed scope. Claude wrote most of the code under the
instructions below, and I checked the numbers. I am responsible for every line, query and number in the repo.

## The controls

| File | What it controls |
|---|---|
| `CLAUDE.md` | Repo-wide rules the agent reads at the start of every session: layers, secrets, cloud cost, "numbers only from JSON", same code local and cloud, no commits without asking |
| `.claude/skills/run-pipeline/SKILL.md` | The stage order and the check to make after each stage |
| `.claude/skills/cloud-cost-guard/SKILL.md` | Serverless batches only, a 2-hour cap on every batch, ask before submit, `cloud/status.sh` after; billing is off-limits (written after a Dataproc cluster I forgot ran for 12 days in October) |
| `.claude/skills/verify-numbers/SKILL.md` | Every published number: from a pipeline JSON, checked against BTS's own cause field, "ask it twice" across Spark, DuckDB and MQL, local vs cloud |
| `.claude/skills/atlas-mcp/SKILL.md` | How Claude answers live questions through the MongoDB MCP server: read-only, name the collection and filter, give the MQL so it can be replayed |
| `.claude/skills/build-deck/SKILL.md` | Rebuilding the slides from JSON and checking every page visually |
| `.mcp.json` | The MongoDB MCP server, started `--readOnly`, connection string from the environment |

## How a typical step went

1. I described the goal and the constraint (for example: "run all of 1987–2026 on the cluster, but nothing may stay running").
2. Claude proposed a plan. I approved it or changed it. The check-in plan, the download plan (month by month,
   27 of 110 columns, instead of full files) and the final plan were each approved before any work started.
3. Claude ran the step and reported counts and one sanity number.
4. Where a result could be wrong, the check came from a different path: BTS's late-aircraft field for inherited
   delay, a second engine for the key number, the 2025-only local run for the cloud run.

## Where the agent got it wrong, and how the controls caught it

| What happened | Caught by |
|---|---|
| Claimed BTS data ended in Dec 2025; the real cause was non-zero-padded month URLs | re-checking against the server listing |
| ISD weather silently ended in Aug 2025 | row counts per month after the weather job |
| Mongo timestamps stored in local time as if UTC | comparing Atlas `updated_at` with the snapshot file names |
| BTS PREZIP has no 1990–1999 files (404s looked like rate limiting) | listing the folder instead of retrying |
| Old months typed all-empty columns as `null`, which breaks Spark reads | a schema comparison across all 468 files (`ingest/bts_schema.py`) |
| A Python UDF in the model launched the wrong interpreter | local test run before the cloud run; replaced with `vector_to_array` |

## AI inside the product

Claude is also a component: over the MongoDB MCP server it answers live questions ("which flights in the next
three hours are most likely to inherit a delay, and why?"). Each answer is replayed as MQL by
`analysis/mcp_checks.py`; the transcript and the check are in `docs/mcp_demo.md`.
