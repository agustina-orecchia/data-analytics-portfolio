"""
Step 4: the fleet review. Each section answers one question a fleet manager or
CFO would ask, and writes an action list to outputs/ plus a chart to images/.

1. Do we own more vehicles than the work needs?
2. Which fuel card transactions need a second look?
3. Which vehicles are burning more fuel than they should, and since when?
4. What is idling costing us?
5. Which drivers would benefit most from coaching?
6. Is maintenance planned, on time, and which vehicles are due for replacement?
"""
import json
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DB = "data/fleet.duckdb"
OUT, IMG = Path("outputs"), Path("images")
OUT.mkdir(exist_ok=True)
IMG.mkdir(exist_ok=True)
CO2_KG_PER_L = 2.7  # diesel, scope 1, National Greenhouse Accounts Factors (approx.)

con = duckdb.connect(DB, read_only=True)
q = lambda sql: con.sql(sql).df()
findings = {}

# Chart style
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
GREY, INK, INK2, GRID = "#b8b8b8", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "figure.dpi": 150, "savefig.bbox": "tight", "axes.titleweight": "bold", "axes.titlesize": 12,
    "axes.titlelocation": "left",
})

price = q("SELECT sum(amount) / sum(litres) AS p FROM fact_fuel_txn").p[0]
findings["avg_diesel_price"] = round(price, 3)
totals = q("""
    SELECT (SELECT sum(amount) FROM fact_fuel_txn)                       AS fuel_spend,
           (SELECT sum(litres) FROM fact_fuel_txn)                       AS fuel_litres,
           (SELECT sum(total_cost) FROM fact_work_order)                 AS maintenance_spend,
           (SELECT sum(annual_holding_cost) FROM dim_vehicle)            AS holding_cost,
           (SELECT sum(distance_km) FROM fact_vehicle_day)               AS km,
           (SELECT count(*) FROM dim_vehicle)                            AS vehicles
""").iloc[0]
findings["totals"] = {k: round(float(v)) for k, v in totals.items()}
findings["totals"]["total_cost_of_ownership"] = round(float(
    totals.fuel_spend + totals.maintenance_spend + totals.holding_cost))

# ---------------------------------------------------------------------------
# 1. Utilisation and right-sizing
# ---------------------------------------------------------------------------
util = q("""
    SELECT vd.vehicle_id, v.vehicle_class, v.class_label, v.home_depot, v.depot_name, v.age_years,
           v.annual_holding_cost, v.est_resale_value, c.dry_hire_day_rate,
           count(*) FILTER (WHERE vd.is_working_day AND vd.is_used)                     AS days_used,
           count(*) FILTER (WHERE vd.is_working_day AND NOT vd.in_workshop)             AS days_available,
           round(sum(vd.distance_km))                                                   AS km_12m,
           bool_or(vd.device_offline_suspected)                                         AS device_offline
    FROM fact_vehicle_day vd
    JOIN dim_vehicle v USING (vehicle_id)
    JOIN ref_class c USING (vehicle_class)
    GROUP BY ALL ORDER BY vd.vehicle_id
""")
util["utilisation"] = util.days_used / util.days_available

# How many vehicles does each depot actually need? Peak = 95th percentile of
# vehicles in use on a working day, plus the average number in the workshop.
# Days when any device in the group was offline are left out, because usage is understated.
groups = q("""
    WITH daily AS (
        SELECT v.home_depot, v.vehicle_class, vd.calendar_date,
               sum(vd.is_used::INT)                    AS in_use,
               sum(vd.in_workshop::INT)                AS in_workshop,
               bool_or(vd.device_offline_suspected)    AS any_offline
        FROM fact_vehicle_day vd JOIN dim_vehicle v USING (vehicle_id)
        WHERE vd.is_working_day
        GROUP BY ALL
    )
    SELECT home_depot, vehicle_class,
           quantile_cont(in_use, 0.95) FILTER (WHERE NOT any_offline)  AS peak_in_use_p95,
           max(in_use)                                                 AS max_in_use,
           avg(in_workshop)                                            AS avg_in_workshop
    FROM daily GROUP BY ALL ORDER BY home_depot, vehicle_class
""")
owned = util.groupby(["home_depot", "vehicle_class"]).size().rename("owned").reset_index()
groups = groups.merge(owned)
groups["needed"] = np.ceil(groups.peak_in_use_p95 + groups.avg_in_workshop).clip(upper=groups.owned).astype(int)
groups["surplus"] = groups.owned - groups.needed
groups["peak_is_capped"] = groups.max_in_use >= groups.owned  # demand may be higher than the fleet

