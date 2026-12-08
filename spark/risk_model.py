"""Spark MLlib: will this leg inherit >= 15 minutes of delay from its inbound aircraft?

Unit: one linked leg (silver fact_leg row with a previous leg on the same aircraft).
Label: inherited >= 15.
Two models, two audiences:
  plan  - schedule features plus the hour's weather at the origin (observed here; a forecast would stand in ahead of time):
          slack, scheduled turn, local hour, month, weekday, leg number in the day, carrier, hub, origin weather
  live  - plan features + the inbound leg's departure delay, known once the inbound takes off
          (for operations control; live, the FAA program delay at the inbound's origin stands in for it)
Each model: logistic regression (interpretable) and gradient-boosted trees (accuracy).
Baselines: score = -slack (plan) and score = inbound departure delay - slack (live).
Time split: train on [--start, --split), test on [--split, end]; no random split, so no future leaks into training.

  local test: python spark/risk_model.py --master "local[8]" --start 2025-01-01 --split 2025-10-01
  cloud:      cloud/run_batch.sh model      (train 2022-2024, test 2025-2026)
"""
import argparse, json, os, time
from pyspark.sql import SparkSession, functions as F, Window
from pyspark.ml import Pipeline
from pyspark.ml.feature import StringIndexer, OneHotEncoder, VectorAssembler
from pyspark.ml.classification import LogisticRegression, GBTClassifier
from pyspark.ml.evaluation import BinaryClassificationEvaluator
from pyspark.ml.functions import vector_to_array

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--master", default=None)
ap.add_argument("--silver", default=os.path.join(ROOT, "data/silver"))
ap.add_argument("--gold", default=os.path.join(ROOT, "data/gold"))
ap.add_argument("--start", default="2022-01-01")
ap.add_argument("--split", default="2025-01-01")
ap.add_argument("--train-frac", type=float, default=0.25, help="sample of the training years for speed")
ap.add_argument("--gbt-iter", type=int, default=40)
a = ap.parse_args()
J = lambda *p: "/".join(x.rstrip("/") for x in p)

t0 = time.time()
b = (SparkSession.builder.appName("delay-cascade-risk-model")
     .config("spark.sql.session.timeZone", "UTC").config("spark.sql.shuffle.partitions", "200"))
spark = (b.master(a.master).config("spark.driver.memory", "8g") if a.master else b).getOrCreate()
spark.sparkContext.setLogLevel("WARN")

fl = spark.read.parquet(J(a.silver, "fact_leg")).filter(F.col("fl_date") >= a.start)
hubs = [r.iata for r in spark.read.parquet(J(a.silver, "dim_airport.parquet")).filter("weather_set").collect()]
wx = (spark.read.parquet(J(a.silver, "fact_weather_hour"))
      .select(F.col("iata").alias("origin"), F.col("hour_utc").alias("dep_hour_utc"), "wx_class"))

prev = fl.select(F.col("leg_id").alias("prev_leg_id"), F.col("dep_delay").alias("prev_dep_delay"))
d = (fl.filter("linked and not cancelled and dep_delay is not null")
       .join(prev, "prev_leg_id", "left")
       .withColumn("dep_hour_utc", F.date_trunc("hour", "crs_dep_utc"))
       .join(wx, ["origin", "dep_hour_utc"], "left")
       .select("fl_date", "carrier", "origin", "sched_turn", "slack", "leg_seq", "dep_hour_local",
               F.month("fl_date").alias("month"), F.dayofweek("fl_date").alias("weekday"),
               F.when(F.col("origin").isin(hubs), F.col("origin")).otherwise("other").alias("hub"),
               F.coalesce("wx_class", F.lit("unknown (not a hub)")).alias("wx"),
               F.greatest(F.coalesce("prev_dep_delay", F.lit(0.0)), F.lit(0.0)).alias("inbound_dep_delay"),
               (F.col("inherited") >= 15).cast("double").alias("label"))
       .withColumn("leg_seq", F.least("leg_seq", F.lit(8)).cast("double")))

