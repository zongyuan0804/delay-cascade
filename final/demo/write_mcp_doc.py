"""Write docs/mcp_demo.md from the recorded Claude + MCP terminal capture (final/demo_clips/claude_mcp_cast.json).

    .venv/bin/python final/demo/write_mcp_doc.py
"""
import datetime as dt
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cast = json.load(open(os.path.join(ROOT, "final", "demo_clips", "claude_mcp_cast.json")))
ansi = re.compile(r"\x1b\[[0-9;]*m")

blocks, cur = [], None
for e in cast:
    if e["type"] == "cmd":
        cur = {"cmd": e["cmd"] if "cmd" in e else e.get("text", ""), "out": []}
        blocks.append(cur)
    elif cur is not None:
        cur["out"].append(ansi.sub("", e.get("text", "")))

CAST = os.path.join(ROOT, "final", "demo_clips", "claude_mcp_cast.json")
when = dt.datetime.fromtimestamp(os.path.getmtime(CAST), dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
md = [
    "# Claude over the MongoDB MCP server: recorded transcript",
    "",
    f"Captured by `final/demo/record_demo.py` (clip 4 of the demo), recorded {when}. The MongoDB MCP server runs "
    "read-only (`.mcp.json`, connection string from the environment). `final/demo/ask_claude.py` runs `claude -p` "
    "with only the `mcp__mongodb` tools allowed and prints each tool call before the answer. "
    "`analysis/mcp_checks.py` then replays the questions as plain MQL with pymongo, so the answer can be checked "
    "against the database directly (results in `analysis/mcp_checks.json`).",
    "",
    "Live data changes every minute; this is what the feed showed at that time.",
    "",
]
for b in blocks:
    md += [f"## `{b['cmd']}`", "", "```text", *b["out"], "```", ""]
md += [
    "## How the check works",
    "",
    "- The tool calls above are the queries Claude actually sent through MCP (find / aggregate on `airport_status`, "
    "`nas_events`, `flight_risk`, `hub_profile`).",
    "- `mcp_checks.py` asks the same questions without the model. Flights tied on `p_inherit` can come back in a "
    "different order; the set of top scores and the hub ranking must match.",
    "",
]
os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
open(os.path.join(ROOT, "docs", "mcp_demo.md"), "w").write("\n".join(md))
print("wrote docs/mcp_demo.md")