# Which vehicles go? Low use of an individual ute mostly reflects which keys people grab,
# not what the work needs, so retire the oldest units in the group (least-used breaks ties)
# and keep the newer ones working harder. Never pick a vehicle whose device was offline.
cands = []
for g in groups[groups.surplus > 0].itertuples():
    pool = util[(util.home_depot == g.home_depot) & (util.vehicle_class == g.vehicle_class) & ~util.device_offline]
    cands.append(pool.sort_values(["age_years", "utilisation"], ascending=[False, True]).head(g.surplus))
disposal = pd.concat(cands).sort_values(["home_depot", "utilisation"])
disposal["recommendation"] = "Dispose or redeploy"
disposal[["vehicle_id", "class_label", "depot_name", "age_years", "days_used", "days_available", "utilisation",
          "km_12m", "annual_holding_cost", "est_resale_value", "recommendation"]].round(3).to_csv(
    OUT / "rightsizing_candidates.csv", index=False)
groups.round(2).to_csv(OUT / "rightsizing_by_depot_class.csv", index=False)

# Vehicles that only come out at peak, in groups where every vehicle is needed:
# compare owning them with hiring on the days they're used.
maint_by_vehicle = q("SELECT vehicle_id, sum(total_cost) AS maint_cost FROM fact_work_order GROUP BY 1")
peak_only = util[(util.utilisation < 0.30) & ~util.vehicle_id.isin(disposal.vehicle_id) & ~util.device_offline
                 & (util.vehicle_class != "UTE")].merge(maint_by_vehicle, how="left").fillna({"maint_cost": 0})
peak_only["cost_to_own"] = peak_only.annual_holding_cost + peak_only.maint_cost
peak_only["cost_to_hire"] = peak_only.days_used * peak_only.dry_hire_day_rate
peak_only["saving_if_hired"] = peak_only.cost_to_own - peak_only.cost_to_hire
peak_only = peak_only.sort_values("saving_if_hired", ascending=False)
peak_only[["vehicle_id", "class_label", "depot_name", "age_years", "days_used", "utilisation", "cost_to_own",
           "cost_to_hire", "saving_if_hired"]].round(2).to_csv(OUT / "peak_only_hire_vs_own.csv", index=False)
hire_switch = peak_only[peak_only.saving_if_hired > 0]

findings["rightsizing"] = {
    "fleet_median_utilisation": round(util.utilisation.median(), 3),
    "surplus_vehicles": int(groups.surplus.sum()),
    "surplus_by_group": groups[groups.surplus > 0][["home_depot", "vehicle_class", "owned", "needed", "surplus"]]
        .to_dict("records"),
    "annual_holding_saving": round(float(disposal.annual_holding_cost.sum())),
    "one_off_resale": round(float(disposal.est_resale_value.sum())),
    "groups_at_capacity": int(groups.peak_is_capped.sum()),
    "peak_only_vehicles": int(len(peak_only)),
    "hire_switch_vehicles": hire_switch.vehicle_id.tolist(),
    "hire_switch_saving": round(float(hire_switch.saving_if_hired.sum())),
    "device_offline_vehicles": util[util.device_offline].vehicle_id.tolist(),
}

# Chart: utilisation of every ute, by depot
utes = util[util.vehicle_class == "UTE"].copy()
order = ["BNE", "IPS", "YAT", "SCS", "TWB"]
names = utes.drop_duplicates("home_depot").set_index("home_depot").depot_name
fig, ax = plt.subplots(figsize=(8, 4.4))
shown_off = False
for i, dep in enumerate(order):
    d = utes[utes.home_depot == dep]
    jitter = np.random.default_rng(i).uniform(-0.18, 0.18, len(d))
    is_c = d.vehicle_id.isin(disposal.vehicle_id)
    off = d.device_offline
    ax.scatter(d.utilisation[~is_c & ~off] * 100, i + jitter[~is_c & ~off], s=46, color=BLUE,
               edgecolor="white", linewidth=1.5, zorder=3, label="Ute" if i == 0 else None)
    ax.scatter(d.utilisation[is_c] * 100, i + jitter[is_c], s=58, color=ORANGE,
               edgecolor="white", linewidth=1.5, zorder=4, label="Surplus to peak demand" if i == 0 else None)
    if off.any():
        ax.scatter(d.utilisation[off] * 100, i + jitter[off], s=58, facecolor="white", edgecolor=INK2,
                   linewidth=1.5, zorder=4, label="Telematics offline (usage understated)" if not shown_off else None)
        shown_off = True
