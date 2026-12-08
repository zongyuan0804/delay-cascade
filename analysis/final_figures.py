"""Figures for the final deck and README, from the query results (analysis/queries/*.json) and model metrics.

    python analysis/final_figures.py  -> figures/final_*.png
"""
import json, os
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda p: os.path.join(ROOT, p)
Q = lambda n: pd.DataFrame(json.load(open(P(f"analysis/queries/{n}.json")))["result"])
BLUE, ORANGE, GREY, INK, MUTED = "#2a78d6", "#eb6834", "#9aa3ad", "#14233c", "#5b6573"
plt.rcParams.update({"font.family": "Helvetica", "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#c8ced6", "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.grid": True, "grid.color": "#e8ebef", "grid.linewidth": 0.8, "axes.axisbelow": True})


def save(fig, name):
    fig.savefig(P(f"figures/{name}.png"), dpi=200, bbox_inches="tight", transparent=False, facecolor="white")
    plt.close(fig)


# 1. trend 1995-2026: AF and tight turns
t = Q("q4_trend_by_year"); t = t[(t.tail_coverage > 0.9) & t.af.notna()]
fig, ax = plt.subplots(1, 2, figsize=(10.5, 3.6))
ax[0].plot(t.yr, t.af, color=ORANGE, lw=2, marker="o", ms=3.5); ax[0].set_title("Amplification factor (AF)", loc="left", color=INK, fontsize=12)
ax[1].plot(t.yr, t.share_slack_under_15, color=BLUE, lw=2, marker="o", ms=3.5)
ax[1].set_title("Share of turns with < 15 min slack", loc="left", color=INK, fontsize=12)
ax[1].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))
for a in ax: a.axvspan(2020, 2021, color="#f1f3f5", zorder=0)
ax[0].text(2020.5, ax[0].get_ylim()[1] * 0.97, "COVID", ha="center", va="top", color=MUTED, fontsize=9)
save(fig, "final_trend")

# 2. buffer x carrier type
b = Q("q1_af_by_buffer_and_carrier_type"); b = b[~b.buffer.str.startswith("last")]
b["lab"] = b.buffer.str[3:]
fig, ax = plt.subplots(figsize=(6.4, 3.9))
for ct, c in (("regional", ORANGE), ("mainline", BLUE), ("low-cost", GREY)):
    d = b[b.carrier_type == ct]
    ax.plot(d.lab, d.af, color=c, lw=2.2, marker="o", ms=5, label=ct)
ax.legend(frameon=False, fontsize=10, loc="upper right")
ax.set_xlabel("scheduled ground time before the next leg (min)"); ax.set_ylabel("AF")
save(fig, "final_buffer")

# 3. hubs: AF vs median turn
h = Q("q2_hub_af_vs_turn")
fig, ax = plt.subplots(figsize=(6.4, 4.2))
ax.scatter(h.median_turn, h.af, s=46, color=BLUE, edgecolor="white", linewidth=1.5, zorder=3)
fig.canvas.draw()
placed = []  # label boxes in display pixels; skip a label that cannot be placed clear of the others
for r in h.sort_values("af", ascending=False).itertuples():
    px, py = ax.transData.transform((r.median_turn, r.af))
    w, ht = 6.2 * len(r.iata) * fig.dpi / 72, 10 * fig.dpi / 72
    for dx, dy in ((4, 3), (4, -12), (-4 - 6.2 * len(r.iata), 3), (-4 - 6.2 * len(r.iata), -12)):
        x0, y0 = px + dx * fig.dpi / 72, py + dy * fig.dpi / 72
        box = (x0, y0, x0 + w, y0 + ht)
        if all(box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3] for b in placed):
            placed.append(box)
            ax.annotate(r.iata, (r.median_turn, r.af), xytext=(dx, dy), textcoords="offset points", fontsize=8.5, color=INK)
            break
ax.set_xlabel("median scheduled turn at the hub (min)"); ax.set_ylabel("AF of delays starting there")
save(fig, "final_hubs")

