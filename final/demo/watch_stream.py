"""Show the live lane working: each new FAA poll and each Structured Streaming batch it lands in Atlas.

    source env.sh && .venv/bin/python final/demo/watch_stream.py [seconds]
"""
import datetime as dt
import os
import sys
import time

from pymongo import MongoClient

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 60
db = MongoClient(os.environ["MDB_URI"], serverSelectionTimeoutMS=15000)[os.environ.get("MDB_DB", "delay_cascade")]
B, D, G, Y, R = "\033[1m", "\033[2m", "\033[32m", "\033[33m", "\033[0m"


def state():
    rows = []
    for d in db.airport_status.find({"disrupted": True}).sort("_id", 1):
        for p in d.get("active", []):
            if p.get("airline_relevant"):
                delay = p.get("avg_delay_min") or p.get("max_delay_min")
                rows.append(f"{d['_id']} {p['type']}" + (f" ~{int(delay)} min" if delay else ""))
    return rows


print(f"{B}Live lane:{R} FAA NAS status every 60 s -> bronze NDJSON -> Spark Structured Streaming -> MongoDB Atlas\n", flush=True)
last = db.stream_batches.find_one({"query": "events"}, sort=[("batch_id", -1)])
last_id = last["batch_id"] if last else -1
log = os.path.join(ROOT, "data", "bronze", "faa_poller.log")
seen = os.path.getsize(log) if os.path.exists(log) else 0
print(f"{D}airline-relevant FAA programs now:{R} " + (", ".join(state()) or "none"), flush=True)
end = time.time() + secs
while time.time() < end:
    if os.path.exists(log) and os.path.getsize(log) > seen:
        with open(log) as f:
            f.seek(seen); new = f.read(); seen = f.tell()
        for line in new.strip().splitlines():
            print(f"{Y}poll {R} {line.strip()}  -> data/landing/faa/", flush=True)
    for b in db.stream_batches.find({"query": "events", "batch_id": {"$gt": last_id}}).sort("batch_id", 1):
        last_id = b["batch_id"]
        print(f"{G}batch{R} {b['batch_id']}: {b['rows']} FAA rows (snapshot {b['latest']:%H:%M:%S} UTC) upserted into "
              f"nas_events + airport_status", flush=True)
        print(f"      {D}airline-relevant programs now:{R} " + (", ".join(state()) or "none"), flush=True)
        run = db.scoring_runs.find_one(sort=[("at", -1)])
        if run and dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - run["at"] < dt.timedelta(seconds=90):
            print(f"      {B}rescored{R} {run['flights_considered']} flights in the next 3 h "
                  f"({run['with_live_signal']} with a live FAA signal) -> flight_risk", flush=True)
    time.sleep(2)