ax.set_yticks(range(len(order)), [f"{names[d]}" for d in order])
ax.invert_yaxis()
ax.set_xlim(-3, 103)
ax.set_xlabel("Share of available working days the ute was used (%)")
ax.set_title("Eagle Farm runs 20 utes; its busiest days need 15")
ax.grid(axis="y", visible=False)
ax.legend(loc="upper left", bbox_to_anchor=(0, -0.14), ncol=3, frameon=False, fontsize=9)
fig.savefig(IMG / "ute_utilisation_by_depot.png")
plt.close(fig)

# ---------------------------------------------------------------------------
# 2. Fuel card exceptions and reconciliation against engine data
# ---------------------------------------------------------------------------
exc = q("""
    SELECT transaction_id, card_number, vehicle_id, vehicle_class, home_depot, transaction_ts, site_town,
           product, litres, tank_capacity_l, amount, km_from_home_depot, exception_reasons, exception_count
    FROM fact_fuel_txn WHERE exception_count > 0 ORDER BY vehicle_id, transaction_ts
""")
per_card = exc.groupby(["card_number", "vehicle_id"]).agg(
    flagged_txns=("transaction_id", "count"), flagged_amount=("amount", "sum"),
    rules=("exception_reasons", lambda s: "; ".join(sorted(set(", ".join(s).split(", ")))))).reset_index()

# Reconciliation: litres bought on the card vs litres the engine reports burning
recon = q("""
    WITH card AS (SELECT vehicle_id, sum(litres) AS card_litres FROM fact_fuel_txn GROUP BY 1),
         ecu  AS (SELECT vehicle_id, sum(ecu_fuel_l) AS ecu_litres,
                         bool_or(device_offline_suspected) AS device_offline
                  FROM fact_vehicle_day GROUP BY 1)
    SELECT vehicle_id, card_litres, ecu_litres, device_offline,
           card_litres / nullif(ecu_litres, 0) - 1 AS card_vs_engine
    FROM card JOIN ecu USING (vehicle_id)
""")
per_card = per_card.merge(recon[["vehicle_id", "card_vs_engine"]], how="left")
# Priority: a pattern on one card, confirmed by the engine data, is worth a conversation.
# A single exception is usually a missed telematics upload or a one-off.
offline = recon[recon.device_offline].vehicle_id
per_card["priority"] = np.select(
    [per_card.vehicle_id.isin(offline),
     (per_card.flagged_txns >= 2) & (per_card.card_vs_engine > 0.05),
     (per_card.flagged_txns >= 3) | (per_card.card_vs_engine > 0.05)],
    ["Check telematics device first (engine data incomplete)",
     "High: repeated + litres not burnt by the engine", "Medium: repeated or litres gap"],
    "Low: one-off, check and close")
rank = {"H": 0, "M": 1, "C": 2, "L": 3}
per_card = per_card.sort_values(["priority", "flagged_amount"], key=lambda c: c.str[0].map(rank) if c.name == "priority" else -c)
per_card.round(3).to_csv(OUT / "fuel_card_review.csv", index=False)
exc.to_csv(OUT / "fuel_exceptions_detail.csv", index=False)

high = per_card[per_card.priority.str.startswith("High")]
recon_flag = recon[(recon.card_vs_engine > 0.05) & ~recon.device_offline].sort_values("card_vs_engine", ascending=False)
findings["fuel"] = {
    "transactions": int(q("SELECT count(*) n FROM fact_fuel_txn").n[0]),
    "flagged_txns": int(len(exc)),
    "flagged_amount": round(float(exc.amount.sum())),
    "flagged_cards": int(per_card.card_number.nunique()),
    "high_priority_cards": high.vehicle_id.tolist(),
    "high_priority_amount": round(float(high.flagged_amount.sum())),
    "high_priority_share": round(float(high.flagged_amount.sum() / exc.amount.sum()), 3),
    "low_priority_cards": int((per_card.priority.str.startswith("Low")).sum()),
    "vehicles_card_above_engine_5pct": recon_flag.vehicle_id.tolist(),
    "fleet_card_vs_engine": round(float(recon[~recon.device_offline].card_litres.sum()
                                       / recon[~recon.device_offline].ecu_litres.sum() - 1), 4),
    "duplicates_removed": int(q("SELECT count(*) n FROM silver_fuel_duplicates").n[0]),
    "duplicates_amount": round(float(q("SELECT sum(CAST(amount AS DOUBLE)) a FROM silver_fuel_duplicates").a[0])),
}

