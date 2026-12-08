"""Live flight risk: expected schedule + current FAA programs + the trained risk model -> Atlas flight_risk.

For every flight expected to leave in the next few hours (gold/expected_schedule.parquet, today's weekday,
in each origin's local time), estimate how late its inbound aircraft will be from what the FAA reports
right now, then score P(this flight inherits >= 15 min) with the live GBT model (gold/risk_model_live).

Estimated inbound delay (minutes) = the largest of:
  - a ground delay program (GDP) at the origin: its average delay   (arrivals into the origin are held upstream)
  - a ground stop at the origin: 45                                  (FAA gives no minutes for stops)
  - an arrival delay at the origin: mid-point of min and max
  - a departure delay at the inbound's airport: mid-point of min and max
  - an airline-relevant closure at either airport: 60
Origin weather class comes from the FAA reason text (thunderstorms, snow/ice, low ceilings, wind).

Runs inside faa_stream.py's foreachBatch every few minutes, or alone:
    source env.sh && python stream/live_scoring.py [--hours 3]
"""
import datetime as dt, os, re
from zoneinfo import ZoneInfo
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD = os.path.join(ROOT, "data", "gold")
_cache = {}


def _wx_from_reason(text):
    t = (text or "").upper()
    if re.search(r"\bTHUNDER|\bTSTMS?\b|\bTS\b", t): return "thunderstorm"
    if re.search(r"\bSNOW|\bICE\b|\bICING\b|\bDEICING\b|\bFREEZ", t): return "snow/ice"
    if re.search(r"\bCEILINGS?\b|\bVISIB|\bFOG\b|\bLOW CIG", t): return "low ceiling/vis (IFR)"
    if re.search(r"\bWINDS?\b", t): return "strong gusts"
    return None


def _program_delay(p, side):
    """Minutes a program implies for an inbound aircraft. side = 'origin' or 'inbound'."""
    if not p.get("airline_relevant", True):
        return 0, None
    typ = p["type"]
    mid = lambda: ((p.get("min_delay_min") or 0) + (p.get("max_delay_min") or 0)) / 2
    if side == "origin":
        if typ == "GDP": return p.get("avg_delay_min") or p.get("max_delay_min") or 30, "ground delay program"
        if typ == "GROUND_STOP": return 45, "ground stop"
        if typ == "ARRIVAL_DELAY": return mid(), "arrival delays"
    if side == "inbound" and typ == "DEPARTURE_DELAY": return mid(), "departure delays"
    if typ == "CLOSURE": return 60, "closure"
    return 0, None


