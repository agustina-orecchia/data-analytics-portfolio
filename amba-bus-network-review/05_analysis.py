"""
Step 5: the review. Each section answers one question a transport planner or
operator would ask, writes a table to outputs/ and, where it helps, a chart to images/.

1. Can SUBE be trusted? Reconcile against CNRT's published monthly totals.
2. What happened to demand when fares rose in 2024, and did supply follow?
3. Which lines and operators lost the most riders?
4. What did the strikes cost, and which lines kept running?
5. Where do lines duplicate each other on low-density corridors?
6. How much of the weekday fleet does weekend demand need?
"""
import json
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT, IMG = Path("outputs"), Path("images")
OUT.mkdir(exist_ok=True)
IMG.mkdir(exist_ok=True)
con = duckdb.connect("data/amba_bus.duckdb", read_only=True)
q = lambda sql: con.sql(sql).df()
findings = {}

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
GREY, INK, INK2, GRID = "#b8b8b8", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "figure.dpi": 150, "savefig.bbox": "tight", "axes.titleweight": "bold", "axes.titlesize": 12,
    "axes.titlelocation": "left",
})

fact = q("SELECT * FROM fact_line_day")
fact["service_date"] = pd.to_datetime(fact.service_date)
lines = q("SELECT * FROM dim_line")
days = q("SELECT * FROM dim_date")
days["service_date"] = pd.to_datetime(days.service_date)

# ---------------------------------------------------------------------------
# 1. Reconciliation with CNRT published totals
# ---------------------------------------------------------------------------
recon = q("""
    SELECT p.year_month, p.passengers AS cnrt_passengers, s.boardings AS sube_boardings,
           s.boardings / p.passengers - 1 AS difference, p.source_url
    FROM ref_cnrt_published p JOIN silver_national_month s USING (year_month) ORDER BY 1
""")
recon.to_csv(OUT / "reconciliation_cnrt.csv", index=False)
findings["reconciliation"] = {"months": len(recon),
                              "max_abs_difference": round(float(recon.difference.abs().max()), 5)}

# ---------------------------------------------------------------------------
# 2. Demand vs supply, 2023 to 2024
# ---------------------------------------------------------------------------
normal = days[~days.is_disrupted_weekday.fillna(False)]
by_type = normal.groupby(["day_type", "year"]).network_boardings.mean().unstack()
by_type["change"] = by_type[2024] / by_type[2023] - 1
by_type.round(3).to_csv(OUT / "demand_by_day_type.csv")

wk = days[days.is_normal_weekday.fillna(False)].copy()
monthly = wk.groupby(["year", "month"]).network_boardings.mean().unstack(0)
monthly["change"] = monthly[2024] / monthly[2023] - 1
monthly.round(3).to_csv(OUT / "weekday_demand_by_month.csv")

cnrt = q("SELECT * FROM ref_cnrt_published ORDER BY year_month").set_index("year_month")
may23, may24 = cnrt.loc["2023-05"], cnrt.loc["2024-05"]
findings["demand_supply"] = {
    "weekday_change": round(float(by_type.loc["Weekday", "change"]), 3),
    "saturday_change": round(float(by_type.loc["Saturday", "change"]), 3),
    "sunday_change": round(float(by_type.loc["Sunday", "change"]), 3),
    "weekday_avg_2023": round(float(by_type.loc["Weekday", 2023])),
    "weekday_avg_2024": round(float(by_type.loc["Weekday", 2024])),
    "worst_month": int(monthly.change.idxmin()), "worst_month_change": round(float(monthly.change.min()), 3),
    "cnrt_may": {
        "passengers_change": round(float(may24.passengers / may23.passengers - 1), 3),
        "km_change": round(float(may24.km_operated / may23.km_operated - 1), 3),
        "fleet_change": round(float(may24.fleet_units / may23.fleet_units - 1), 4),
        "avg_fare_multiple": round(float(may24.avg_fare_ars / may23.avg_fare_ars), 1),
        "ipk_2023": float(may23.ipk), "ipk_2024": float(may24.ipk), "ipk_jul_2024": float(cnrt.loc["2024-07", "ipk"]),
        "fleet_2024": int(may24.fleet_units), "fleet_age_2023": float(may23.avg_fleet_age_years),
        "fleet_age_2024": float(may24.avg_fleet_age_years),
    },
}