# Chart: flagged dollars by card, split by rule
rule_cols = {"Over tank capacity": ORANGE, "Wrong fuel product": BLUE,
             "Vehicle not used that day": AQUA, "Over 100 km from base": YELLOW}
top = per_card.sort_values("flagged_amount", ascending=False).head(10).vehicle_id.tolist()
exc["first_rule"] = exc.exception_reasons.str.split(", ").str[0]
mat = exc[exc.vehicle_id.isin(top)].pivot_table(index="vehicle_id", columns="first_rule", values="amount",
                                                aggfunc="sum").reindex(top[::-1]).fillna(0)
fig, ax = plt.subplots(figsize=(8, 4.4))
left = np.zeros(len(mat))
for rule, col in rule_cols.items():
    if rule in mat:
        ax.barh(mat.index, mat[rule], left=left, color=col, height=0.62, label=rule,
                edgecolor="white", linewidth=1.5)
        left += mat[rule].values
for i, v in enumerate(mat.index):
    n = int(per_card.loc[per_card.vehicle_id == v, "flagged_txns"].iloc[0])
    ax.text(left[i] + 60, i, f"{n} txn", va="center", fontsize=8.5, color=INK2)
ax.set_xlabel("Flagged fuel card spend, Dec 2025 to Nov 2026 ($)")
ax.set_title("Over-capacity fills on two tipper cards are the largest flagged amounts")
ax.grid(axis="y", visible=False)
ax.legend(frameon=False, fontsize=8.5, loc="lower right")
fig.savefig(IMG / "fuel_card_exceptions.png")
plt.close(fig)

# ---------------------------------------------------------------------------
# 3. Vehicles using more fuel than their own history: early fault detection
# ---------------------------------------------------------------------------
# Weekly driving L/100 km from engine data, with idle and PTO fuel taken out.
# Baseline = the vehicle's median from 8 to 20 weeks earlier, so the rule only uses
# past data and could run every Monday. Alert = 4 weeks in a row more than 8% above baseline.
wk = q("""
    SELECT vd.vehicle_id, v.class_label, v.home_depot, date_trunc('week', vd.calendar_date) AS week,
           sum(vd.distance_km) AS km,
           sum(vd.ecu_fuel_l - vd.idle_hours * c.idle_burn_lph - vd.pto_hours * c.pto_burn_lph) AS drive_l
    FROM fact_vehicle_day vd JOIN dim_vehicle v USING (vehicle_id) JOIN ref_class c USING (vehicle_class)
    GROUP BY ALL HAVING sum(vd.distance_km) >= 250
    ORDER BY 1, 4
""")
wk["l100"] = wk.drive_l / wk.km * 100
parts = []
for v, g in wk.groupby("vehicle_id"):
    g = g.copy()
    g["baseline"] = [g[(g.week >= t - pd.Timedelta(weeks=20)) & (g.week <= t - pd.Timedelta(weeks=8))].l100.median()
                     if len(g[(g.week >= t - pd.Timedelta(weeks=20)) & (g.week <= t - pd.Timedelta(weeks=8))]) >= 6
                     else np.nan for t in g.week]
    parts.append(g)