# 4. weather: starts vs spreads
w = Q("q3_weather_starts_vs_spreads")
g = (w.assign(roots=w.departures * w.share_starting_a_delay)
       .groupby("wx_class").apply(lambda d: pd.Series(dict(departures=d.departures.sum(),
                                                         starts=(d.roots.sum() / d.departures.sum()),
                                                         spreads=(d.af_of_those_delays * d.roots).sum() / d.roots.sum())))
       .sort_values("starts"))
fig, ax = plt.subplots(1, 2, figsize=(10.5, 3.3), sharey=True)
ax[0].barh(g.index, g.starts, color=ORANGE, height=0.6); ax[0].set_title("Share of departures that start a delay", loc="left", color=INK, fontsize=12)
ax[1].barh(g.index, g.spreads, color=BLUE, height=0.6); ax[1].set_title("AF of those delays (how far they spread)", loc="left", color=INK, fontsize=12)
ax[0].xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))
for a, col in ((ax[0], "starts"), (ax[1], "spreads")):
    for i, v in enumerate(g[col]): a.text(v, i, f" {v:.0%}" if col == "starts" else f" {v:.2f}", va="center", fontsize=9.5, color=INK)
    a.grid(axis="y", visible=False)
save(fig, "final_weather")

# 5. check vs BTS by year
c = Q("q6_check_vs_bts_by_year")
fig, ax = plt.subplots(figsize=(6.4, 3.3))
ax.plot(c.yr, c.correlation, color=BLUE, lw=2, marker="o", ms=3.5, label="correlation")
ax.plot(c.yr, c.same_yes_no_call, color=ORANGE, lw=2, marker="o", ms=3.5, label="same yes/no call")
ax.set_ylim(0.5, 1); ax.legend(frameon=False, loc="lower right")
save(fig, "final_check_by_year")

# 6. EDA: legs per year and tail coverage
q = Q("q9_quality_by_year")
fig, ax = plt.subplots(1, 2, figsize=(10.5, 3.3))
ax[0].bar(q.yr, q.legs / 1e6, color=BLUE, width=0.75); ax[0].set_title("Legs per year (millions)", loc="left", color=INK, fontsize=12)
ax[1].plot(q.yr, 1 - q.tail_missing, color=BLUE, lw=2, label="tail number present")
ax[1].plot(q.yr, q.cause_fields_present, color=ORANGE, lw=2, label="BTS cause fields present")
ax[1].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))
ax[1].set_title("Missing values by year", loc="left", color=INK, fontsize=12); ax[1].legend(frameon=False, loc="center right", fontsize=9)
save(fig, "final_eda_years")

# 7. model deciles
m = json.load(open(P("data/gold/model_metrics.json")))
fig, ax = plt.subplots(1, 2, figsize=(10.5, 3.3), sharey=True)
for a, k, col in ((ax[0], "plan", BLUE), (ax[1], "live", ORANGE)):
    d = pd.DataFrame(m[k]["deciles"])
    a.bar(d.decile, d.actual, color=col, width=0.7)
    a.set_title(f"{k} model (AUC {m[k]['gbt']['auc']:.2f})", loc="left", color=INK, fontsize=12)
    a.set_xlabel("predicted-risk decile"); a.set_xticks(range(1, 11))
    a.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))
ax[0].set_ylabel("actually inherited ≥ 15 min")
save(fig, "final_model")

# 8. buffer ROI by hub
hp = pd.DataFrame(json.load(open(P("analysis/hub_profile.json")))).sort_values("buffer_roi").tail(12)
fig, ax = plt.subplots(figsize=(6.4, 4.0))
ax.barh(hp["_id"], hp.buffer_roi, color=BLUE, height=0.6)
for i, v in enumerate(hp.buffer_roi): ax.text(v, i, f" {v:.2f}", va="center", fontsize=9.5, color=INK)
ax.set_xlabel("inherited minutes removed per buffer minute (turns < 60 min, 2025)"); ax.grid(axis="y", visible=False)
save(fig, "final_buffer_roi")
print("figures written")
