"""DuckDB over the silver/gold Parquet: EDA, checks and first results -> analysis/results.json + figures/*.png"""
import json, os
import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *p: os.path.join(ROOT, *p)
con = duckdb.connect()
con.sql(f"create view leg as select * from read_parquet('{P('data/silver/fact_leg/*/*.parquet')}', hive_partitioning=true)")
con.sql(f"create view cas as select * from read_parquet('{P('data/gold/fact_cascade/*/*.parquet')}', hive_partitioning=true)")
con.sql(f"create view wx as select * from '{P('data/silver/fact_weather_hour/**/*.parquet')}'")
con.sql(f"create view apt as select * from '{P('data/silver/dim_airport.parquet')}'")
one = lambda s: con.sql(s).df().iloc[0].to_dict()
df = lambda s: con.sql(s).df()
R = {}

# ---------------- shape & quality ----------------
R["shape"] = one("""select count(*) legs, sum((not cancelled)::int) operated, sum(cancelled::int) cancelled,
    sum(diverted::int) diverted, count(distinct carrier) carriers, count(distinct origin) airports,
    count(distinct tail) tails, count(distinct rotation_id) rotations,
    sum((tail is null)::int) no_tail, sum((tail is null and not cancelled)::int) no_tail_operated,
    sum(linked::int) linked, sum((same_station = false)::int) station_mismatch,
    sum((linked = false and same_station and sched_turn > 360)::int) long_sit_breaks,
    sum((sched_turn < 0)::int) overlapping_legs,
    max(dep_delay) max_dep_delay, sum((dep_delay >= 600)::int) dep_delay_10h_plus,
    sum((dep_delay < 0)::int) / count(dep_delay) early_share,
    median(dep_delay) median_dep_delay, quantile_cont(dep_delay, 0.95) p95_dep_delay,
    median(sched_turn) filter (where linked) median_sched_turn,
    median(actual_turn) filter (where linked) median_actual_turn,
    avg((sched_turn - mtt < 15)::int) filter (where linked) share_turns_under_15_slack,
    avg(rot_legs) filter (where leg_seq = 1) avg_legs_per_rotation
    from leg""")
R["causes"] = one("""select sum(bts_carrier_delay) carrier, sum(bts_weather_delay) weather, sum(bts_nas_delay) nas,
    sum(bts_security_delay) security, sum(bts_late_aircraft_delay) late_aircraft from leg""")
tot = sum(R["causes"].values())
R["cause_share"] = {k: v / tot for k, v in R["causes"].items()}

# ---------------- checks ----------------
R["check_vs_bts"] = one("""select count(*) n, corr(inherited, bts_late_aircraft_delay) corr,
    sum(inherited) / sum(bts_late_aircraft_delay) minutes_ratio,
    avg(((inherited > 0) = (bts_late_aircraft_delay > 0))::int) flag_agreement
    from leg where arr_delay >= 15 and not cancelled and not diverted and linked""")
val = df("""select floor(bts_late_aircraft_delay / 15) * 15 b, avg(inherited) computed, count(*) n
    from leg where arr_delay >= 15 and not cancelled and not diverted and linked and bts_late_aircraft_delay < 180
    group by 1 order by 1""")
R["ask_twice_duckdb"] = one("""select count(*) departures, round(avg(coalesce(inherited, 0)), 4) mean_inherited
    from leg where origin = 'ORD' and month = '2025-12' and not cancelled""")
R["ask_twice_spark"] = json.load(open(P("data/gold/spark_run.json")))["ask_twice_spark"]

# ---------------- results ----------------
R["af_overall"] = one("""select count(*) cascades, sum(downstream_min) / sum(root_delay) af,
    avg((n_downstream > 0)::int) share_propagating, sum(downstream_min) downstream_min, sum(root_delay) root_min,
    avg((legs_after = 0)::int) share_last_leg from cas""")
buf = df("""select case when next_turn_buffer < 45 then '<45' when next_turn_buffer < 60 then '45–60'
      when next_turn_buffer < 90 then '60–90' when next_turn_buffer < 120 then '90–120' else '120+' end b,
      min(next_turn_buffer) o, count(*) n, sum(downstream_min) / sum(root_delay) af,
      avg((n_downstream > 0)::int) p_prop
    from cas where legs_after > 0 and next_turn_buffer is not null group by 1 order by o""")