wk = pd.concat(parts)
wk["index"] = wk.l100 / wk.baseline
wk["high"] = wk["index"] > 1.08
wk["run"] = wk.groupby("vehicle_id").high.transform(lambda s: s.rolling(4).sum())
alerts = wk[wk.run >= 4].groupby("vehicle_id").week.min().rename("alert_week").reset_index()
wo = q("SELECT vehicle_id, opened_date, description FROM fact_work_order WHERE wo_type = 'Unplanned repair'")
rows = []
for a in alerts.itertuples():
    g = wk[wk.vehicle_id == a.vehicle_id]
    base = g[g.week == a.alert_week].baseline.iloc[0]
    # first week of the high run that triggered the alert
    start = a.alert_week - pd.Timedelta(weeks=3)
    fix = wo[(wo.vehicle_id == a.vehicle_id) & (pd.to_datetime(wo.opened_date) >= start)
             & wo.description.str.contains("fuel", case=False)]
    fix_date = pd.to_datetime(fix.opened_date).min() if len(fix) else pd.NaT
    end = fix_date if pd.notna(fix_date) else g.week.max() + pd.Timedelta(days=6)
    run = g[(g.week >= start) & (g.week < end)]
    excess_l = float(((run.l100 - base).clip(lower=0) * run.km / 100).sum())
    weekly_excess = excess_l / max(len(run), 1)
    # Hold the baseline at its pre-alert level until the repair, otherwise a fault that is
    # never fixed slowly becomes the new normal
    hold = (wk.vehicle_id == a.vehicle_id) & (wk.week >= start)
    if pd.notna(fix_date):
        hold &= wk.week < fix_date
    wk.loc[hold, "baseline"] = base
    wk.loc[hold, "index"] = wk.loc[hold, "l100"] / base
    rows.append(dict(vehicle_id=a.vehicle_id, class_label=g.class_label.iloc[0], depot=g.home_depot.iloc[0],
                     baseline_l100=round(base, 1), recent_l100=round(run.l100.tail(4).mean(), 1),
                     uplift=round(run.l100.tail(4).mean() / base - 1, 3),
                     high_since=start.date(), alert_week=a.alert_week.date(),
                     repaired=fix_date.date() if pd.notna(fix_date) else "Not yet",
                     weeks_running_high=len(run), excess_litres=round(excess_l),
                     excess_cost=round(excess_l * price),
                     annualised_cost_if_unfixed=round(weekly_excess * 48 * price)))
fault = pd.DataFrame(rows).sort_values("high_since")
fault.to_csv(OUT / "fuel_efficiency_alerts.csv", index=False)
open_faults = fault[fault.repaired == "Not yet"]
findings["faults"] = {
    "alerts": fault.vehicle_id.tolist(),
    "open": open_faults.vehicle_id.tolist(),
    "excess_cost_to_date": round(float(fault.excess_cost.sum())),
    "open_annualised_cost": round(float(open_faults.annualised_cost_if_unfixed.sum())),
    "detail": fault.astype(str).to_dict("records"),
}

# Chart: weekly fuel index for alerted vehicles
fig, axes = plt.subplots(1, len(fault), figsize=(3.1 * len(fault), 3.3), sharey=True)
axes = np.atleast_1d(axes)
for ax, r in zip(axes, fault.itertuples()):
    g = wk[wk.vehicle_id == r.vehicle_id]
    ax.axhspan(0.6, 1.08, color="#f3f3f3", zorder=0)
    ax.axhline(1.08, color=INK2, lw=1, ls=(0, (3, 3)))
    ax.plot(g.week, g["index"], color=BLUE, lw=2, zorder=3)
    ax.axvline(pd.Timestamp(r.alert_week), color=ORANGE, lw=1.5)
    ax.text(pd.Timestamp(r.alert_week), 1.30, " alert", color=INK2, fontsize=8.5, va="top")
    if r.repaired != "Not yet":
        ax.axvline(pd.Timestamp(r.repaired), color=AQUA, lw=1.5)
        ax.text(pd.Timestamp(r.repaired), 1.25, " repaired", color=INK2, fontsize=8.5, va="top")
    ax.set_title(f"{r.vehicle_id} · {r.class_label}", fontsize=10)
    ax.set_ylim(0.8, 1.32)
    ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%b"))
    ax.tick_params(axis="x", labelsize=8)
    ax.grid(axis="x", visible=False)
axes[0].set_ylabel("Fuel use vs own baseline")
fig.suptitle("Engine data flagged rising fuel use weeks before (or without) a workshop visit",
             x=0.01, ha="left", fontweight="bold", fontsize=12)
fig.tight_layout()
fig.savefig(IMG / "fuel_efficiency_alerts.png")
plt.close(fig)

