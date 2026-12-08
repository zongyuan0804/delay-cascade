"""Spark Structured Streaming: FAA NAS Status snapshots -> MongoDB Atlas.

Source : data/landing/faa/*.json (one NDJSON file per poll, written atomically by faa_poller.py)
Query 1: foreachBatch -> nas_events (one doc per distinct program: airport+type+reason, with
         first_seen / last_seen / n_snapshots / max delay)  and  airport_status (one doc per
         airport, the programs active in the latest snapshot; upsert by _id = IATA)
Query 2: 15-minute event-time windows per airport and type, watermark 30 min -> airport_windows
Scoring: every --score-every micro-batches, stream/live_scoring.py rescores the flights expected in the
         next 3 hours against the newest airport_status -> flight_risk
Checkpoints make restarts exactly-once per file.

    source env.sh && python stream/faa_stream.py [--once] [--score-every 5]
"""
import argparse, os, time
os.environ["TZ"] = "UTC"; time.tzset()  # Spark Rows become naive datetimes in the process TZ; keep them UTC for Atlas
from pyspark.sql import SparkSession, functions as F, types as T
from pymongo import MongoClient, UpdateOne

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAND = os.path.join(ROOT, "data", "landing", "faa")
CK = os.path.join(ROOT, "data", "checkpoints")
ap = argparse.ArgumentParser()
ap.add_argument("--once", action="store_true", help="process what has landed, then stop")
ap.add_argument("--score-every", type=int, default=5, help="rescore flight_risk every N batches (0 = never)")
a = ap.parse_args()

db = MongoClient(os.environ["MDB_URI"])[os.environ.get("MDB_DB", "delay_cascade")]

schema = T.StructType([T.StructField(n, t) for n, t in [
    ("snapshot_ts", T.StringType()), ("feed_update_time", T.StringType()), ("feed_section", T.StringType()),
    ("airport", T.StringType()), ("event_type", T.StringType()), ("reason", T.StringType()),
    ("avg_delay_min", T.IntegerType()), ("max_delay_min", T.IntegerType()), ("min_delay_min", T.IntegerType()),
    ("trend", T.StringType()), ("end_time_text", T.StringType()), ("start_text", T.StringType()),
    ("reopen_text", T.StringType()), ("ga_only", T.BooleanType())]])

spark = (SparkSession.builder.master("local[2]").appName("delay-cascade-faa-stream")
         .config("spark.sql.session.timeZone", "UTC").config("spark.sql.shuffle.partitions", "4").getOrCreate())
spark.sparkContext.setLogLevel("WARN")

ev = (spark.readStream.schema(schema).option("maxFilesPerTrigger", 30).json(LAND)
      .withColumn("ts", F.to_timestamp("snapshot_ts"))
      # Not an airline disruption: GA-only notices (poller flag), closures to one aircraft type ("CLSD TO V-22 VTOL"),
      # and routine daily closures such as night curfews ("CLSD DLY 0730-1415"), which schedules already avoid.
      .withColumn("airline_relevant", ~(F.coalesce(F.col("ga_only"), F.lit(False))
                                        | F.coalesce(F.col("reason").rlike(r"CLSD TO |CLSD DLY"), F.lit(False))))
      .withColumn("event_key", F.sha1(F.concat_ws("|", "airport", "event_type", "reason"))))


def to_mongo(batch, batch_id):
    rows = [r.asDict() for r in batch.collect()]
    if not rows:
        return
    ops = []
    for r in rows:
        if r["event_type"] == "NONE":  # heartbeat: the snapshot listed no programs
            continue
        delay = max([d for d in (r["avg_delay_min"], r["max_delay_min"]) if d is not None], default=None)
        detail = {k: r[k] for k in ("avg_delay_min", "max_delay_min", "min_delay_min", "trend",
                                    "end_time_text", "start_text", "reopen_text") if r[k] is not None}
        upd = {"$setOnInsert": {"airport": r["airport"], "type": r["event_type"], "reason": r["reason"],
                                "first_seen": r["ts"]},
               "$max": {"last_seen": r["ts"]},
               "$inc": {"n_snapshots": 1},  # a retried batch can count a snapshot twice; last_seen is exact
               "$set": {"latest": detail, "airline_relevant": r["airline_relevant"]}}  # $set: a rule change reaches old events
        if delay is not None:
            upd["$max"]["max_delay_min"] = delay
        ops.append(UpdateOne({"_id": r["event_key"]}, upd, upsert=True))
    if ops:
        db.nas_events.bulk_write(ops, ordered=False)

    latest = max(r["ts"] for r in rows)  # current state = programs in the newest snapshot of this batch
    by_apt = {}
    for r in rows:
        if r["ts"] == latest and r["airport"] and r["event_type"] != "NONE":
            by_apt.setdefault(r["airport"], []).append(
                {"type": r["event_type"], "reason": r["reason"], "airline_relevant": r["airline_relevant"],
                 **{k: r[k] for k in ("avg_delay_min", "max_delay_min", "min_delay_min", "trend",
                                      "end_time_text", "reopen_text") if r[k] is not None}})
    db.airport_status.update_many({"_id": {"$nin": list(by_apt)}},  # airports no longer listed -> clear
                                  {"$set": {"active": [], "disrupted": False, "updated_at": latest}})
    if by_apt:
        db.airport_status.bulk_write([UpdateOne({"_id": k}, {"$set": {
        "active": v, "disrupted": any(p["airline_relevant"] for p in v), "updated_at": latest}}, upsert=True)
            for k, v in by_apt.items()])
    db.stream_batches.insert_one({"query": "events", "batch_id": batch_id, "rows": len(rows), "latest": latest})
    if a.score_every and batch_id % a.score_every == 0:
        rescore()


def rescore():
    if not os.path.exists(os.path.join(ROOT, "data/gold/risk_model_live")):
        return
    import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from live_scoring import score
    try:
        score(spark, db)
    except Exception as e:  # scoring must never stop the stream
        print("scoring failed:", e, flush=True)


win = (ev.filter("airline_relevant AND airport IS NOT NULL").withWatermark("ts", "30 minutes")
       .groupBy(F.window("ts", "15 minutes"), "airport", "event_type")
       .agg(F.count("*").alias("snapshots"), F.max(F.greatest("avg_delay_min", "max_delay_min")).alias("max_delay_min"),
            F.first("reason").alias("reason")))


def windows_to_mongo(batch, batch_id):
    ops = [UpdateOne({"_id": f"{r.airport}|{r.event_type}|{r.window.start.isoformat()}"},
                     {"$set": {"airport": r.airport, "type": r.event_type, "window_start": r.window.start,
                               "window_end": r.window.end, "snapshots": r.snapshots,
                               "max_delay_min": r.max_delay_min, "reason": r.reason}}, upsert=True)
           for r in batch.collect()]
    if ops:
        db.airport_windows.bulk_write(ops, ordered=False)


trig = {"availableNow": True} if a.once else {"processingTime": "60 seconds"}
q1 = (ev.writeStream.foreachBatch(to_mongo).option("checkpointLocation", os.path.join(CK, "events"))
      .trigger(**trig).start())
q2 = (win.writeStream.outputMode("update").foreachBatch(windows_to_mongo)
      .option("checkpointLocation", os.path.join(CK, "windows")).trigger(**trig).start())
if a.once:
    q1.awaitTermination(); q2.awaitTermination()
    if a.score_every:
        rescore()  # score against the final state, not the last batch that hit the every-N rule
    print({c: db[c].count_documents({}) for c in ("nas_events", "airport_status", "airport_windows", "stream_batches")})
else:
    spark.streams.awaitAnyTermination()