train = d.filter(F.col("fl_date") < a.split).sample(False, a.train_frac, seed=7).cache()
test = d.filter(F.col("fl_date") >= a.split).cache()
n_train, n_test = train.count(), test.count()
pos_train = train.agg(F.avg("label")).first()[0]

cats = ["carrier", "hub", "wx"]
idx = [StringIndexer(inputCol=c, outputCol=c + "_i", handleInvalid="keep") for c in cats]
ohe = OneHotEncoder(inputCols=[c + "_i" for c in cats], outputCols=[c + "_v" for c in cats], handleInvalid="keep")
plan_num = ["slack", "sched_turn", "dep_hour_local", "month", "weekday", "leg_seq"]
live_num = plan_num + ["inbound_dep_delay"]
auc = BinaryClassificationEvaluator(labelCol="label", rawPredictionCol="score", metricName="areaUnderROC")
pr = BinaryClassificationEvaluator(labelCol="label", rawPredictionCol="score", metricName="areaUnderPR")


def evaluate(pred):
    pred = pred.withColumn("score", vector_to_array("probability")[1])
    return dict(auc=round(auc.evaluate(pred), 4), auc_pr=round(pr.evaluate(pred), 4)), pred


metrics, models = {}, {}
for name, num in (("plan", plan_num), ("live", live_num)):
    va_lr = VectorAssembler(inputCols=num + [c + "_v" for c in cats], outputCol="features", handleInvalid="keep")
    va_gb = VectorAssembler(inputCols=num + [c + "_i" for c in cats], outputCol="features", handleInvalid="keep")
    lr = Pipeline(stages=idx + [ohe, va_lr, LogisticRegression(maxIter=50, regParam=0.001)]).fit(train)
    gbt = Pipeline(stages=idx + [va_gb, GBTClassifier(maxIter=a.gbt_iter, maxDepth=6, maxBins=64, seed=7)]).fit(train)
    m_lr, _ = evaluate(lr.transform(test))
    m_gb, pred = evaluate(gbt.transform(test))
    base_score = (-F.col("slack")) if name == "plan" else (F.col("inbound_dep_delay") - F.col("slack"))
    m_base = dict(auc=round(auc.evaluate(test.withColumn("score", base_score.cast("double"))), 4))
    # calibration / usefulness: actual inherit rate by predicted-risk decile (GBT)
    dec = (pred.withColumn("decile", F.ntile(10).over(Window.orderBy("score")))
               .groupBy("decile").agg(F.avg("score").alias("mean_pred"), F.avg("label").alias("actual"),
                                      F.count("*").alias("n")).orderBy("decile").collect())
    fi = gbt.stages[-1].featureImportances.toArray()
    feat = num + cats
    metrics[name] = dict(
        logistic=m_lr, gbt=m_gb, baseline=m_base,
        gbt_feature_importance=sorted(({"feature": f, "importance": round(float(v), 4)} for f, v in zip(feat, fi)),
                                      key=lambda r: -r["importance"]),
        lr_coef_numeric={f: round(float(c), 5) for f, c in zip(num, lr.stages[-1].coefficients.toArray()[:len(num)])},
        deciles=[dict(decile=r.decile, mean_pred=round(r.mean_pred, 4), actual=round(r.actual, 4), n=r.n) for r in dec])
    models[name] = gbt
    gbt.write().overwrite().save(J(a.gold, f"risk_model_{name}"))

out = dict(start=a.start, split=a.split, train_rows=n_train, test_rows=n_test, train_frac=a.train_frac,
           positive_rate_train=round(pos_train, 4), hubs=len(hubs), seconds=round(time.time() - t0, 1),
           master=a.master or spark.sparkContext.master, **metrics)
if a.gold.startswith("gs://"):
    spark.createDataFrame([(json.dumps(out),)], ["value"]).coalesce(1).write.mode("overwrite").text(J(a.gold, "model_metrics"))
else:
    json.dump(out, open(J(a.gold, "model_metrics.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k not in ("plan", "live")}, indent=1))
for k in ("plan", "live"):
    print(k, "LR", out[k]["logistic"], "GBT", out[k]["gbt"], "baseline", out[k]["baseline"])
spark.stop()