# ---------------------------------------------------------------------------
# 4. Idling
# ---------------------------------------------------------------------------
idle = q("""
    SELECT vd.vehicle_id, v.vehicle_class, v.class_label, c.idle_burn_lph,
           sum(vd.idle_hours) AS idle_h, sum(vd.engine_hours - vd.pto_hours) AS run_h
    FROM fact_vehicle_day vd JOIN dim_vehicle v USING (vehicle_id) JOIN ref_class c USING (vehicle_class)
    GROUP BY ALL HAVING sum(vd.engine_hours) > 50
""")
idle["idle_share"] = idle.idle_h / idle.run_h
idle["idle_litres"] = idle.idle_h * idle.idle_burn_lph
# Target: every vehicle idles no more than the best quarter of its class already does
target = idle.groupby("vehicle_class").idle_share.transform(lambda s: s.quantile(0.25))
idle["saving_litres"] = ((idle.idle_share - target).clip(lower=0) * idle.run_h * idle.idle_burn_lph)
by_class = idle.groupby("class_label").agg(vehicles=("vehicle_id", "count"), idle_hours=("idle_h", "sum"),
                                           idle_litres=("idle_litres", "sum"),
                                           median_idle_share=("idle_share", "median"),
                                           saving_litres=("saving_litres", "sum")).reset_index()
by_class["idle_cost"] = by_class.idle_litres * price
by_class["saving_cost"] = by_class.saving_litres * price
by_class.round(2).to_csv(OUT / "idle_by_class.csv", index=False)
IDLE_POLICY_CUT = 0.25  # assumed effect of an engine-off policy + idle alerts; to be tested in a pilot
findings["idle"] = {
    "policy_cut_assumed": IDLE_POLICY_CUT,
    "policy_saving_cost": round(float(idle.idle_litres.sum() * IDLE_POLICY_CUT * price)),
    "policy_saving_co2_t": round(float(idle.idle_litres.sum() * IDLE_POLICY_CUT * CO2_KG_PER_L / 1000), 1),
    "idle_share_p25": round(float(idle.idle_share.quantile(0.25)), 3),
    "idle_share_p75": round(float(idle.idle_share.quantile(0.75)), 3),
    "idle_hours": round(float(idle.idle_h.sum())),
    "idle_share": round(float(idle.idle_h.sum() / idle.run_h.sum()), 3),
    "idle_litres": round(float(idle.idle_litres.sum())),
    "idle_cost": round(float(idle.idle_litres.sum() * price)),
    "idle_co2_t": round(float(idle.idle_litres.sum() * CO2_KG_PER_L / 1000), 1),
    "saving_litres": round(float(idle.saving_litres.sum())),
    "saving_cost": round(float(idle.saving_litres.sum() * price)),
    "saving_co2_t": round(float(idle.saving_litres.sum() * CO2_KG_PER_L / 1000), 1),
}

# ---------------------------------------------------------------------------
# 5. Driver behaviour
# ---------------------------------------------------------------------------
drv = q("""
    SELECT driver_id, any_value(d.home_depot) AS depot, sum(distance_km) AS km,
           sum(harsh_brake_events) AS harsh_brake, sum(harsh_accel_events) AS harsh_accel,
           sum(speeding_events) AS speeding, sum(idle_hours) / sum(engine_hours - pto_hours) AS idle_share
    FROM fact_vehicle_day JOIN dim_driver d USING (driver_id)
    WHERE driver_id IS NOT NULL GROUP BY 1
""")
drv = drv[drv.km >= 2000].copy()
drv["events_per_100km"] = (drv.harsh_brake + drv.harsh_accel + drv.speeding) / drv.km * 100
drv["speeding_per_100km"] = drv.speeding / drv.km * 100
fleet_rate = (drv.harsh_brake + drv.harsh_accel + drv.speeding).sum() / drv.km.sum() * 100
drv["vs_fleet"] = drv.events_per_100km / fleet_rate
drv = drv.sort_values("events_per_100km", ascending=False)
drv["coaching"] = np.where(drv.vs_fleet >= 2, "Priority coaching", np.where(drv.vs_fleet >= 1.4, "Monitor", ""))
drv.round(3).to_csv(OUT / "driver_scorecard.csv", index=False)
coach = drv[drv.coaching == "Priority coaching"]
total_events = (drv.harsh_brake + drv.harsh_accel + drv.speeding).sum()
findings["drivers"] = {
    "drivers_scored": int(len(drv)),
    "fleet_events_per_100km": round(float(fleet_rate), 2),
    "priority_coaching": int(len(coach)),
    "priority_share_of_events": round(float((coach.harsh_brake + coach.harsh_accel + coach.speeding).sum()
                                            / total_events), 3),
    "priority_share_of_km": round(float(coach.km.sum() / drv.km.sum()), 3),
    "priority_share_of_speeding": round(float(coach.speeding.sum() / drv.speeding.sum()), 3),
    "untagged_trip_share": round(float(q("""SELECT avg((driver_id IS NULL)::INT) s
                                           FROM fact_vehicle_day WHERE is_used""").s[0]), 3),
}

