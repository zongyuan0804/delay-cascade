"""Spark batch job: BTS legs -> aircraft rotations -> fact_leg and fact_cascade (Parquet).

Same code runs locally and on Dataproc Serverless; only the master and the paths change.
  local:  python spark/build_legs.py --master "local[8]"                     (data/bronze -> data/silver, data/gold)
  cloud:  cloud/run_batch.sh legs   (gs://$BUCKET/bronze -> gs://$BUCKET/silver, gs://$BUCKET/gold)

Medallion layers: bronze = BTS months as downloaded (bts_YYYY_MM.parquet); silver = fact_leg
(one row per scheduled leg, rotation fields added) + dims; gold = fact_cascade (one row per root delay).

Definitions (minutes):
  sched_turn  = this leg's scheduled departure (UTC) - previous leg's scheduled arrival (UTC), same tail
  linked      = same tail, previous leg landed at this leg's origin, previous leg not diverted,
                0 <= sched_turn <= MAX_TURN
  mtt         = minimum turn time, per carrier and year: 5th percentile of actual gate turns when the
                inbound was >= 15 min late (the crew is turning as fast as it can)
  slack       = max(sched_turn - mtt, 0)
  inherited   = min(dep_delay+, max(prev_arr_delay - slack, 0))   if linked, else 0
  own         = dep_delay+ - inherited
  root        = a leg with own >= 15
  cascade     = the root plus the following legs of the same rotation while inherited > 0
                (ends when the delay is absorbed, the rotation ends, or a new root starts)
  contrib     = running minimum of inherited along the cascade, capped at the root's own delay
                (so later legs' new delay is never credited to the root)
  AF          = sum(contrib) / root own delay
"""
import argparse, json, os, time
from pyspark.sql import SparkSession, functions as F, Window as W

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--master", default=None, help="local[8] on a laptop; omit on Dataproc")
ap.add_argument("--bronze", default=os.path.join(ROOT, "data/bronze"))
ap.add_argument("--silver", default=os.path.join(ROOT, "data/silver"))
ap.add_argument("--gold", default=os.path.join(ROOT, "data/gold"))
ap.add_argument("--glob", default="bts_*.parquet", help="e.g. bts_2025_*.parquet for one year")
ap.add_argument("--shuffle", type=int, default=40)
ap.add_argument("--max-turn", type=int, default=360)
a = ap.parse_args()
J = lambda *p: "/".join(x.rstrip("/") for x in p)  # works for local paths and gs://

t0 = time.time()
b = (SparkSession.builder.appName("delay-cascade-legs")
     .config("spark.sql.session.timeZone", "UTC")
     .config("spark.sql.shuffle.partitions", str(a.shuffle)))
if a.master:
    b = b.master(a.master).config("spark.driver.memory", "8g")
spark = b.getOrCreate()
spark.sparkContext.setLogLevel("WARN")

