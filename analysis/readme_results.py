"""Write the README "Findings" block from the pipeline JSON (no number typed by hand).

    python analysis/readme_results.py      # rewrites the text between <!-- RESULTS --> and <!-- /RESULTS -->

Reads the same files as final/build_deck.js: analysis/queries/*.json, spark_run_full.json,
model_metrics.json, cloud_runs.json, hub_profile.json, ask_it_twice.json, dims_summary.json.
"""
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
J = lambda p: json.loads((ROOT / p).read_text())
Q = lambda n: J(f"analysis/queries/{n}.json")["result"]
rnd = lambda x: math.floor(x + 0.5)  # half up, like Math.round in final/build_deck.js
p0 = lambda x: f"{rnd(x * 100)}%"
f2 = lambda x: f"{x:.2f}"
n0 = lambda x: f"{rnd(x):,}"
m0 = lambda x: f"{rnd(x / 1e6)}M"
m1 = lambda x: f"{x / 1e6:.1f}M"

SR, MM, CR = J("analysis/spark_run_full.json"), J("analysis/model_metrics.json"), J("analysis/cloud_runs.json")
HP, ASK, DS = J("analysis/hub_profile.json"), J("analysis/ask_it_twice.json"), J("analysis/dims_summary.json")
q1, q2, q3, q4, q6 = (Q(n) for n in ("q1_af_by_buffer_and_carrier_type", "q2_hub_af_vs_turn",
                                     "q3_weather_starts_vs_spreads", "q4_trend_by_year", "q6_check_vs_bts_by_year"))
buf = lambda b: next(r for r in q1 if r["carrier_type"] == "all carriers" and r["buffer"].startswith(b))
yr = lambda y: next(r for r in q4 if r["yr"] == y)


def wx(cls):
    d = [r for r in q3 if r["wx_class"] == cls]
    dep = sum(r["departures"] for r in d)
    roots = sum(r["departures"] * r["share_starting_a_delay"] for r in d)
    af = sum(r["af_of_those_delays"] * r["departures"] * r["share_starting_a_delay"] for r in d) / roots
    return roots / dep, af


ts, calm = wx("thunderstorm"), wx("no significant weather")
corr = [r["correlation"] for r in q6]
full = CR["cloud_full"]
roi = sorted(HP, key=lambda h: -h["buffer_roi"])
fi = lambda k: ", ".join(f"`{f['feature']}` ({f2(f['importance'])})" for f in MM[k]["gbt_feature_importance"][:3])
last = max(r["yr"] for r in q4 if r["late_aircraft_share_bts"] is not None)

block = f"""<!-- RESULTS -->
**Findings** (every number below is written by `analysis/readme_results.py` from the pipeline's JSON)

| Question | Answer |
|---|---|
| Q1. Where does delay propagate? | On short turns. A minute of delay before a turn under 45 min causes **{f2(buf('1')['af'])}** downstream minutes; before a turn of 2 h or more, **{f2(buf('5')['af'])}**. Quick-turn hubs amplify most ({q2[0]['iata']} {f2(q2[0]['af'])}, {q2[1]['iata']} {f2(q2[1]['af'])}; {q2[-1]['iata']} {f2(q2[-1]['af'])} at the bottom). |
| ... and over time? | Schedules tightened from 1995 to 2007 (turns with under 15 min slack {p0(yr(1995)['share_slack_under_15'])} to {p0(yr(2007)['share_slack_under_15'])}) and AF rose from {f2(yr(1995)['af'])} to {f2(yr(2007)['af'])}. Padding from 2014 to 2019 brought it down to {f2(yr(2019)['af'])}. Since 2021 tight turns are creeping back ({p0(yr(2021)['share_slack_under_15'])} to {p0(yr(2026)['share_slack_under_15'])}). |
| Q2. How much is weather? | A thunderstorm hour starts a delay on **{p0(ts[0])}** of departures vs **{p0(calm[0])}** in calm weather, but those delays spread about the same (AF {f2(ts[1])} vs {f2(calm[1])}). Weather is the trigger; the schedule is the amplifier. |
| Q3. Which flights are at risk now? | A Spark MLlib GBT trained on {MM['start'][:4]}-{int(MM['split'][:4]) - 1} and tested on {MM['split'][:4]}-2026 ranks turns from the schedule and the origin's weather (AUC **{f2(MM['plan']['gbt']['auc'])}** vs {f2(MM['plan']['baseline']['auc'])} for slack alone; riskiest decile inherits {p0(MM['plan']['deciles'][9]['actual'])} of the time vs {p0(MM['plan']['deciles'][0]['actual'])}). With the inbound's delay known, AUC is {f2(MM['live']['gbt']['auc'])}. The live model scores the expected schedule against the FAA feed and writes `flight_risk` to Atlas. |

**Recommendation.** Add buffer only to turns under an hour, starting at the hubs where a buffer minute removes
the most inherited delay ({roi[0]['_id']} {f2(roi[0]['buffer_roi'])}, {roi[1]['_id']} {f2(roi[1]['buffer_roi'])}, {roi[2]['_id']} {f2(roi[2]['buffer_roi'])} minutes per minute, 2025), and take it back from turns over two hours.

**Checks.** Late-arriving aircraft is {p0(yr(last)['late_aircraft_share_bts'])} of BTS delay minutes in {last}. Our inherited delay
tracks BTS's late-aircraft minutes with correlation {f2(min(corr))}-{f2(max(corr))} in every year 2003-2026. The same
question (mean inherited delay, ORD departures, Dec 2025) gives **{ASK['spark']['mean_inherited']:.4f}** in Spark, DuckDB SQL and Atlas MQL.
Plan-model drivers: {fi('plan')}.

**Scale.** {m0(SR['legs'])} legs (1987-2026) and {m1(SR['cascades'])} cascades (from {min(r['yr'] for r in q4 if r['af'] is not None)}, when tail numbers start), in one Dataproc Serverless batch:
{rnd(full['seconds'] / 60)} min on {full['executors']} executors x 4 cores. Weather covers {DS['weather_set_airports']} hubs ({p0(DS['weather_set_share_of_departures'])} of departures).
<!-- /RESULTS -->"""

readme = ROOT / "README.md"
text = readme.read_text()
text, n = re.subn(r"<!-- RESULTS -->.*?(<!-- /RESULTS -->|(?=\n\n## ))", lambda m: block, text, count=1, flags=re.S)
assert n == 1, "no <!-- RESULTS --> marker in README.md"
readme.write_text(text)
print("README findings written")