# ---------------------------------------------------------------------------
# 6. Maintenance: planned vs unplanned, on-time servicing, replacement
# ---------------------------------------------------------------------------
mix = q("""
    SELECT work_category, count(*) AS work_orders, sum(total_cost) AS cost, sum(downtime_days) AS downtime_days
    FROM fact_work_order GROUP BY 1
""")
svc = q("""
    SELECT home_depot, count(*) AS services, avg(is_late::INT) AS late_share,
           any_value(provider) AS provider
    FROM fact_service_event GROUP BY 1 ORDER BY late_share DESC
""")
svc.round(3).to_csv(OUT / "service_compliance_by_depot.csv", index=False)

# Service forecast: when will each vehicle next be due, on its current run rate?
# Gives the workshop (and Toowoomba's external provider) a booking list in advance.
forecast = q("""
    WITH last_svc AS (
        SELECT vehicle_id, max(opened_date) AS last_service_date, arg_max(odometer_km, opened_date) AS last_service_odo
        FROM fact_work_order WHERE wo_type = 'Scheduled service' GROUP BY 1),
    run_rate AS (
        SELECT vehicle_id, sum(distance_km) / 56 AS km_per_day, max(odometer_end_km) AS odo_now
        FROM fact_vehicle_day WHERE calendar_date > DATE '2026-11-30' - 56 GROUP BY 1),
    odo AS (SELECT vehicle_id, max(odometer_end_km) AS odo_latest FROM fact_vehicle_day GROUP BY 1)
    SELECT v.vehicle_id, v.class_label, v.depot_name, l.last_service_date,
           round(coalesce(r.odo_now, o.odo_latest) - l.last_service_odo) AS km_since_service,
           round(r.km_per_day, 1) AS km_per_calendar_day,
           l.last_service_date + CAST(round(v.service_interval_months * 30.4) AS INTEGER) AS due_by_time,
           CASE WHEN r.km_per_day > 0 THEN DATE '2026-11-30' + CAST(greatest(0, round(
               (v.service_interval_km - (coalesce(r.odo_now, o.odo_latest) - l.last_service_odo)) / r.km_per_day))
               AS INTEGER) END AS due_by_km
    FROM dim_vehicle v JOIN last_svc l USING (vehicle_id)
    LEFT JOIN run_rate r USING (vehicle_id) LEFT JOIN odo o USING (vehicle_id)
""")
forecast["next_due"] = forecast[["due_by_time", "due_by_km"]].min(axis=1)
forecast["days_until_due"] = (pd.to_datetime(forecast.next_due) - pd.Timestamp("2026-11-30")).dt.days
forecast = forecast.sort_values("next_due")
forecast.to_csv(OUT / "service_forecast.csv", index=False)

# Running cost per km by vehicle: maintenance + fuel
veh_cost = q("""
    WITH m AS (SELECT vehicle_id, sum(total_cost) AS maint FROM fact_work_order GROUP BY 1),
         f AS (SELECT vehicle_id, sum(amount) AS fuel FROM fact_fuel_txn WHERE exception_count = 0 GROUP BY 1),
         k AS (SELECT vehicle_id, sum(distance_km) AS km,
                      count(*) FILTER (WHERE in_workshop AND is_working_day) AS workshop_days
               FROM fact_vehicle_day GROUP BY 1)
    SELECT v.vehicle_id, v.class_label, v.vehicle_class, v.depot_name, v.age_years, v.make_model,
           coalesce(m.maint, 0) AS maint_cost, coalesce(f.fuel, 0) AS fuel_cost, k.km, k.workshop_days
    FROM dim_vehicle v LEFT JOIN m USING (vehicle_id) LEFT JOIN f USING (vehicle_id) JOIN k USING (vehicle_id)
""")
veh_cost = veh_cost[veh_cost.km >= 3000].copy()
veh_cost["maint_per_km"] = veh_cost.maint_cost / veh_cost.km
veh_cost["class_median_maint_per_km"] = veh_cost.groupby("vehicle_class").maint_per_km.transform("median")
veh_cost["vs_class"] = veh_cost.maint_per_km / veh_cost.class_median_maint_per_km
age_band = veh_cost.assign(age_band=pd.cut(veh_cost.age_years, [-1, 3, 7, 20], labels=["0-3 yrs", "4-7 yrs", "8+ yrs"]))
age_tbl = age_band.groupby(["class_label", "age_band"], observed=True).apply(
    lambda g: pd.Series({"vehicles": len(g), "maint_per_km": g.maint_cost.sum() / g.km.sum()})).reset_index()