hour = df("""select root_hour_local h, count(*) n, sum(downstream_min) / sum(root_delay) af, avg(legs_after) legs_after
    from cas group by 1 having count(*) > 2000 order by 1""")
hubs = df("""select c.origin, count(*) n, sum(downstream_min) / sum(root_delay) af,
      median(l.next_sched_turn) med_buffer
    from cas c join leg l on l.leg_id = c.cascade_id
    where c.origin in (select iata from apt where weather_set) and c.legs_after > 0
    group by 1 order by af desc""")
carriers = df("""select carrier, count(*) n, sum(downstream_min) / sum(root_delay) af from cas
    where legs_after > 0 group by 1 having count(*) > 5000 order by af desc""")
R["buffer"], R["hour"] = buf.to_dict("records"), hour.to_dict("records")
R["hubs"], R["carriers"] = hubs.to_dict("records"), carriers.to_dict("records")

# weather at the origin hour of each departure, 30 hubs
wxr = df("""select w.wx_class, count(*) departures, avg((l.own >= 15)::int) root_rate,
      avg(l.own) mean_own, sum(c.downstream_min) / nullif(sum(c.root_delay), 0) af
    from leg l join wx w on w.iata = l.origin and w.hour_utc = date_trunc('hour', l.crs_dep_utc)
    left join cas c on c.cascade_id = l.leg_id
    where not l.cancelled and l.tail is not null group by 1 order by root_rate desc""")
R["weather"] = wxr.to_dict("records")
R["weather_coverage"] = one("""select count(*) filter (where w.iata is not null) / count(*) matched_share
    from leg l left join wx w on w.iata = l.origin and w.hour_utc = date_trunc('hour', l.crs_dep_utc)
    where l.origin in (select iata from apt where weather_set) and not l.cancelled""")
R["dims"] = json.load(open(P("data/silver/dims_summary.json")))
R["bts_manifest"] = json.load(open(P("data/bronze/bts/manifest.json")))
R["spark_run"] = json.load(open(P("data/gold/spark_run.json")))
json.dump(R, open(P("analysis/results.json"), "w"), indent=1, default=float)

# ---------------- figures ----------------
BLUE, ORANGE, INK, INK2, GRID = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#e6e5e1"
plt.rcParams.update({"font.family": "Helvetica", "font.size": 13, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "figure.dpi": 200, "savefig.bbox": "tight", "savefig.facecolor": "white"})
os.makedirs(P("figures"), exist_ok=True)


def bars(ax, x, y, fmt, colors=None):
    b = ax.bar(x, y, width=0.62, color=colors or BLUE, edgecolor="white", linewidth=2)
    for r, v in zip(b, y):
        ax.text(r.get_x() + r.get_width() / 2, v, fmt(v), ha="center", va="bottom", fontsize=12, color=INK)
    ax.grid(axis="x", visible=False)


# 1 AF by buffer
fig, ax = plt.subplots(figsize=(7.2, 4.2))
bars(ax, buf.b, buf.af, lambda v: f"{v:.2f}")
ax.set_xlabel("Scheduled ground time before the next leg (minutes)")
ax.set_ylabel("Downstream minutes per\nminute of initial delay (AF)")
fig.savefig(P("figures/af_by_buffer.png")); plt.close(fig)

# 2 AF by hour of the root delay
fig, ax = plt.subplots(figsize=(7.2, 4.2))
ax.plot(hour.h, hour.af, color=BLUE, linewidth=2, marker="o", markersize=7, markeredgecolor="white", markeredgewidth=1.5)
pk = hour.loc[hour.af.idxmax()]
ax.annotate(f"peak {pk.af:.2f} at {int(pk.h)}:00", (pk.h, pk.af), xytext=(8, 8), textcoords="offset points", color=INK, fontsize=12)
ax.set_xticks(range(5, 24, 2)); ax.set_xlim(4.5, 23.5); ax.set_ylim(0, None)
ax.set_xlabel("Local hour the delay started"); ax.set_ylabel("AF")
fig.savefig(P("figures/af_by_hour.png")); plt.close(fig)

# 3 hubs (horizontal, sorted), top-3 emphasized
h = hubs.sort_values("af")
fig, ax = plt.subplots(figsize=(5.0, 6.4))
cols = [ORANGE if r >= len(h) - 3 else BLUE for r in range(len(h))]
ax.barh(h.origin, h.af, height=0.66, color=cols, edgecolor="white", linewidth=1.5)
for y, (v, m) in enumerate(zip(h.af, h.med_buffer)):
    ax.text(v + 0.004, y, f"{v:.2f}", va="center", fontsize=11.5, color=INK)
