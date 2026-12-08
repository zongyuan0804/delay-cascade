"""Run every query in queries/sql with DuckDB over the silver/gold Parquet, save results + timings.

    python queries/run_all.py            # all
    python queries/run_all.py q4 q7      # some

Output: analysis/queries/<name>.csv and .json (rows, seconds), analysis/queries/_summary.json.
Performance: the views read Parquet with hive partitioning, so a filter on `month` prunes files;
DuckDB reads only the columns a query touches. Timings are recorded for every query.
"""
import glob, json, os, sys, time
import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda p: os.path.join(ROOT, p)
OUT = P("analysis/queries"); os.makedirs(OUT, exist_ok=True)

con = duckdb.connect()
con.sql("set threads = 8")
con.sql(f"create view leg as select * from read_parquet('{P('data/silver/fact_leg/*/*.parquet')}', hive_partitioning=true)")
con.sql(f"create view cas as select * from read_parquet('{P('data/gold/fact_cascade/*/*.parquet')}', hive_partitioning=true)")
con.sql(f"create view wx  as select * from read_parquet('{P('data/silver/fact_weather_hour/**/*.parquet')}', hive_partitioning=true, union_by_name=true)")
con.sql(f"create view apt as select * from '{P('data/silver/dim_airport.parquet')}'")
con.sql(f"create view car as select * from '{P('data/silver/dim_carrier.parquet')}'")

want = sys.argv[1:]
summary = json.load(open(os.path.join(OUT, "_summary.json"))) if os.path.exists(os.path.join(OUT, "_summary.json")) else {}
for f in sorted(glob.glob(P("queries/sql/*.sql"))):
    name = os.path.basename(f)[:-4]
    if want and not any(name.startswith(w) for w in want):
        continue
    sql = open(f).read()
    t0 = time.time()
    df = con.sql(sql).df()
    sec = round(time.time() - t0, 2)
    df.to_csv(os.path.join(OUT, name + ".csv"), index=False)
    json.dump(dict(query=name, seconds=sec, rows=len(df), result=json.loads(df.to_json(orient="records", date_format="iso"))),
              open(os.path.join(OUT, name + ".json"), "w"), indent=1, default=str)
    summary[name] = dict(seconds=sec, rows=len(df), title=sql.splitlines()[0].lstrip("- "))
    print(f"--- {name}  ({sec}s, {len(df)} rows)\n{df.head(12).to_string(index=False)}\n", flush=True)
json.dump(summary, open(os.path.join(OUT, "_summary.json"), "w"), indent=1)
