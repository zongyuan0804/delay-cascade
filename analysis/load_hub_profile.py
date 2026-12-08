"""Gold -> Atlas: one small document per hub with its history, so live questions can be compared with history
(via the MongoDB MCP server or a $lookup from airport_status).

    source env.sh && python analysis/load_hub_profile.py
"""
import json, os
import duckdb
from pymongo import MongoClient, ReplaceOne

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda p: os.path.join(ROOT, p)
con = duckdb.connect()
con.sql(f"create view leg as select * from read_parquet('{P('data/silver/fact_leg/*/*.parquet')}', hive_partitioning=true)")
con.sql(f"create view cas as select * from read_parquet('{P('data/gold/fact_cascade/*/*.parquet')}', hive_partitioning=true)")
con.sql(f"create view apt as select * from '{P('data/silver/dim_airport.parquet')}'")
rows = con.sql("""
with c as (select origin, count(*) cascades, sum(downstream_min) / sum(root_delay) af,
                  sum(case when next_turn_buffer is not null then downstream_min end) /
                  sum(case when next_turn_buffer is not null then root_delay end) af_not_last_leg
           from cas where fl_date >= date '2025-01-01' and fl_date < date '2026-01-01' group by 1),
t as (select origin, median(sched_turn) median_turn, avg((slack < 15)::int) share_slack_under_15,
             sum(inherited) inherited_min,
             sum(inherited - least(greatest(dep_delay, 0), greatest(coalesce(prev_arr_delay, 0) - greatest(sched_turn + 10 - mtt, 0), 0)))
               filter (where sched_turn < 60) saved_min,
             count(*) filter (where sched_turn < 60) short_turns
      from leg where linked and not cancelled and fl_date >= date '2025-01-01' and fl_date < date '2026-01-01' group by 1),
y as (select origin, sum(downstream_min) / sum(root_delay) af_2005 from cas
      where fl_date >= date '2005-01-01' and fl_date < date '2006-01-01' group by 1)
select a.iata, a.name, a.lat, a.lon, a.tz, c.cascades, c.af, c.af_not_last_leg, y.af_2005,
       t.median_turn, t.share_slack_under_15, t.short_turns,
       t.saved_min / (t.short_turns * 10.0) as buffer_roi
from apt a join c on c.origin = a.iata join t on t.origin = a.iata left join y on y.origin = a.iata
where a.weather_set order by af desc
""").df()
docs = [{"_id": r.iata, **{k: (None if v != v else (round(v, 4) if isinstance(v, float) else v))
                            for k, v in r._asdict().items() if k not in ("Index", "iata")},
         "period": "2025", "buffer_roi_note": "inherited minutes removed per minute of buffer added to turns under 60 min"}
        for r in rows.itertuples()]
json.dump(docs, open(P("analysis/hub_profile.json"), "w"), indent=1, default=str)
db = MongoClient(os.environ["MDB_URI"])[os.environ.get("MDB_DB", "delay_cascade")]
db.hub_profile.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])
print(len(docs), "hub profiles;", rows[["iata", "af", "median_turn", "buffer_roi"]].head(8).to_string(index=False))
