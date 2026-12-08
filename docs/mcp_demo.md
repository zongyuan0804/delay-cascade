# Claude over the MongoDB MCP server: recorded transcript

Captured by `final/demo/record_demo.py` (clip 4 of the demo), recorded 2026-12-08 17:03 UTC. The MongoDB MCP server runs read-only (`.mcp.json`, connection string from the environment). `final/demo/ask_claude.py` runs `claude -p` with only the `mcp__mongodb` tools allowed and prints each tool call before the answer. `analysis/mcp_checks.py` then replays the questions as plain MQL with pymongo, so the answer can be checked against the database directly (results in `analysis/mcp_checks.json`).

Live data changes every minute; this is what the feed showed at that time.

## `python final/demo/ask_claude.py "Which airports have airline-relevant FAA programs right now, and which of their flights in the next 3 hours have the highest risk?"`

```text
You: Which airports have airline-relevant FAA programs right now, and which of their flights in the next 3 hours have the highest risk?

→ MongoDB MCP · find airport_status
{"filter": {"active.airline_relevant": true}, "limit": 50}
→ MongoDB MCP · find flight_risk
{"filter": {"origin": {"$in": ["PHX", "TEB", "SEA"]}}, "sort": {"p_inherit": -1}, "limit": 8}

Claude:
**Airports with airline-relevant programs now:** PHX (departure delay, VOL:multi-taxi, increasing), TEB (ground stop, airspace volume), SEA (departure delay, low ceilings, increasing). Data fresh (`updated_at` 17:02:22Z, within 10 min).

**Highest-risk flights among them (next 3h, by p_inherit):**
1. MQ4117 SEA→PHX, dep 11:22 — p=0.588 (inbound aircraft from PHX ~23min late, only 4min slack)
2. WN1133 PHX→OAK, dep 10:55 — p=0.10 (inbound from SEA ~23min late, 17min slack)
3. DL2419 PHX→SEA, dep 12:11 — p=0.08

TEB has no scored flights in `flight_risk` for the next 3 hours.

MQL used: `find(airport_status, {"active.airline_relevant": true})`; `find(flight_risk, {origin: {$in:["PHX","TEB","SEA"]}}, sort={p_inherit:-1}, limit=8)`.
```

## `python analysis/mcp_checks.py   # replay the questions as MQL`

```text
1. Which airports have airline-relevant FAA programs right now?
   {'_id': 'PHX', 'programs': ['DEPARTURE_DELAY'], 'updated_at': datetime.datetime(2026, 12, 8, 17, 2, 22)}
   {'_id': 'SEA', 'programs': ['DEPARTURE_DELAY'], 'updated_at': datetime.datetime(2026, 12, 8, 17, 2, 22)}
   {'_id': 'TEB', 'programs': ['GROUND_STOP'], 'updated_at': datetime.datetime(2026, 12, 8, 17, 2, 22)}
2. Which 5 flights in the next 3 hours are most likely to inherit a delay, and why?
   {'_id': 'OO6428-SFO', 'dep_local': '10:22', 'p_inherit': 0.626, 'drivers': ['departure delays at PHX, where the aircraft comes from (~23 min)', 'tight turn: 7 min of slack']}
   {'_id': 'MQ4117-SEA', 'dep_local': '11:22', 'p_inherit': 0.588, 'drivers': ['departure delays at PHX, where the aircraft comes from (~23 min)', 'tight turn: 4 min of slack']}
   {'_id': 'MQ3893-BFL', 'dep_local': '09:18', 'p_inherit': 0.486, 'drivers': ['departure delays at PHX, where the aircraft comes from (~23 min)', 'tight turn: 4 min of slack']}
   {'_id': 'MQ4220-BUR', 'dep_local': '10:01', 'p_inherit': 0.486, 'drivers': ['departure delays at PHX, where the aircraft comes from (~23 min)', 'tight turn: 4 min of slack']}
   {'_id': 'MQ4030-SBA', 'dep_local': '09:45', 'p_inherit': 0.486, 'drivers': ['departure delays at PHX, where the aircraft comes from (~23 min)', 'tight turn: 6 min of slack']}
3. Which hub gains most from 10 more minutes on short turns?
   {'_id': 'SAN', 'af': 0.1696, 'median_turn': 51.0, 'buffer_roi': 0.2078}
   {'_id': 'FLL', 'af': 0.116, 'median_turn': 65.0, 'buffer_roi': 0.1989}
   {'_id': 'AUS', 'af': 0.158, 'median_turn': 49.0, 'buffer_roi': 0.1939}
   {'_id': 'EWR', 'af': 0.0997, 'median_turn': 69.0, 'buffer_roi': 0.1885}
   {'_id': 'IAH', 'af': 0.1144, 'median_turn': 70.0, 'buffer_roi': 0.186}
4. Disrupted hubs now vs their history
   {'_id': 'PHX', 'programs': ['DEPARTURE_DELAY'], 'af': 0.2098, 'median_turn': 58.0}
   {'_id': 'SEA', 'programs': ['DEPARTURE_DELAY'], 'af': 0.1867, 'median_turn': 65.0}
```

## How the check works

- The tool calls above are the queries Claude actually sent through MCP (find / aggregate on `airport_status`, `nas_events`, `flight_risk`, `hub_profile`).
- `mcp_checks.py` asks the same questions without the model. Flights tied on `p_inherit` can come back in a different order; the set of top scores and the hub ranking must match.
