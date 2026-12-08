"""Gold: the expected schedule for live scoring.

BTS publishes about three months late, so there is no BTS row for a flight leaving tonight.
Airline schedules repeat by weekday, so the latest four weeks of silver fact_leg give each
(carrier, flight number, origin, weekday) its usual departure time and its usual place in the
aircraft's day: leg number, scheduled turn, slack, and where the inbound aircraft comes from.

    python analysis/build_expected_schedule.py      -> data/gold/expected_schedule.parquet
"""
import json, os
import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda p: os.path.join(ROOT, p)
con = duckdb.connect()
con.sql(f"create view leg as select * from read_parquet('{P('data/silver/fact_leg/*/*.parquet')}', hive_partitioning=true)")
last = con.sql("select max(fl_date) from leg where not cancelled").fetchall()[0][0]
con.sql(f"""
create table sched as
with recent as (
  select l.*, p.origin as inbound_from, dayofweek(l.fl_date) as weekday,
         strftime(l.crs_dep_local, '%H:%M') as dep_hhmm
  from leg l left join leg p on p.leg_id = l.prev_leg_id
  where l.fl_date > date '{last}' - interval 28 day and not l.cancelled and l.linked),
agg as (
  select carrier, flight_num, origin, dest, weekday, dep_hhmm, origin_tz, inbound_from,
         count(*) as n_weeks, median(leg_seq) leg_seq, median(sched_turn) sched_turn, median(slack) slack
  from recent group by carrier, flight_num, origin, dest, weekday, dep_hhmm, origin_tz, inbound_from),
ranked as (
  select *, row_number() over (partition by carrier, flight_num, origin, weekday order by n_weeks desc) as rk from agg)
select * exclude (rk) from ranked where rk = 1 and n_weeks >= 2
""")
con.sql(f"copy sched to '{P('data/gold/expected_schedule.parquet')}' (format parquet)")
n = con.sql("select count(*), count(distinct origin), count(distinct carrier) from sched").fetchall()[0]
info = dict(source_through=str(last), flights_per_week=n[0], airports=n[1], carriers=n[2])
json.dump(info, open(P("data/gold/expected_schedule.json"), "w"), indent=1)
print(info)