fig, ax = plt.subplots(figsize=(8.5, 4))
m = np.arange(1, 13)
ax.plot(m, monthly[2023] / 1e6, color=GREY, lw=2, marker="o", ms=5, label="2023")
ax.plot(m, monthly[2024] / 1e6, color=BLUE, lw=2, marker="o", ms=5, label="2024")
for x, label, y in [(1.45, "15 Jan: minimum fare +45%", 4.93), (2.2, "6 Feb: minimum fare x3.5", 4.81)]:
    ax.axvline(x, color=ORANGE, lw=1.2, ls=(0, (3, 3)))
    ax.text(x + 0.1, y, label, color=INK2, fontsize=8.5, va="center")
ax.set_xticks(m, ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
ax.set_ylim(3.3, 5.0)
ax.set_ylabel("Boardings per normal weekday (millions)")
ax.set_title("The minimum fare went up five-fold; weekday boardings fell 4%")
ax.grid(axis="x", visible=False)
ax.legend(frameon=False, loc="lower right")
fig.savefig(IMG / "weekday_demand_2023_vs_2024.png")
plt.close(fig)

# ---------------------------------------------------------------------------
# 3. Line and operator scorecard
# ---------------------------------------------------------------------------
nw = fact[fact.is_normal_weekday]
n_days = nw.groupby("year").service_date.nunique()
lw = nw.groupby(["line_id", "year"]).agg(b=("boardings", "sum"), d=("service_date", "nunique")).reset_index()
lw["avg"] = lw.b / lw.d
score = lw.pivot(index="line_id", columns="year", values="avg").rename(columns={2023: "weekday_2023", 2024: "weekday_2024"})
cover = lw.pivot(index="line_id", columns="year", values="d")
score["full_coverage"] = (cover[2023] >= 0.95 * n_days[2023]) & (cover[2024] >= 0.95 * n_days[2024])
score["change"] = np.where(score.full_coverage, score.weekday_2024 / score.weekday_2023 - 1, np.nan)

# Weekend demand as a share of weekday, 2024
dt = fact[(fact.year == 2024) & ~fact.is_disrupted_weekday]
dt_avg = dt.groupby(["line_id", "day_type"]).boardings.mean().unstack()
score["saturday_share"] = dt_avg.Saturday / dt_avg.Weekday
score["sunday_share"] = dt_avg.Sunday / dt_avg.Weekday

score = score.join(lines.set_index("line_id")[["current_operator", "branches", "corridor_km", "overlap_share",
                                               "top_partner", "partner_share", "operator_changed"]])
score["boardings_per_corridor_km"] = score.weekday_2024 / score.corridor_km
score = score.reset_index().sort_values("change")
score.round(3).to_csv(OUT / "line_scorecard.csv", index=False)

valid = score[score.full_coverage]
op = valid.groupby("current_operator").agg(lines=("line_id", "count"), w23=("weekday_2023", "sum"),
                                           w24=("weekday_2024", "sum"))
op["change"] = op.w24 / op.w23 - 1
op = op.sort_values("change")
op.round(3).to_csv(OUT / "operator_change.csv")
worst_op = op[op.lines >= 2].iloc[0]
corr_len = valid[["change", "corridor_km"]].corr().iloc[0, 1]
outliers_up = valid[valid.change > 0.15]
findings["lines"] = {
    "lines_scored": int(len(valid)),
    "median_change": round(float(valid.change.median()), 3),
    "p25_change": round(float(valid.change.quantile(0.25)), 3),
    "lines_down_over_10pct": int((valid.change < -0.10).sum()),
    "worst_lines": valid.head(5)[["line_id", "current_operator", "change"]].round(3).to_dict("records"),
    "corr_change_vs_corridor_km": round(float(corr_len), 2),
    "worst_multi_line_operator": worst_op.name, "worst_operator_lines": int(worst_op.lines),
    "worst_operator_change": round(float(worst_op.change), 3),
    "worst_operator_line_ids": valid[valid.current_operator == worst_op.name].line_id.tolist(),
    "lines_up_over_15pct": outliers_up.line_id.tolist(),
    "excluded_partial_coverage": score[~score.full_coverage].line_id.tolist(),
}

fig, ax = plt.subplots(figsize=(8.5, 3.8))
v = valid.sort_values("change").reset_index(drop=True)
is_op = v.current_operator == worst_op.name
ax.bar(v.index[~is_op], v.change[~is_op] * 100, color=GREY, width=0.8)
ax.bar(v.index[is_op], v.change[is_op] * 100, color=ORANGE, width=0.8, label=f"{worst_op.name.title().replace(' De ', ' de ').replace('S.A.', 'SA')} ({int(worst_op.lines)} lines)")
ax.axhline(0, color=INK2, lw=0.8)
ax.set_xticks([])
ax.set_xlabel(f"{len(v)} national bus lines, ordered by change")
ax.set_ylabel("Change in weekday boardings, 2024 vs 2023 (%)")
ax.set_ylim(-25, 20)
ax.set_title(f"All {int(worst_op.lines)} lines of one operator lost riders; route length made no difference")
ax.grid(axis="x", visible=False)
ax.legend(frameon=False, loc="upper left")
top_clip = v[v.change * 100 > 20]
for i, r in top_clip.iterrows():
    ax.annotate(f"line {r.line_id}: +{r.change * 100:.0f}%, took over ex-line 005 (off scale)", (i, 20), xytext=(-8, -4),
                textcoords="offset points", ha="right", va="top", fontsize=8, color=INK2)
fig.savefig(IMG / "line_change_by_operator.png")
plt.close(fig)

# ---------------------------------------------------------------------------
# 4. Strikes
# ---------------------------------------------------------------------------
events = q("SELECT * FROM read_csv_auto('ref/known_events.csv')")
strikes = events[events.event.str.contains("strike", case=False)].copy()
fact["dow"] = fact.service_date.dt.dayofweek
rows, ran = [], {}
for e in strikes.itertuples():
    t = pd.Timestamp(e.event_date)
    win = fact[(fact.service_date - t).abs().dt.days.between(1, 21) & (fact.dow == t.dayofweek) & fact.is_normal_weekday]
    base = win.groupby("line_id").boardings.median()
    act = fact[fact.service_date == t].set_index("line_id").boardings
    r = pd.concat([base.rename("baseline"), act.rename("actual")], axis=1).fillna(0)
    r["share"] = r.actual / r.baseline
    ran[str(t.date())] = sorted(r[r.share >= 0.5].index)
    rows.append(dict(date=t.date(), event=e.event, baseline=round(r.baseline.sum()), actual=round(r.actual.sum()),
                     share_of_normal=round(r.actual.sum() / r.baseline.sum(), 3),
                     boardings_lost=round(r.baseline.sum() - r.actual.sum()),
                     lines_at_50pct_or_more=int((r.share >= 0.5).sum()), source_url=e.source_url))
strike = pd.DataFrame(rows)
strike.to_csv(OUT / "strike_impact.csv", index=False)
# Lines the Transport Secretariat said would run on 9 May 2024 (published list, first 26 shown in the source)
announced_9may = ["006", "007", "008", "009", "020", "021", "023", "024", "025", "026", "028", "031", "044", "050",
                  "051", "056", "061", "062", "074", "076", "078", "079", "080", "084", "087", "091", "100"]
findings["strikes"] = {
    "events": strike.astype(str).to_dict("records"),
    "lines_running_11apr": ran.get("2024-04-11", []),
    "announced_9may_also_ran_11apr": len(set(announced_9may) & set(ran.get("2024-04-11", []))),
    "announced_9may_count": len(announced_9may),
    "announced_9may_ran_9may": len(set(announced_9may) & set(ran.get("2024-05-09", []))),
}

fig, ax = plt.subplots(figsize=(8, 3.2))
s = strike.sort_values("date")
labels = [f"{pd.Timestamp(d):%d %b %Y}\n{('General strike' if 'CGT' in e else 'UTA bus strike')}" for d, e in zip(s.date, s.event)]
ax.barh(labels, s.share_of_normal * 100, color=BLUE, height=0.55)
ax.barh(labels, 100 - s.share_of_normal * 100, left=s.share_of_normal * 100, color="#eef3fb", height=0.55)
for i, (sh, lost) in enumerate(zip(s.share_of_normal, s.boardings_lost)):
    ax.text(sh * 100 + 1.5, i, f"{sh * 100:.0f}% of a normal day · {lost / 1e6:.1f}m boardings lost",
            va="center", fontsize=9, color=INK)
ax.set_xlim(0, 100)
ax.invert_yaxis()
ax.set_xlabel("Boardings as % of the same weekday in the surrounding three weeks")
ax.set_title("Two strikes stopped about 90% of trips; on 11 April, 43 lines kept running")
ax.grid(axis="y", visible=False)
fig.savefig(IMG / "strike_days.png")
plt.close(fig)

# ---------------------------------------------------------------------------
# 5. Duplication on low-density corridors
# ---------------------------------------------------------------------------
geo = valid.dropna(subset=["boardings_per_corridor_km"]).copy()
low_q = geo.boardings_per_corridor_km.quantile(0.25)
active = set(lines[lines.in_sube].line_id)
# A partner with no SUBE boardings is a stale route in the CNRT file, not a competing service
geo["partner_active"] = geo.top_partner.isin(active)
geo["review"] = (geo.partner_share >= 0.5) & (geo.boardings_per_corridor_km <= low_q) & geo.partner_active
review = geo[geo.review].sort_values("boardings_per_corridor_km")
review[["line_id", "current_operator", "branches", "corridor_km", "weekday_2024", "boardings_per_corridor_km",
        "top_partner", "partner_share", "change"]].round(3).to_csv(OUT / "network_review_candidates.csv", index=False)
findings["network"] = {
    "median_overlap_share": round(float(lines.overlap_share.median()), 3),
    "median_density": round(float(geo.boardings_per_corridor_km.median())),
    "low_quartile_density": round(float(low_q)),
    "stale_partner_routes": geo[~geo.partner_active & (geo.partner_share >= 0.5)][["line_id", "top_partner"]].to_dict("records"),
    "review_lines": review[["line_id", "top_partner", "partner_share", "boardings_per_corridor_km"]].round(3).to_dict("records"),
}

fig, ax = plt.subplots(figsize=(8, 4.4))
ax.scatter(geo.partner_share * 100, geo.boardings_per_corridor_km, s=34, color=GREY, edgecolor="white", lw=1, zorder=2)
ax.scatter(review.partner_share * 100, review.boardings_per_corridor_km, s=54, color=ORANGE, edgecolor="white",
           lw=1.5, zorder=3, label="Review: half or more shared with one line, bottom-quartile density")
nudge = {"153": (-6, 6, "right"), "056": (6, 6, "left"), "163": (-6, 4, "right"), "086": (6, -8, "left")}
for r in review.itertuples():
    dx, dy, ha = nudge.get(r.line_id, (6, 2, "left"))
    ax.annotate(f"{r.line_id} (with {r.top_partner})", (r.partner_share * 100, r.boardings_per_corridor_km),
                xytext=(dx, dy), textcoords="offset points", ha=ha, fontsize=8.5, color=INK)
ax.axvline(50, color=INK2, lw=1, ls=(0, (3, 3)))
ax.axhline(low_q, color=INK2, lw=1, ls=(0, (3, 3)))
ax.set_yscale("log")
ax.set_xlabel("Share of the line's corridor shared with its closest partner line (%)")
ax.set_ylabel("Weekday boardings per corridor km (log)")
ax.set_title(f"{len(review)} lines share half their corridor with one other line and carry few riders per km")
ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -0.13), fontsize=8.5)
fig.savefig(IMG / "overlap_vs_density.png")
plt.close(fig)

# ---------------------------------------------------------------------------
# 6. Weekend fleet
# ---------------------------------------------------------------------------
we = valid.dropna(subset=["sunday_share"])
findings["weekend"] = {
    "median_saturday_share": round(float(we.saturday_share.median()), 3),
    "median_sunday_share": round(float(we.sunday_share.median()), 3),
    "network_sunday_share_2024": round(float(by_type.loc["Sunday", 2024] / by_type.loc["Weekday", 2024]), 3),
    "lowest_sunday_lines": we.nsmallest(5, "sunday_share")[["line_id", "sunday_share"]].round(3).to_dict("records"),
}

Path(OUT / "findings.json").write_text(json.dumps(findings, indent=2, default=str))
print(json.dumps(findings, indent=2, default=str))
