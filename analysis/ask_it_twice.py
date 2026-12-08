"""Ask it twice (three times): mean inherited delay per operated departure, ORD, December 2025.

  1. Spark DataFrame API  (written by spark/build_legs.py -> data/gold/spark_run.json)
  2. DuckDB SQL over the fact_leg Parquet
  3. MQL aggregation in MongoDB Atlas over legs loaded as documents (delay_cascade.legs_ord_2025_12)

    source env.sh && python analysis/ask_it_twice.py
"""
import json, os
import duckdb
from pymongo import MongoClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEG = os.path.join(ROOT, "data/silver/fact_leg/*/*.parquet")
SQL = f"""select leg_id, fl_date::varchar fl_date, carrier, flight_num, tail, origin, dest, crs_dep_utc,
               dep_delay, arr_delay, sched_turn, slack, coalesce(inherited, 0) inherited, own, is_root
          from read_parquet('{LEG}', hive_partitioning=true)
          where origin = 'ORD' and month = '2025-12' and not cancelled"""

duck = duckdb.sql(f"select count(*) n, round(avg(inherited), 4) m from ({SQL})").fetchall()[0]

db = MongoClient(os.environ["MDB_URI"])[os.environ.get("MDB_DB", "delay_cascade")]
docs = duckdb.sql(SQL).df()
docs = [{k: (None if v != v else v) for k, v in r.items()} | {"_id": int(r["leg_id"])} for r in docs.to_dict("records")]
db.legs_ord_2025_12.drop()
db.legs_ord_2025_12.insert_many(docs, ordered=False)
pipeline = [{"$match": {"origin": "ORD"}},
            {"$group": {"_id": None, "n": {"$sum": 1}, "m": {"$avg": "$inherited"}}}]
mql = list(db.legs_ord_2025_12.aggregate(pipeline))[0]

spark = json.load(open(os.path.join(ROOT, "data/gold/spark_run.json")))["ask_twice_spark"]
out = {"question": "mean inherited delay per operated departure, ORD, Dec 2025",
       "spark": spark, "duckdb_sql": {"departures": duck[0], "mean_inherited": duck[1]},
       "atlas_mql": {"departures": mql["n"], "mean_inherited": round(mql["m"], 4), "pipeline": pipeline}}
out["agree"] = len({spark["mean_inherited"], duck[1], round(mql["m"], 4)}) == 1 and \
    len({spark["departures"], duck[0], mql["n"]}) == 1
json.dump(out, open(os.path.join(ROOT, "analysis/ask_it_twice.json"), "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
