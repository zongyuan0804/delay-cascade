# Claude over the MongoDB MCP server: recorded transcript

Captured by `final/demo/record_demo.py` (clip 4 of the demo), recorded 2026-12-08 21:02 UTC. The MongoDB MCP server runs read-only (`.mcp.json`, connection string from the environment). `final/demo/ask_claude.py` runs `claude -p` with only the `mcp__mongodb` tools allowed and prints each tool call before the answer. `analysis/mcp_checks.py` then replays the questions as plain MQL with pymongo, so the answer can be checked against the database directly (results in `analysis/mcp_checks.json`).

Live data changes every minute; this is what the feed showed at that time.

## `python final/demo/ask_claude.py "Which airports have airline-relevant FAA programs right now, and which flights in the next 3 hours are most likely to inherit a delay because of them?"`

```text
You: Which airports have airline-relevant FAA programs right now, and which flights in the next 3 hours are most likely to inherit a delay because of them?

→ MongoDB MCP · find airport_status
{"filter": {"disrupted": true}, "limit": 50}
→ MongoDB MCP · find flight_risk
{"limit": 3}
→ MongoDB MCP · find flight_risk
{"filter": {"inbound_from": "SEA"}, "sort": {"p_inherit": -1}, "limit": 5}
→ MongoDB MCP · find hub_profile
{"filter": {"_id": "SEA"}}

Claude:
**FAA programs (airport_status, `disrupted:true`, airline_relevant programs only):** Only **SEA** currently has one — DEPARTURE_DELAY, reason "WX:Low Ceilings," 16–30 min, trend increasing (updated 2026-12-08 21:01 UTC).

**Highest-risk next-3h flights tied to it** (flight_risk, `inbound_from:"SEA"`, sorted by p_inherit desc): WN1362 LGB→PHX dep 15:35, p=0.184 (7-min turn); OO3015 ACV←SEA dep 15:19, p=0.162 (14-min turn); OO3307 IDA←SEA dep 15:57, p=0.161.

**Why SEA is fragile** (hub_profile, `_id:"SEA"`): AF 0.185, median turn 65 min, buffer_roi 0.128 — short turns there convert delay into inherited delay efficiently.

Both sources timestamped ~21:01–21:02 UTC today, so this is current, not stale.
```

## `python analysis/mcp_checks.py   # replay the questions as MQL`

```text
1. Which airports have airline-relevant FAA programs right now?
   {'_id': 'SEA', 'programs': ['DEPARTURE_DELAY'], 'updated_at': datetime.datetime(2026, 12, 8, 21, 1, 27)}
2. Which 5 flights in the next 3 hours are most likely to inherit a delay, and why?
   {'_id': 'WN1362-LGB', 'dep_local': '15:35', 'p_inherit': 0.184, 'drivers': ['departure delays at SEA, where the aircraft comes from (~23 min)', 'tight turn: 7 min of slack']}
   {'_id': 'OO3015-ACV', 'dep_local': '15:19', 'p_inherit': 0.162, 'drivers': ['departure delays at SEA, where the aircraft comes from (~23 min)', 'tight turn: 14 min of slack']}
   {'_id': 'OO3307-IDA', 'dep_local': '15:57', 'p_inherit': 0.161, 'drivers': ['departure delays at SEA, where the aircraft comes from (~23 min)', 'tight turn: 14 min of slack']}
   {'_id': 'OO3115-MFR', 'dep_local': '13:34', 'p_inherit': 0.159, 'drivers': ['departure delays at SEA, where the aircraft comes from (~23 min)', 'tight turn: 14 min of slack']}
   {'_id': 'DL2880-LAS', 'dep_local': '15:37', 'p_inherit': 0.144, 'drivers': ['departure delays at SEA, where the aircraft comes from (~23 min)', 'tight turn: 13 min of slack']}
3. Which hub gains most from 10 more minutes on short turns?
   {'_id': 'SAN', 'af': 0.1689, 'median_turn': 51.0, 'buffer_roi': 0.2078}
   {'_id': 'FLL', 'af': 0.1159, 'median_turn': 65.0, 'buffer_roi': 0.1989}
   {'_id': 'AUS', 'af': 0.158, 'median_turn': 49.0, 'buffer_roi': 0.1939}
   {'_id': 'EWR', 'af': 0.0997, 'median_turn': 69.0, 'buffer_roi': 0.1885}
   {'_id': 'IAH', 'af': 0.1145, 'median_turn': 70.0, 'buffer_roi': 0.186}
4. Disrupted hubs now vs their history
   {'_id': 'SEA', 'programs': ['DEPARTURE_DELAY'], 'af': 0.1853, 'median_turn': 65.0}
```

## How the check works

- The tool calls above are the queries Claude actually sent through MCP (find / aggregate on `airport_status`, `nas_events`, `flight_risk`, `hub_profile`).
- `mcp_checks.py` asks the same questions without the model. Flights tied on `p_inherit` can come back in a different order; the set of top scores and the hub ranking must match.