def score(spark, db, hours=3, now=None, top=300):
    from pyspark.ml import PipelineModel
    from pyspark.ml.functions import vector_to_array
    if "model" not in _cache:
        _cache["model"] = PipelineModel.load(os.path.join(GOLD, "risk_model_live"))
        _cache["sched"] = pd.read_parquet(os.path.join(GOLD, "expected_schedule.parquet"))
        _cache["hubs"] = set(pd.read_parquet(os.path.join(ROOT, "data/silver/dim_airport.parquet"))
                             .query("weather_set").iata)
    sched, hubs = _cache["sched"], _cache["hubs"]
    now = now or dt.datetime.now(dt.timezone.utc)

    # flights leaving in the next `hours`, each in its origin's local time
    rows = []
    for tz, g in sched.groupby("origin_tz"):
        loc = now.astimezone(ZoneInfo(tz))
        end = loc + dt.timedelta(hours=hours)
        # a window past local midnight takes the rest of today, then the start of tomorrow (its own weekday and month)
        for day, lo, hi in ((loc, loc.strftime("%H:%M"), end.strftime("%H:%M") if end.date() == loc.date() else "24:00"),
                            (end, "00:00", end.strftime("%H:%M") if end.date() != loc.date() else "00:00")):
            # schedule weekday is DuckDB style (Sunday = 0); the model was trained on Spark style (Sunday = 1)
            d = g[(g.weekday == day.isoweekday() % 7) & (g.dep_hhmm >= lo) & (g.dep_hhmm < hi)]
            if len(d):
                rows.append(d.assign(spark_weekday=(day.isoweekday() % 7) + 1, month=day.month))
    f = pd.concat(rows) if rows else sched.head(0)
    if f.empty:
        return 0

    status = {d["_id"]: d.get("active", []) for d in db.airport_status.find({}, {"active": 1})}
    est, drivers, wx = [], [], []
    for r in f.itertuples():
        best, why = 0.0, []
        for p in status.get(r.origin, []):
            m, label = _program_delay(p, "origin")
            if label and m: why.append(f"{label} at {r.origin} (~{int(m)} min)"); best = max(best, m)
        for p in status.get(r.inbound_from, []) if r.inbound_from else []:
            m, label = _program_delay(p, "inbound")
            if label and m: why.append(f"{label} at {r.inbound_from}, where the aircraft comes from (~{int(m)} min)"); best = max(best, m)
        # the model only saw weather classes at the weather hubs; elsewhere it was always "unknown (not a hub)"
        w = next((x for p in status.get(r.origin, []) if p.get("airline_relevant", True)
                  for x in [_wx_from_reason(p.get("reason"))] if x), None) if r.origin in hubs else None
        if r.slack is not None and r.slack < 15: why.append(f"tight turn: {int(r.slack)} min of slack")
        est.append(best); drivers.append(why)
        wx.append(w or ("no significant weather" if r.origin in hubs else "unknown (not a hub)"))
    f = f.assign(inbound_dep_delay=est, drivers=drivers, wx=wx,
                 hub=[o if o in hubs else "other" for o in f.origin],
                 dep_hour_local=[int(h[:2]) for h in f.dep_hhmm],
                 leg_seq=f.leg_seq.clip(upper=8).astype(float))
    cols = ["carrier", "hub", "wx", "slack", "sched_turn", "dep_hour_local", "month", "leg_seq", "inbound_dep_delay"]
    sdf = spark.createDataFrame(f[cols + ["spark_weekday"]].rename(columns={"spark_weekday": "weekday"})
                                .astype({"slack": float, "sched_turn": float, "dep_hour_local": int, "month": int, "weekday": int}))
    p = [r.p for r in _cache["model"].transform(sdf).select(vector_to_array("probability")[1].alias("p")).collect()]
    f = f.assign(p_inherit=p).sort_values("p_inherit", ascending=False)

    docs = [dict(_id=f"{r.carrier}{r.flight_num}-{r.origin}", carrier=r.carrier, flight_num=int(r.flight_num),
                 origin=r.origin, dest=r.dest, dep_local=r.dep_hhmm, inbound_from=r.inbound_from,
                 slack_min=float(r.slack), est_inbound_delay_min=float(r.inbound_dep_delay),
                 origin_weather=r.wx, p_inherit=round(float(r.p_inherit), 3), drivers=r.drivers, scored_at=now)
            for r in f.head(top).itertuples()]
    db.flight_risk.delete_many({})
    if docs:
        db.flight_risk.insert_many(docs)
    db.scoring_runs.insert_one(dict(at=now, flights_considered=len(f), stored=len(docs),
                                    with_live_signal=int((f.inbound_dep_delay > 0).sum()),
                                    p_over_50=int((f.p_inherit > 0.5).sum())))
    return len(f)


if __name__ == "__main__":
    import argparse
    from pymongo import MongoClient
    from pyspark.sql import SparkSession
    ap = argparse.ArgumentParser(); ap.add_argument("--hours", type=float, default=3); a = ap.parse_args()
    spark = SparkSession.builder.master("local[2]").appName("live-scoring").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    db = MongoClient(os.environ["MDB_URI"])[os.environ.get("MDB_DB", "delay_cascade")]
    n = score(spark, db, hours=a.hours)
    print("scored", n, "flights;", db.flight_risk.count_documents({}), "stored;",
          db.flight_risk.count_documents({"p_inherit": {"$gt": 0.5}}), "over 50%")
    for d in db.flight_risk.find().sort("p_inherit", -1).limit(8):
        print(d["_id"], d["dep_local"], d["p_inherit"], d["drivers"])
    spark.stop()
