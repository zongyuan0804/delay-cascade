"""Summarize what the live FAA stream has collected so far -> analysis/live_stats.json (read by the deck).

    source env.sh && python analysis/live_stats.py
"""
import glob, json, os
from pymongo import MongoClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db = MongoClient(os.environ["MDB_URI"])[os.environ.get("MDB_DB", "delay_cascade")]
snaps = sorted(glob.glob(os.path.join(ROOT, "data/landing/faa/*.json")))
ev = list(db.nas_events.find({}, {"_id": 0}))
types = {}
for e in ev:
    k = e["type"] + ("" if e.get("airline_relevant", True) else " (not airline-relevant)")
    types[k] = types.get(k, 0) + 1
relevant = [e for e in ev if e.get("airline_relevant", True)]
top = sorted(relevant, key=lambda e: (e.get("max_delay_min") or 0, e.get("n_snapshots", 0)), reverse=True)[:6]
sample = db.airport_status.find_one({"disrupted": True}, {"_id": 1, "active": 1, "disrupted": 1, "updated_at": 1}) \
    or db.airport_status.find_one({}, {"_id": 1, "active": 1, "disrupted": 1, "updated_at": 1})
out = dict(
    first_snapshot=os.path.basename(snaps[0])[:-5] if snaps else None,
    last_snapshot=os.path.basename(snaps[-1])[:-5] if snaps else None,
    snapshots=len(snaps), batches=db.stream_batches.count_documents({}),
    distinct_events=len(ev), airline_relevant_events=len(relevant), ga_only_events=len(ev) - len(relevant),
    events_by_type=types, airports_seen=len({e["airport"] for e in ev}),
    windows=db.airport_windows.count_documents({}),
    top_events=[{k: e.get(k) for k in ("airport", "type", "reason", "max_delay_min", "n_snapshots")} for e in top],
    sample_status=sample, atlas_storage_mb=round(db.command("dbstats")["storageSize"] / 1e6, 2))
json.dump(out, open(os.path.join(ROOT, "analysis/live_stats.json"), "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