# BTS repeats a few thousand legs (same flight, origin, destination and scheduled time; mostly 1987-89 and 2003):
# keep one per natural key, preferring a usable tail, then an operated leg, then the earliest departure
KEY = ["FlightDate", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Origin", "Dest", "CRSDepTime"]
raw = spark.read.parquet(J(a.bronze, "bts", a.glob))
raw = (raw.withColumn("_k", F.row_number().over(W.partitionBy(*KEY).orderBy(
           F.when(F.trim("Tail_Number").isin("", "UNKNOW", "äNKNOæ", "000000") | F.col("Tail_Number").isNull(), 1).otherwise(0),
           F.col("Cancelled").asc_nulls_last(), F.col("DepTime").asc_nulls_last())))
          .filter("_k = 1").drop("_k"))
apt = spark.read.parquet(J(a.silver, "dim_airport.parquet")).select("iata", "tz")

hhmm = lambda c: (F.col(c).cast("int") / 100).cast("int") * 60 + F.col(c).cast("int") % 100
leg = (raw
       .withColumnRenamed("Reporting_Airline", "carrier")
       # Jan 2001 - Feb 2002 tails arrive with garbled bytes ("N631@@", "-N915D", "N177ä1"); each garbled string is
       # still one aircraft (consecutive legs connect as often as clean tails), so keep any non-placeholder string
       .withColumn("Tail_Number", F.trim("Tail_Number"))
       .withColumn("tail", F.when((F.length("Tail_Number").between(3, 8)) &
                                  ~F.col("Tail_Number").isin("UNKNOW", "äNKNOæ", "000000"), F.col("Tail_Number")))
       .join(F.broadcast(apt.withColumnRenamed("iata", "Origin").withColumnRenamed("tz", "origin_tz")),
             "Origin", "left")
       .withColumn("fl_date", F.to_date("FlightDate"))
       .withColumn("yr", F.year("fl_date"))
       .withColumn("crs_dep_local", F.col("fl_date").cast("timestamp") +
                   F.make_interval(mins=hhmm("CRSDepTime")))
       .withColumn("crs_dep_utc", F.to_utc_timestamp("crs_dep_local", F.col("origin_tz")))
       .withColumn("crs_arr_utc", F.col("crs_dep_utc") + F.make_interval(mins=F.col("CRSElapsedTime").cast("int")))
       .withColumn("dep_utc", F.col("crs_dep_utc") + F.make_interval(mins=F.col("DepDelay").cast("int")))
       .withColumn("arr_utc", F.col("crs_arr_utc") + F.make_interval(mins=F.col("ArrDelay").cast("int")))
       .withColumn("leg_id", F.xxhash64("FlightDate", "carrier", "Flight_Number_Reporting_Airline",
                                        "Origin", "Dest", "CRSDepTime"))
       .withColumn("cancelled", F.col("Cancelled") == 1)
       .withColumn("diverted", F.col("Diverted") == 1)
       .withColumn("dep_delay_pos", F.greatest(F.col("DepDelay"), F.lit(0.0))))

# ---- rotations: operated legs with a valid tail, ordered by scheduled departure (UTC) ----
op = leg.filter(~F.col("cancelled") & F.col("tail").isNotNull() & F.col("crs_dep_utc").isNotNull())
wt = W.partitionBy("tail").orderBy("crs_dep_utc", "leg_id")
op = (op.withColumn("prev_leg_id", F.lag("leg_id").over(wt))
        .withColumn("prev_dest", F.lag("Dest").over(wt))
        .withColumn("prev_diverted", F.lag("diverted").over(wt))
        .withColumn("prev_crs_arr_utc", F.lag("crs_arr_utc").over(wt))
        .withColumn("prev_arr_utc", F.lag("arr_utc").over(wt))
        .withColumn("prev_arr_delay", F.lag("ArrDelay").over(wt))
        .withColumn("sched_turn", (F.unix_timestamp("crs_dep_utc") - F.unix_timestamp("prev_crs_arr_utc")) / 60)
        .withColumn("actual_turn", (F.unix_timestamp("dep_utc") - F.unix_timestamp("prev_arr_utc")) / 60)
        .withColumn("same_station", F.col("prev_dest") == F.col("Origin"))
        .withColumn("linked", F.coalesce(F.col("same_station") & ~F.col("prev_diverted") &
                                         F.col("sched_turn").between(0, a.max_turn), F.lit(False))))

mtt = (op.filter(F.col("linked") & (F.col("prev_arr_delay") >= 15) & (F.col("actual_turn") > 0))
         .groupBy("carrier", "yr").agg(F.percentile_approx("actual_turn", 0.05).alias("mtt"),
                                       F.count("*").alias("mtt_n")))
op = (op.join(F.broadcast(mtt), ["carrier", "yr"], "left")
        .withColumn("slack", F.greatest(F.col("sched_turn") - F.col("mtt"), F.lit(0.0)))
        .withColumn("inherited", F.when(F.col("linked"), F.least(
            F.col("dep_delay_pos"),
            F.greatest(F.coalesce(F.col("prev_arr_delay"), F.lit(0.0)) - F.col("slack"), F.lit(0.0))))
            .otherwise(0.0))
        .withColumn("own", F.col("dep_delay_pos") - F.col("inherited"))
        .withColumn("rot_no", F.sum(F.when(F.col("linked"), 0).otherwise(1)).over(
            wt.rowsBetween(W.unboundedPreceding, 0)))
        .withColumn("rotation_id", F.concat_ws("-", "tail", "rot_no")))

wr = W.partitionBy("rotation_id").orderBy("crs_dep_utc", "leg_id")
op = (op.withColumn("leg_seq", F.row_number().over(wr))
        .withColumn("rot_legs", F.count("*").over(W.partitionBy("rotation_id")))
        .withColumn("legs_after", F.col("rot_legs") - F.col("leg_seq"))
        .withColumn("next_sched_turn", F.lead("sched_turn").over(wr))
        .withColumn("is_root", F.col("own") >= 15)
        .withColumn("cascade_no", F.sum(F.col("is_root").cast("int")).over(wr.rowsBetween(W.unboundedPreceding, 0))))

wc = W.partitionBy("rotation_id", "cascade_no").orderBy("leg_seq")
op = (op.withColumn("brk", F.sum((~F.col("is_root") & (F.col("inherited") <= 0)).cast("int"))
                    .over(wc.rowsBetween(W.unboundedPreceding, 0)))
        .withColumn("downstream", (F.col("cascade_no") > 0) & ~F.col("is_root") & (F.col("brk") == 0))
        .withColumn("root_own", F.first("own").over(wc))
        .withColumn("root_leg_id", F.when(F.col("cascade_no") > 0, F.first("leg_id").over(wc)))
        .withColumn("contrib", F.when(F.col("downstream"), F.least(
            F.min(F.when(F.col("downstream"), F.col("inherited"))).over(wc.rowsBetween(W.unboundedPreceding, 0)),
            F.col("root_own")))))

rot_cols = ["leg_id", "rotation_id", "leg_seq", "rot_legs", "legs_after", "prev_leg_id", "linked",
            "same_station", "sched_turn", "actual_turn", "next_sched_turn", "mtt", "slack", "prev_arr_delay",
            "inherited", "own", "is_root", "root_leg_id", "downstream", "contrib"]
fact_leg = (leg.join(op.select(*rot_cols), "leg_id", "left")
               .select("leg_id", "fl_date", F.date_format("fl_date", "yyyy-MM").alias("month"), "carrier",
                       F.col("Flight_Number_Reporting_Airline").alias("flight_num"), "tail",
                       F.col("Origin").alias("origin"), F.col("Dest").alias("dest"), "origin_tz",
                       "crs_dep_local", F.hour("crs_dep_local").alias("dep_hour_local"),
                       "crs_dep_utc", "crs_arr_utc", "dep_utc", "arr_utc",
                       F.col("DepDelay").alias("dep_delay"), F.col("ArrDelay").alias("arr_delay"),
                       F.col("TaxiOut").alias("taxi_out"), F.col("TaxiIn").alias("taxi_in"),
                       "cancelled", F.col("CancellationCode").alias("cancel_code"), "diverted",
                       F.col("CRSElapsedTime").alias("crs_elapsed"), F.col("Distance").alias("distance"),
                       F.col("CarrierDelay").alias("bts_carrier_delay"), F.col("WeatherDelay").alias("bts_weather_delay"),
                       F.col("NASDelay").alias("bts_nas_delay"), F.col("SecurityDelay").alias("bts_security_delay"),
                       F.col("LateAircraftDelay").alias("bts_late_aircraft_delay"), *rot_cols[1:]))
fact_leg.repartition("month").write.mode("overwrite").partitionBy("month").parquet(J(a.silver, "fact_leg"))
t_leg = time.time() - t0

fl = spark.read.parquet(J(a.silver, "fact_leg"))
cascade = (fl.filter(F.col("root_leg_id").isNotNull())
             .groupBy("root_leg_id")
             .agg(F.max(F.when(F.col("is_root"), F.col("month"))).alias("month"),
                  F.max(F.when(F.col("is_root"), F.col("fl_date"))).alias("fl_date"),
                  F.max(F.when(F.col("is_root"), F.col("carrier"))).alias("carrier"),
                  F.max(F.when(F.col("is_root"), F.col("origin"))).alias("origin"),
                  F.max(F.when(F.col("is_root"), F.col("tail"))).alias("tail"),
                  F.max(F.when(F.col("is_root"), F.col("dep_hour_local"))).alias("root_hour_local"),
                  F.max(F.when(F.col("is_root"), F.col("crs_dep_utc"))).alias("root_dep_utc"),
                  F.max(F.when(F.col("is_root"), F.col("own"))).alias("root_delay"),
                  F.max(F.when(F.col("is_root"), F.col("legs_after"))).alias("legs_after"),
                  F.max(F.when(F.col("is_root"), F.col("next_sched_turn"))).alias("next_turn_buffer"),
                  F.sum(F.col("downstream").cast("int")).alias("n_downstream"),
                  F.coalesce(F.sum("contrib"), F.lit(0.0)).alias("downstream_min"))
             .withColumnRenamed("root_leg_id", "cascade_id")
             .withColumn("af", F.col("downstream_min") / F.col("root_delay")))
cascade.repartition("month").write.mode("overwrite").partitionBy("month").parquet(J(a.gold, "fact_cascade"))

# "Ask it twice", side 1 (Spark DataFrame API): mean inherited delay per operated departure, ORD, Dec 2025
ask = (fl.filter((F.col("origin") == "ORD") & (F.col("month") == "2025-12") & ~F.col("cancelled"))
         .agg(F.count("*").alias("departures"), F.avg(F.coalesce("inherited", F.lit(0.0))).alias("mean_inherited"))
         .first())
stats = dict(
    master=a.master or spark.sparkContext.master, cores=spark.sparkContext.defaultParallelism,
    executors=len(spark.sparkContext._jsc.sc().statusTracker().getExecutorInfos()) - 1,
    input=J(a.bronze, "bts", a.glob), seconds_total=round(time.time() - t0, 1), seconds_fact_leg=round(t_leg, 1),
    legs=fl.count(), distinct_leg_ids=fl.select("leg_id").distinct().count(), operated_with_tail=op.count(), cascades=spark.read.parquet(J(a.gold, "fact_cascade")).count(),
    mtt_by_carrier={r.carrier: r.mtt for r in mtt.filter("yr = 2025").collect()},
    mtt_by_carrier_year={f"{r.carrier}-{r.yr}": r.mtt for r in mtt.collect()},
    ask_twice_spark=dict(departures=ask.departures, mean_inherited=round(ask.mean_inherited, 4)))
stats["seconds_total"] = round(time.time() - t0, 1)
if a.gold.startswith("gs://"):  # no local disk on Dataproc: write the run stats next to the gold tables
    spark.createDataFrame([(json.dumps(stats),)], ["value"]).coalesce(1).write.mode("overwrite").text(J(a.gold, "spark_run"))
else:
    json.dump(stats, open(J(a.gold, "spark_run.json"), "w"), indent=1)
print(json.dumps(stats, indent=1))
spark.stop()
