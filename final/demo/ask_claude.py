"""Ask Claude a question that it answers through the MongoDB MCP server (read-only), showing each tool call.

    source env.sh && .venv/bin/python final/demo/ask_claude.py "Which airports have FAA programs right now?"

Runs `claude -p` with only the project's .mcp.json server and only its tools allowed, streams the events,
and prints the MQL each tool call ran, then the answer. Used for the recorded demo.
"""
import json
import os
import subprocess
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
q = " ".join(sys.argv[1:]) or "Which airports have airline-relevant FAA programs right now?"
DB = os.environ.get("MDB_DB", "delay_cascade")
prompt = (f"{q}\n\nUse the MongoDB MCP server (connectionId 'preconfigured', database '{DB}'). Collections: "
          "airport_status (one doc per airport: active FAA programs, disrupted flag, updated_at UTC), "
          "flight_risk (flights in the next 3 hours: p_inherit, drivers, dep_local), hub_profile (per-hub AF, "
          "median_turn, buffer_roi). Only programs with airline_relevant=true count. Answer directly in at most 6 short lines; never end with a question or an offer. If nothing matches, say so and give the closest useful answer (for example the highest-risk flights overall).")
env = dict(os.environ)
env.setdefault("npm_config_cache", os.path.join(ROOT, "data", ".npm-cache"))  # ~/.npm may hold root-owned files
cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
       "--mcp-config", os.path.join(ROOT, ".mcp.json"), "--strict-mcp-config",
       "--allowedTools", "mcp__mongodb", "--model", os.environ.get("DEMO_MODEL", "sonnet")]

B, D, G, R = "\033[1m", "\033[2m", "\033[32m", "\033[0m"
print(f"{B}You:{R} {q}\n", flush=True)
p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env, cwd=ROOT)
answer = None
for line in p.stdout:
    try:
        ev = json.loads(line)
    except json.JSONDecodeError:
        continue
    if ev.get("type") == "assistant":
        for c in ev["message"].get("content", []):
            if c.get("type") == "tool_use" and c["name"].startswith("mcp__mongodb__"):
                a = c.get("input", {})
                what = a.get("pipeline") or {k: a[k] for k in ("filter", "sort", "limit") if a.get(k)}
                print(f"{G}→ MongoDB MCP · {c['name'].split('__')[-1]}{R} {a.get('collection', '')}", flush=True)
                if what:
                    print(D + textwrap.shorten(json.dumps(what), 150) + R, flush=True)
    elif ev.get("type") == "result":
        answer = ev.get("result")
p.wait()
print(f"\n{B}Claude:{R}\n{answer or '(no answer: check that Atlas is reachable and MDB_URI is set)'}", flush=True)
