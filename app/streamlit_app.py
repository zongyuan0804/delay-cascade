"""Delay Cascade dashboard.

    source env.sh && .venv/bin/streamlit run app/streamlit_app.py

Live tab reads MongoDB Atlas (airport_status, flight_risk, scoring_runs). History tabs read the gold
query results (analysis/queries/*.json) and model metrics. The buffer planner runs DuckDB on silver
fact_leg for the chosen hub, live, so a planner can try a buffer size and see the minutes it saves.
"""
import datetime as dt, json, os
import altair as alt, duckdb, pandas as pd, pydeck as pdk, streamlit as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda p: os.path.join(ROOT, p)
st.set_page_config(page_title="Delay Cascade", page_icon="✈", layout="wide")
BLUE, ORANGE, GREY = "#2a78d6", "#eb6834", "#9aa3ad"


def jload(p, default=None):
    try:
        return json.load(open(P(p)))
    except Exception:
        return default


def qres(name):
    j = jload(f"analysis/queries/{name}.json", {})
    return pd.DataFrame(j.get("result", []))


@st.cache_resource
def mongo():
    from pymongo import MongoClient
    uri = os.environ.get("MDB_URI")
    return MongoClient(uri, serverSelectionTimeoutMS=4000)[os.environ.get("MDB_DB", "delay_cascade")] if uri else None


@st.cache_resource
def duck():
    con = duckdb.connect()
    con.sql(f"create view leg as select * from read_parquet('{P('data/silver/fact_leg/*/*.parquet')}', hive_partitioning=true)")
    return con


hubs = pd.DataFrame(jload("analysis/hub_profile.json", []))
st.title("Delay Cascade")
st.caption("How one late aircraft ripples through the U.S. flight network, and which flights it will hit next")

live, history, planner, model = st.tabs(["Live now", "Where delay spreads", "Buffer planner", "Risk model"])

# ------------------------------------------------------------------ live
with live:
    db = mongo()
    status, risk, run = {}, pd.DataFrame(), None
    if db is not None:
        try:
            status = {d["_id"]: d for d in db.airport_status.find()}
            risk = pd.DataFrame(list(db.flight_risk.find().sort("p_inherit", -1).limit(50)))
            run = db.scoring_runs.find_one(sort=[("at", -1)])
        except Exception as e:
            st.warning(f"Atlas not reachable ({type(e).__name__}). Check that this IP is on the Atlas Network Access list.")
    else:
        st.info("Set MDB_URI (source env.sh) to see live data.")
    disrupted = {k: v for k, v in status.items() if v.get("disrupted")}
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Airports with FAA programs now", len(disrupted))
    c2.metric("Flights scored (next 3 h)", run["flights_considered"] if run else 0)
    c3.metric("…with a live FAA signal", run["with_live_signal"] if run else 0)
    upd = max((v.get("updated_at") for v in status.values() if v.get("updated_at")), default=None)
    c4.metric("Feed updated (UTC)", upd.strftime("%b %d %H:%M") if upd else "n/a")
    if upd and dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - upd > dt.timedelta(minutes=15):
        st.warning(f"The FAA feed is stale (last update {upd:%b %d %H:%M} UTC): start stream/faa_poller.py and stream/faa_stream.py.")
    if run:
        st.caption(f"Flight risk scored at {run['at']:%b %d %H:%M} UTC.")

    if not hubs.empty:
        h = hubs.copy()
        h["disrupted"] = h["_id"].map(lambda c: c in disrupted)
        h["programs"] = h["_id"].map(lambda c: ", ".join(sorted({p["type"] for p in disrupted.get(c, {}).get("active", [])
                                                                if p.get("airline_relevant")})) or "none")
        h["radius"] = 25000 + h["af"].fillna(0) * 350000
        h["color"] = h["disrupted"].map(lambda d: [235, 104, 52, 210] if d else [42, 120, 214, 160])
        st.pydeck_chart(pdk.Deck(
            map_style=None, initial_view_state=pdk.ViewState(latitude=37.5, longitude=-96, zoom=3.3),
            layers=[pdk.Layer("ScatterplotLayer", h, get_position=["lon", "lat"], get_radius="radius",
                              get_fill_color="color", pickable=True, stroked=True, get_line_color=[255, 255, 255],
                              line_width_min_pixels=1, radius_min_pixels=3)],
            tooltip={"text": "{_id}  {name}\nAF (2025): {af}\nmedian turn: {median_turn} min\nFAA now: {programs}"}),
            height=430)
        st.caption("Circle size = how much a delay starting there amplifies (AF, 2025). Orange = an airline-relevant FAA program right now.")
    a, b = st.columns([1, 1.4])
    with a:
        st.subheader("FAA programs now")
        rows = [dict(airport=k, type=p["type"], reason=(p.get("reason") or "")[:60],
                     delay=p.get("avg_delay_min") or p.get("max_delay_min") or "")
                for k, v in disrupted.items() for p in v.get("active", []) if p.get("airline_relevant")]
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        else:
            st.info("No airline-relevant FAA program (ground stop, ground delay, arrival or departure delay) right now. "
                    "Risk comes from the schedule and weather alone, so it is low.")
    with b:
        st.subheader("Flights most likely to inherit a delay")
        if not risk.empty:
            r = risk.assign(flight=risk["_id"], why=risk["drivers"].map(lambda d: "; ".join(d) if d else "schedule only"))
            st.dataframe(r[["flight", "dest", "dep_local", "p_inherit", "why"]], hide_index=True, use_container_width=True,
                         column_config={"p_inherit": st.column_config.ProgressColumn("P(inherit ≥ 15 min)", min_value=0, max_value=1, format="%.2f")})