age_tbl.round(3).to_csv(OUT / "maintenance_cost_by_age.csv", index=False)
replace = veh_cost[(veh_cost.age_years >= 8) & (veh_cost.vs_class >= 1.5)].sort_values("vs_class", ascending=False)
replace.round(3).to_csv(OUT / "replacement_watchlist.csv", index=False)

m = mix.set_index("work_category")
twb = svc[svc.home_depot == "TWB"].iloc[0]
others = svc[svc.home_depot != "TWB"]
findings["maintenance"] = {
    "planned_cost_share": round(float(m.loc["Planned", "cost"] / m.cost.sum()), 3),
    "unplanned_jobs": int(m.loc["Unplanned", "work_orders"]),
    "unplanned_cost": round(float(m.loc["Unplanned", "cost"])),
    "unplanned_downtime_days": int(m.loc["Unplanned", "downtime_days"]),
    "late_service_share_twb": round(float(twb.late_share), 3),
    "late_service_share_others": round(float((others.late_share * others.services).sum() / others.services.sum()), 3),
    "services_due_next_30_days": int((forecast.days_until_due <= 30).sum()),
    "services_already_overdue": int((forecast.days_until_due <= 0).sum()),
    "replacement_watchlist": replace.vehicle_id.tolist(),
    "maint_per_km_by_age": age_tbl.round(3).astype(str).to_dict("records"),
}

# ---------------------------------------------------------------------------
# Opportunity summary
# ---------------------------------------------------------------------------
summary = pd.DataFrame([
    dict(lever="Dispose of surplus utes", annual_saving=findings["rightsizing"]["annual_holding_saving"],
         one_off=findings["rightsizing"]["one_off_resale"], confidence="High",
         basis=f"{findings['rightsizing']['surplus_vehicles']} vehicles above peak demand; holding cost per class"),
    dict(lever="Hire instead of own for peak-only trucks", annual_saving=findings["rightsizing"]["hire_switch_saving"],
         one_off=0, confidence="Medium", basis="Owning cost vs dry hire on the days used; hire rates to be quoted"),
    dict(lever="Repair vehicles with open fuel alerts", annual_saving=findings["faults"]["open_annualised_cost"],
         one_off=0, confidence="High", basis="Excess litres vs the vehicle's own baseline, annualised"),
    dict(lever="Engine-off policy to cut idling by 25%", annual_saving=findings["idle"]["policy_saving_cost"],
         one_off=0, confidence="Low", basis="Assumed 25% cut; to be tested in a one-depot pilot"),
    dict(lever="Stop flagged fuel card spend", annual_saving=findings["fuel"]["high_priority_amount"],
         one_off=0, confidence="Medium", basis="High-priority cards only; subject to investigation outcome"),
])
summary.to_csv(OUT / "opportunity_summary.csv", index=False)
findings["opportunity"] = {
    "annual_total": round(float(summary.annual_saving.sum())),
    "one_off_total": round(float(summary.one_off.sum())),
    "share_of_tco": round(float(summary.annual_saving.sum() / findings["totals"]["total_cost_of_ownership"]), 3),
}

fig, ax = plt.subplots(figsize=(8, 3.4))
s = summary.sort_values("annual_saving")
ax.barh(s.lever, s.annual_saving / 1000, color=BLUE, height=0.6)
for i, v in enumerate(s.annual_saving):
    ax.text(v / 1000 + 1, i, f"\\${v / 1000:,.0f}k", va="center", fontsize=9, color=INK)
ax.set_xlabel("Estimated annual saving ($k)")
ax.set_title(f"\\${summary.annual_saving.sum() / 1000:,.0f}k a year across five levers, "
             f"plus \\${summary.one_off.sum() / 1000:,.0f}k one-off from vehicle sales")
ax.grid(axis="y", visible=False)
ax.set_xlim(0, s.annual_saving.max() / 1000 * 1.18)
fig.savefig(IMG / "opportunity_summary.png")
plt.close(fig)

Path(OUT / "findings.json").write_text(json.dumps(findings, indent=2, default=str))
print(json.dumps(findings, indent=2, default=str))
