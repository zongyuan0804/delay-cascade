"""Spark batch job: NOAA GHCNh observations (airport stations only) -> fact_weather_hour (Parquet).

Grain: one row per airport (IATA) per UTC hour. Worst condition within the hour
(routine METAR + SPECIs): min visibility / ceiling, max wind / gust, any thunderstorm, snow,
freezing precipitation, fog. IFR = ceiling < 1,000 ft or visibility < 3 sm.

bronze/ghcnh/{year}/*.parquet (30 hub stations, 1987-2026) -> silver/fact_weather_hour (partitioned by year).
  local:  python spark/build_weather.py --master "local[8]"
  cloud:  cloud/run_batch.sh weather
"""
import argparse, os
from pyspark.sql import SparkSession, functions as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--master", default=None)
ap.add_argument("--bronze", default=os.path.join(ROOT, "data/bronze"))
ap.add_argument("--silver", default=os.path.join(ROOT, "data/silver"))
ap.add_argument("--years", default="*", help="glob over year folders, e.g. 2025")
a = ap.parse_args()
J = lambda *p: "/".join(x.rstrip("/") for x in p)

b = SparkSession.builder.appName("delay-cascade-weather").config("spark.sql.session.timeZone", "UTC")
spark = (b.master(a.master) if a.master else b).getOrCreate()
spark.sparkContext.setLogLevel("WARN")

apt = (spark.read.parquet(J(a.silver, "dim_airport.parquet"))
       .filter("isd_station is not null")
       .select("iata", F.concat(F.lit("USW000"), F.substring("isd_station", -5, 5)).alias("STATION")))

cols = ["STATION", "DATE", "visibility", "ceiling_height", "wind_speed", "wind_gust", "precipitation",
        "temperature", "pres_wx_MW1", "pres_wx_MW2", "pres_wx_AU1", "pres_wx_AU2", "pres_wx_AW1", "REM"]
obs = spark.read.parquet(J(a.bronze, "ghcnh", a.years, "*.parquet")).select(*cols)

# present-weather text: METAR body (before RMK) + the coded present-weather fields
metar = F.regexp_extract("REM", r"(?:METAR|SPECI) \w{4} (.*?)(?: RMK|$)", 1)
wx = F.concat_ws(" ", metar, "pres_wx_MW1", "pres_wx_MW2", "pres_wx_AU1", "pres_wx_AU2", "pres_wx_AW1")
obs = (obs.join(F.broadcast(apt), "STATION")
       .withColumn("hour_utc", F.date_trunc("hour", F.to_timestamp("DATE")))
       .withColumn("vis_km", F.col("visibility").cast("double"))
       .withColumn("ceil_m", F.col("ceiling_height").cast("double"))
       .withColumn("wx", wx)
       .withColumn("ts", wx.rlike(r"(^|[\s+\-]|VC)TS"))
       .withColumn("sn", wx.rlike(r"(^|[\s+\-]|SH|BL)SN"))
       .withColumn("fz", wx.rlike(r"FZ(RA|DZ)"))
       .withColumn("fg", wx.rlike(r"(^|\s)FG")))

hour = (obs.groupBy("iata", "hour_utc")
        .agg(F.count("*").alias("n_obs"), F.min("vis_km").alias("vis_km"), F.min("ceil_m").alias("ceil_m"),
             F.max("wind_speed").alias("wind_ms"), F.max("wind_gust").alias("gust_ms"),
             F.max("precipitation").alias("precip_mm"), F.avg("temperature").alias("temp_c"),
             *[F.max(F.col(c).cast("int")).cast("boolean").alias(c) for c in ("ts", "sn", "fz", "fg")])
        .withColumn("ifr", (F.col("ceil_m") < 305) | (F.col("vis_km") < 4.828))
        .withColumn("wx_class", F.when(F.col("ts"), "thunderstorm").when(F.col("sn") | F.col("fz"), "snow/ice")
                    .when(F.col("ifr"), "low ceiling/vis (IFR)").when(F.col("gust_ms") >= 15.4, "strong gusts")
                    .otherwise("no significant weather"))
        .withColumn("year", F.year("hour_utc")))
hour.repartition("year").write.mode("overwrite").partitionBy("year").parquet(J(a.silver, "fact_weather_hour"))
w = spark.read.parquet(J(a.silver, "fact_weather_hour"))
print("airports", w.select("iata").distinct().count(), "hours", w.count())
w.groupBy("wx_class").count().orderBy("count", ascending=False).show(truncate=False)
spark.stop()