# ------------------------------------------------------------------ history
with history:
    q1, q4 = qres("q1_af_by_buffer_and_carrier_type"), qres("q4_trend_by_year")
    a, b = st.columns(2)
    if not q1.empty:
        d = q1[~q1.buffer.str.startswith("last")].copy()
        d["buffer"] = d.buffer.str[3:]
        a.subheader("Tight turns pass delay on")
        a.altair_chart(alt.Chart(d).mark_line(point=True, strokeWidth=2).encode(
            x=alt.X("buffer:N", sort=None, title="next turn's scheduled ground time"),
            y=alt.Y("af:Q", title="downstream min per min of delay (AF)"),
            color=alt.Color("carrier_type:N", scale=alt.Scale(range=[BLUE, ORANGE, GREY]), title=None),
            tooltip=["carrier_type", "buffer", "af", "cascades"]), use_container_width=True)
    if not q4.empty:
        b.subheader("1987–2026: turns and amplification")
        d = q4.dropna(subset=["af"])
        d = d[d.tail_coverage > 0.9]
        base = alt.Chart(d).encode(x=alt.X("yr:O", title=None))
        b.altair_chart(base.mark_line(point=True, color=ORANGE).encode(y=alt.Y("af:Q", title="AF"), tooltip=["yr", "af", "legs"]),
                       use_container_width=True)
        b.altair_chart(base.mark_line(point=True, color=BLUE).encode(y=alt.Y("share_slack_under_15:Q", title="share of turns with < 15 min slack"),
                                                                       tooltip=["yr", "share_slack_under_15"]), use_container_width=True)
    q2 = qres("q2_hub_af_vs_turn")
    if not q2.empty:
        st.subheader("Hubs: amplification vs. median turn")
        st.altair_chart(alt.Chart(q2).mark_circle(size=120, color=BLUE).encode(
            x=alt.X("median_turn:Q", title="median scheduled turn (min)", scale=alt.Scale(zero=False)),
            y=alt.Y("af:Q", title="AF"), tooltip=["iata", "name", "af", "median_turn", "cascades"]) +
            alt.Chart(q2).mark_text(dx=14, fontSize=11).encode(x="median_turn:Q", y="af:Q", text="iata"),
            use_container_width=True)