ax.grid(axis="y", visible=False); ax.set_xlabel("AF (delays with at least one more leg)")
ax.tick_params(axis="y", labelsize=12); ax.set_xlim(0, 0.6)
fig.savefig(P("figures/af_by_hub.png")); plt.close(fig)

# 4 validation: computed inherited vs BTS-reported late-aircraft minutes
fig, ax = plt.subplots(figsize=(6.4, 4.6))
ax.plot([0, 180], [0, 180], color=INK2, linewidth=1, linestyle="--")
ax.text(150, 162, "y = x", color=INK2, fontsize=11)
ax.plot(val.b + 7.5, val.computed, color=BLUE, linewidth=2, marker="o", markersize=7, markeredgecolor="white", markeredgewidth=1.5)
ax.set_xlabel("BTS-reported late-aircraft delay (min, 15-min bins)")
ax.set_ylabel("Our computed inherited delay (mean, min)")
ax.set_xlim(0, 195); ax.set_ylim(0, 195)
fig.savefig(P("figures/check_vs_bts.png")); plt.close(fig)

# 5 weather: root rate and AF by origin weather (two panels, own axes)
w = wxr.sort_values("root_rate", ascending=False)
lab = [s.replace("low ceiling/vis (IFR)", "IFR (low\nceiling/vis)").replace("no significant weather", "no sig.\nweather")
       .replace("strong gusts", "strong\ngusts").replace("snow/ice", "snow /\nice").replace("thunderstorm", "thunder-\nstorm") for s in w.wx_class]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2))
bars(a1, lab, w.root_rate * 100, lambda v: f"{v:.0f}%")
a1.set_title("Departures that start a delay (own ≥ 15 min)", fontsize=13, color=INK, loc="left")
bars(a2, lab, w.af, lambda v: f"{v:.2f}")
a2.set_title("AF of those delays", fontsize=13, color=INK, loc="left")
for a in (a1, a2):
    a.tick_params(axis="x", labelsize=11)
fig.savefig(P("figures/weather.png")); plt.close(fig)

# 6 EDA distributions
dd = df("""select least(greatest(dep_delay, -30), 240) d from leg where dep_delay is not null using sample 400000""")
tt = df("""select least(sched_turn, 360) t from leg where linked using sample 400000""")
fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.0))
a1.hist(dd.d, bins=54, color=BLUE, edgecolor="white", linewidth=0.6, log=True)
a1.set_title("Departure delay (min, capped at 240)", fontsize=13, color=INK, loc="left"); a1.set_ylabel("legs (log scale, 400k sample)")
a2.hist(tt.t, bins=72, color=BLUE, edgecolor="white", linewidth=0.6)
a2.set_title("Scheduled ground time between legs (min)", fontsize=13, color=INK, loc="left")
fig.savefig(P("figures/eda_distributions.png")); plt.close(fig)

# 7 delay-cause share
cs = sorted(R["cause_share"].items(), key=lambda kv: kv[1])
names = {"late_aircraft": "Late-arriving aircraft", "carrier": "Carrier", "nas": "National Airspace System",
         "weather": "Extreme weather", "security": "Security"}
fig, ax = plt.subplots(figsize=(6.6, 3.4))
ax.barh([names[k] for k, _ in cs], [v * 100 for _, v in cs], height=0.6,
        color=[ORANGE if k == "late_aircraft" else BLUE for k, _ in cs], edgecolor="white", linewidth=1.5)
for y, (_, v) in enumerate(cs):
    ax.text(v * 100 + 0.6, y, f"{v * 100:.1f}%", va="center", fontsize=12, color=INK)
ax.grid(axis="y", visible=False); ax.set_xlabel("Share of 2025 delay minutes (BTS cause fields)"); ax.set_xlim(0, 48)
fig.savefig(P("figures/cause_share.png")); plt.close(fig)

print(json.dumps({k: R[k] for k in ("shape", "check_vs_bts", "ask_twice_duckdb", "af_overall", "weather_coverage")}, indent=1, default=float))
print(buf.to_string()); print(hour.to_string()); print(hubs.to_string()); print(carriers.to_string()); print(wxr.to_string())
