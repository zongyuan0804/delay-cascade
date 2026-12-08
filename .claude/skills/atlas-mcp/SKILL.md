---
name: atlas-mcp
description: Answer questions about live airport disruption and flight risk through the MongoDB MCP server, read-only, and check each answer.
---
# Atlas through the MongoDB MCP server

Setup: `.mcp.json.example` shows the server entry; the connection string comes from the environment
(`MDB_MCP_CONNECTION_STRING`), never from a file in the repo. Start the server with `--readOnly`.

Database `delay_cascade`:
| Collection | One document = | Key fields |
|---|---|---|
| `airport_status` | one airport, current state | `_id` (IATA), `active[]`, `disrupted`, `updated_at` |
| `nas_events` | one FAA program (GDP, ground stop, closure, delay) | `type`, `airport`, `first_seen`, `last_seen`, `airline_relevant` |
| `airport_windows` | airport x event type x 15-minute window | `airport`, `type`, `window_start`, `n` |
| `flight_risk` | one scheduled flight today | `carrier`, `flight_num`, `origin`, `dep_local`, `p_inherit`, `drivers[]` |
| `hub_profile` | one airport, history summary | `_id` (IATA), `af`, `median_turn`, `buffer_roi` |

How to answer:
1. Use `find` / `aggregate` only; never write.
2. Say which collection and filter you used, so the answer can be re-run.
3. For anything numeric, give the MQL pipeline so `analysis/mcp_checks.py` can replay it.
4. If the data is stale (`updated_at` older than 10 minutes), say so.