# ------------------------------------------------------------------ planner
with planner:
    st.subheader("What would more buffer buy?")
    st.write("Pick a hub and a buffer. For every 2025 turn shorter than the cut-off, the delay the next leg would "
             "have inherited is recomputed with the extra slack. First hop only, so this is a lower bound.")
    if hubs.empty:
        st.info("Run analysis/load_hub_profile.py first.")
    else:
        c1, c2, c3 = st.columns(3)
        hub = c1.selectbox("Hub", hubs.sort_values("buffer_roi", ascending=False)["_id"])
        add = c2.slider("Minutes added to each short turn", 5, 30, 10, 5)
        cut = c3.slider("Apply to turns shorter than (min)", 30, 120, 60, 15)
        r = duck().sql(f"""
          select carrier, count(*) turns, sum(inherited) inherited_now,
                 sum(least(greatest(dep_delay,0), greatest(coalesce(prev_arr_delay,0) - greatest(sched_turn + {add} - mtt, 0), 0))) inherited_after
          from leg where linked and not cancelled and origin = '{hub}' and sched_turn < {cut}
            and fl_date >= date '2025-01-01' and fl_date < date '2026-01-01'
          group by 1 having count(*) >= 300 order by turns desc""").df()
        if not r.empty:
            r["minutes_saved"] = r.inherited_now - r.inherited_after
            r["saved_per_buffer_min"] = r.minutes_saved / (r.turns * add)
            tot = r.minutes_saved.sum()
            m1, m2, m3 = st.columns(3)
            m1.metric("Turns affected (2025)", f"{int(r.turns.sum()):,}")
            m2.metric("Inherited delay removed", f"{tot / 60:,.0f} hours")
            m3.metric("Minutes saved per buffer minute", f"{tot / (r.turns.sum() * add):.2f}")
            st.altair_chart(alt.Chart(r).mark_bar(color=BLUE, cornerRadiusEnd=4).encode(
                x=alt.X("saved_per_buffer_min:Q", title="minutes saved per buffer minute"),
                y=alt.Y("carrier:N", sort="-x", title=None), tooltip=["carrier", "turns", "minutes_saved"]),
                use_container_width=True)

# ------------------------------------------------------------------ model
with model:
    m = jload("data/gold/model_metrics.json")
    if not m:
        st.info("Run the model (cloud/run_batch.sh model) and pull gold.")
    else:
        st.write(f"Spark MLlib, trained on {m['start'][:4]}–{int(m['split'][:4]) - 1} "
                 f"({m['train_rows']:,} sampled legs), tested on {m['split'][:4]} onward ({m['test_rows']:,} legs). "
                 f"Label: the leg inherits ≥ 15 min (base rate {m['positive_rate_train']:.1%}).")
        t = pd.DataFrame([dict(model=k, audience={"plan": "schedule planners (weeks ahead)", "live": "ops control (inbound airborne)"}[k],
                               baseline_auc=m[k]["baseline"]["auc"], logistic_auc=m[k]["logistic"]["auc"], gbt_auc=m[k]["gbt"]["auc"],
                               gbt_auc_pr=m[k]["gbt"]["auc_pr"]) for k in ("plan", "live")])
        st.dataframe(t, hide_index=True, use_container_width=True)
        a, b = st.columns(2)
        for col, k in ((a, "plan"), (b, "live")):
            d = pd.DataFrame(m[k]["deciles"])
            col.markdown(f"**{k} model: actual inherit rate by predicted-risk decile**")
            col.altair_chart(alt.Chart(d).mark_bar(color=ORANGE if k == "live" else BLUE, cornerRadiusEnd=4).encode(
                x=alt.X("decile:O"), y=alt.Y("actual:Q", title="actual share inheriting ≥ 15 min")), use_container_width=True)
            col.dataframe(pd.DataFrame(m[k]["gbt_feature_importance"]).head(6), hide_index=True, use_container_width=True)
