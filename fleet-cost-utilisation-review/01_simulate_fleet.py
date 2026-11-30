"""
Step 1: simulate 12 months of operational data for a mixed service fleet.

Real telematics and fuel card data is commercially sensitive, so this project
uses a simulated fleet. The generator is built around how these systems behave
in practice, including the problems an analyst has to deal with:

- telematics only reports days a vehicle moved, and some devices go offline
- engine-reported fuel use (from the ECU) carries a small measurement error
- the fuel card feed is keyed by card and rego (typed inconsistently), not vehicle ID
- odometers on fuel transactions are keyed in by drivers and contain typos
- the card provider occasionally sends duplicate transactions
- services slip when a depot has no workshop of its own
- a few vehicles develop faults that only show up as higher fuel use
- a small number of fuel card transactions don't match how the vehicle was used

Business rules and costs live in ref/. Output goes to data/raw/ as the CSV
extracts a fleet team would receive from each system.

Period: 1 Dec 2025 to 30 Nov 2026. Seeded, so every run gives the same data.
"""
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20261201
START, END = date(2025, 12, 1), date(2026, 11, 30)
RAW = Path("data/raw")
REF = Path("ref")
rng = np.random.default_rng(SEED)

depots = pd.read_csv(REF / "depots.csv")
sites = pd.read_csv(REF / "fuel_sites.csv")
classes = pd.read_csv(REF / "class_assumptions.csv").set_index("vehicle_class")

# ---------------------------------------------------------------------------
# Fleet register
# ---------------------------------------------------------------------------
FLEET_MIX = {  # vehicles per depot and class
    "BNE": {"UTE": 20, "LTK": 7, "TIP": 6, "WTC": 2, "SVC": 3},
    "IPS": {"UTE": 12, "LTK": 4, "TIP": 4, "WTC": 2, "SVC": 2},
    "YAT": {"UTE": 12, "LTK": 4, "TIP": 3, "WTC": 2, "SVC": 2},
    "SCS": {"UTE": 10, "LTK": 4, "TIP": 2, "WTC": 1, "SVC": 2},
    "TWB": {"UTE": 10, "LTK": 3, "TIP": 3, "WTC": 1, "SVC": 1},
}
MODELS = {
    "UTE": [("Toyota HiLux SR 4x4", 80), ("Ford Ranger XL 4x4", 80), ("Isuzu D-Max SX 4x4", 76)],
    "LTK": [("Isuzu NPR 45-155 tipper", 100), ("Hino 300 616 tipper", 100)],
    "TIP": [("Isuzu FVZ 260-300 tipper", 300), ("Kenworth T410 tipper", 400)],
    "WTC": [("Isuzu FVZ 12kL water cart", 300)],
    "SVC": [("Hino 500 FD crane body", 200)],
}
# Typical working-day km and share of demand on an average day
DAILY_KM = {"UTE": 115, "LTK": 95, "TIP": 210, "WTC": 75, "SVC": 105}
DEMAND_SHARE = {"UTE": 0.70, "LTK": 0.68, "TIP": 0.78, "WTC": 0.62, "SVC": 0.72}
# Brisbane and Sunshine Coast hold more utes than their workload needs
DEPOT_DEMAND_ADJ = {("BNE", "UTE"): 0.80, ("SCS", "UTE"): 0.85, ("TWB", "LTK"): 0.85,
                    ("IPS", "TIP"): 0.88, ("BNE", "LTK"): 0.90}
IDLE_FRAC = {"UTE": 0.16, "LTK": 0.20, "TIP": 0.27, "WTC": 0.22, "SVC": 0.24}
PTO_HRS = {"UTE": 0.0, "LTK": 0.0, "TIP": 0.0, "WTC": 2.2, "SVC": 1.4}
AVG_SPEED = {"UTE": 48, "LTK": 42, "TIP": 45, "WTC": 30, "SVC": 40}

letters = list("ABCDEFGHJKLMNPRSTUVWXYZ")
vehicles, used_regos = [], set()
vid = 0
for dep, mix in FLEET_MIX.items():
    for cls, n in mix.items():
        for _ in range(n):
            vid += 1
            while True:
                rego = f"{rng.integers(100, 999)} {''.join(rng.choice(letters, 3))}"
                if rego not in used_regos:
                    used_regos.add(rego)
                    break
            model, tank = MODELS[cls][rng.integers(len(MODELS[cls]))]
            # Heavy vehicles are kept longer than utes
            max_age = {"UTE": 7, "LTK": 10, "TIP": 13, "WTC": 12, "SVC": 11}[cls]
            age = int(rng.integers(0, max_age + 1))
            acq = date(2025 - age, int(rng.integers(1, 13)), int(rng.integers(1, 28)))
            vehicles.append(dict(
                vehicle_id=f"FL-{vid:03d}", rego=rego, vehicle_class=cls, make_model=model,
                build_year=acq.year, acquired_date=acq.isoformat(), home_depot=dep,
                fuel_type="Diesel", tank_capacity_l=tank,
                start_odometer_km=int(age * DAILY_KM[cls] * 230 * rng.uniform(0.7, 1.2) + rng.integers(50, 3000)),
            ))
veh = pd.DataFrame(vehicles)
veh["age_years"] = 2026 - veh["build_year"]

# Vehicles nobody chooses: an older unit kept "just in case" plus random preference.
# Lower score = picked first. Newer vehicles get picked first.
veh["pick_score"] = veh["age_years"] * 0.35 + rng.normal(0, 1.0, len(veh))
for v in ["FL-018", "FL-019", "FL-052", "FL-086"]:  # spares that sit in the yard
    veh.loc[veh.vehicle_id == v, "pick_score"] += 6

# Mechanical faults that show up as higher fuel use, on vehicles that are in regular work
# (start date, uplift, date fixed or None if still open)
def busy_vehicle(dep, cls, rank=1):
    g = veh[(veh.home_depot == dep) & (veh.vehicle_class == cls)].sort_values("pick_score")
    return g.vehicle_id.iloc[rank]


fuel_fault = {
    busy_vehicle("BNE", "LTK"): (date(2026, 3, 16), 0.17, date(2026, 6, 22)),  # injector, fixed
    busy_vehicle("IPS", "UTE"): (date(2026, 6, 1), 0.15, None),                # still open
    busy_vehicle("SCS", "UTE"): (date(2026, 8, 10), 0.19, None),               # still open
    busy_vehicle("IPS", "TIP"): (date(2026, 1, 19), 0.14, date(2026, 4, 13)),  # DPF, fixed
}
first_fixed = next(iter(fuel_fault))

# Telematics device faults: two busy vehicles stop reporting for weeks while still working
device_fault = {
    busy_vehicle("BNE", "UTE", 2): (date(2026, 5, 4), date(2026, 8, 28)),
    busy_vehicle("YAT", "UTE", 3): (date(2026, 2, 9), date(2026, 4, 30)),
}

# ---------------------------------------------------------------------------
# Drivers
# ---------------------------------------------------------------------------
drivers = []
did = 0
for dep, mix in FLEET_MIX.items():
    n = int(round(sum(mix.values()) * 0.92))
    for _ in range(n):
        did += 1
        drivers.append(dict(driver_id=f"D{did:03d}", home_depot=dep,
                            start_date=(date(2026, 1, 1) - timedelta(days=int(rng.integers(60, 3600)))).isoformat(),
                            style=float(np.clip(rng.lognormal(0, 0.33), 0.5, 3.5))))
drv = pd.DataFrame(drivers)
# A handful of high-risk drivers
risky = rng.choice(drv.index, 7, replace=False)
drv.loc[risky, "style"] = rng.uniform(2.2, 3.2, len(risky))
drv_style = drv.set_index("driver_id")["style"].to_dict()

# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------
PUBLIC_HOLIDAYS = {date(2025, 12, 25), date(2025, 12, 26), date(2026, 1, 1), date(2026, 1, 26),
                   date(2026, 4, 3), date(2026, 4, 4), date(2026, 4, 6), date(2026, 5, 4),
                   date(2026, 8, 12), date(2026, 10, 5)}
days = [START + timedelta(d) for d in range((END - START).days + 1)]


def demand_factor(d: date, cls: str) -> float:
    if d in PUBLIC_HOLIDAYS:
        return 0.0
    f = 1.0
    if d.weekday() == 6:
        return 0.0
    if d.weekday() == 5:
        f = 0.12
    if date(2025, 12, 22) <= d <= date(2026, 1, 9):  # Christmas shutdown
        f *= 0.15
    if d.month in (1, 2, 3):  # wet season slows civil work
        f *= 0.90 if cls != "WTC" else 0.55
    if cls == "WTC" and d.month in (7, 8, 9, 10):  # dust suppression in the dry
        f *= 1.20
    return f


# Weekly diesel price (pump, inc GST) with drift and noise; regional sites cost more
weeks = pd.date_range(START, END + timedelta(7), freq="W-MON")
walk = np.cumsum(rng.normal(0, 0.015, len(weeks)))
diesel_week = 1.96 + 0.06 * np.sin(np.arange(len(weeks)) / 52 * 2 * np.pi + 1.2) + walk - walk.mean()
price_lookup = dict(zip([w.date() for w in weeks], diesel_week))


def diesel_price(d: date, zone: str) -> float:
    monday = d - timedelta(d.weekday())
    p = price_lookup.get(monday, 1.96) + rng.normal(0, 0.03)
    return round(p + (0.05 if zone == "regional" else 0.0), 3)


def haversine(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


dep_xy = depots.set_index("depot_code")[["lat", "lon"]].to_dict("index")
local_sites = {}
for dep, xy in dep_xy.items():
    d = haversine(xy["lat"], xy["lon"], sites.lat.values, sites.lon.values)
    local = sites[d < 75].copy()
    local["dist"] = d[d < 75]
    local_sites[dep] = local

# ---------------------------------------------------------------------------
# Daily simulation
# ---------------------------------------------------------------------------
state = {v.vehicle_id: dict(odo=v.start_odometer_km, fuel=v.tank_capacity_l * rng.uniform(0.5, 0.9),
                            last_service_odo=v.start_odometer_km - int(rng.integers(0, 12000)),
                            last_service_date=START - timedelta(int(rng.integers(0, 150))),
                            last_tyre_odo=v.start_odometer_km - int(rng.integers(0, 35000)),
                            workshop_until=None, service_due_since=None,
                            primary_driver=None)
         for v in veh.itertuples()}
# Primary drivers for utes (most utes are allocated to a person)
for dep in FLEET_MIX:
    pool = list(drv[drv.home_depot == dep].driver_id)
    rng.shuffle(pool)
    for v in veh[(veh.home_depot == dep) & (veh.vehicle_class == "UTE")].vehicle_id:
        if pool:
            state[v]["primary_driver"] = pool.pop()

SERVICE_LAG = {"BNE": 7, "IPS": 9, "YAT": 6, "SCS": 10, "TWB": 26}  # mean days from due to booked
UNPLANNED_BASE = {"UTE": 0.0018, "LTK": 0.0027, "TIP": 0.0052, "WTC": 0.0045, "SVC": 0.0033}
UNPLANNED_COST = {"UTE": 950, "LTK": 1900, "TIP": 4800, "WTC": 3900, "SVC": 2600}
SERVICE_COST = {"UTE": 640, "LTK": 1150, "TIP": 2900, "WTC": 2300, "SVC": 1600}
TYRE_KM = {"UTE": 45000, "LTK": 50000, "TIP": 60000, "WTC": 60000, "SVC": 55000}
TYRE_COST = {"UTE": 1450, "LTK": 2300, "TIP": 6800, "WTC": 5400, "SVC": 3100}
REPAIRS = ["Brake pads and rotors", "Suspension bushes", "Alternator", "Hydraulic hose", "Electrical fault",
           "Cooling system leak", "Clutch", "Body damage repair", "Air conditioning", "Starter motor",
           "Tipper hoist ram seal", "Wheel bearing"]

tele_rows, fuel_rows, wo_rows = [], [], []
wo_id = 0
txn_id = 0
avail_drivers_by_depot = {dep: list(drv[drv.home_depot == dep].driver_id) for dep in FLEET_MIX}
veh_by_group = {k: g.sort_values("pick_score") for k, g in veh.groupby(["home_depot", "vehicle_class"])}
vinfo = veh.set_index("vehicle_id").to_dict("index")


def add_wo(v, d, wo_type, desc, cost, downtime, provider):
    global wo_id
    wo_id += 1
    parts = round(cost * rng.uniform(0.45, 0.7), 2)
    closed = d + timedelta(int(downtime))
    wo_rows.append(dict(wo_number=f"WO{wo_id:05d}", vehicle_id=v, opened_date=d.isoformat(),
                        closed_date=closed.isoformat() if closed <= END else "",
                        wo_type=wo_type, description=desc, odometer_km=int(state[v]["odo"]),
                        parts_cost=parts, labour_cost=round(cost - parts, 2), provider=provider))
    if downtime > 0:
        state[v]["workshop_until"] = d + timedelta(int(downtime))


def add_fuel(v, d, site_row, litres, product="Diesel", odo_override=None, hour=None):
    global txn_id
    txn_id += 1
    hr = hour if hour is not None else int(rng.integers(6, 18))
    ts = datetime(d.year, d.month, d.day, hr, int(rng.integers(0, 60)))
    price = diesel_price(d, site_row.price_zone)
    if product == "ULP 91":
        price = round(price - 0.12, 3)
    elif product == "Premium 98":
        price = round(price + 0.14, 3)
    odo = odo_override if odo_override is not None else int(state[v]["odo"])
    if rng.random() < 0.03:  # driver keying error
        odo = int(str(odo)[:-1]) if rng.random() < 0.5 else odo + int(rng.choice([10000, -10000, 100000]))
    fuel_rows.append(dict(transaction_id=f"T{txn_id:06d}", card_number=card_of[v], rego=vinfo[v]["rego"],
                          transaction_ts=ts.isoformat(sep=" "), site_id=site_row.site_id,
                          site_town=site_row.site_town, product=product, litres=round(litres, 2),
                          unit_price=price, amount=round(litres * price, 2), odometer_entered=odo))


card_of = {v: f"7034 {rng.integers(1000, 9999)} {rng.integers(1000, 9999)} {i:04d}" for i, v in enumerate(veh.vehicle_id)}

for d in days:
    # Release vehicles from the workshop
    for v, s in state.items():
        if s["workshop_until"] is not None and d >= s["workshop_until"]:
            s["workshop_until"] = None
    rain = d.month in (1, 2, 3) and rng.random() < 0.22
    used_drivers = set()
    for (dep, cls), group in veh_by_group.items():
        f = demand_factor(d, cls) * DEPOT_DEMAND_ADJ.get((dep, cls), 1.0)
        if rain and cls in ("TIP", "LTK", "WTC"):
            f *= 0.35
        n_owned = len(group)
        need = int(np.clip(round(rng.normal(DEMAND_SHARE[cls] * f * n_owned, 0.08 * n_owned + 0.4)), 0, n_owned))
        available = [v for v in group.vehicle_id if state[v]["workshop_until"] is None]
        # Mostly pick by preference, with some shuffling
        available.sort(key=lambda v: vinfo[v]["pick_score"] + rng.normal(0, 0.8))
        chosen = available[:need]
        for v in chosen:
            s = state[v]
            # Driver
            drv_id = s["primary_driver"] if (s["primary_driver"] and s["primary_driver"] not in used_drivers
                                            and rng.random() < 0.85) else None
            if drv_id is None:
                options = [x for x in avail_drivers_by_depot[dep] if x not in used_drivers]
                drv_id = rng.choice(options) if options else rng.choice(avail_drivers_by_depot[dep])
            used_drivers.add(drv_id)
            style = drv_style[drv_id]
            # Refuel before the shift if the tank is low
            cap = vinfo[v]["tank_capacity_l"]
            if s["fuel"] < 0.35 * cap:
                local = local_sites[dep]
                site_row = local.sample(1, weights=1 / (local["dist"] + 8), random_state=int(rng.integers(1_000_000_000))).iloc[0]
                litres = min(cap - s["fuel"], cap) * rng.uniform(0.92, 1.0)
                add_fuel(v, d, site_row, litres, hour=int(rng.integers(5, 9)))
                s["fuel"] += litres
            # Distance, hours, events
            km = max(4.0, rng.lognormal(np.log(DAILY_KM[cls]), 0.45))
            if d.weekday() == 5:
                km *= 0.6
            drive_hrs = km / AVG_SPEED[cls] * rng.uniform(0.85, 1.15)
            idle_hrs = drive_hrs * IDLE_FRAC[cls] / (1 - IDLE_FRAC[cls]) * (0.6 + 0.4 * style) * rng.uniform(0.7, 1.3)
            pto = PTO_HRS[cls] * rng.uniform(0.3, 1.7) if PTO_HRS[cls] else 0.0
            age = vinfo[v]["age_years"]
            l100 = classes.loc[cls, "benchmark_l_per_100km"] * (1 + 0.007 * age) * (1 + 0.06 * (style - 1))
            if v in fuel_fault:
                f0, up, fixed = fuel_fault[v]
                if d >= f0 and (fixed is None or d < fixed):
                    l100 *= 1 + up
            litres_used = (km / 100 * l100 * rng.uniform(0.93, 1.07) + idle_hrs * classes.loc[cls, "idle_burn_lph"]
                           + pto * classes.loc[cls, "pto_burn_lph"])
            s["fuel"] = max(s["fuel"] - litres_used, 0.05 * cap)
            s["odo"] += km
            per100 = km / 100
            hb = rng.poisson(0.35 * per100 * style ** 1.6)
            ha = rng.poisson(0.25 * per100 * style ** 1.5)
            sp = rng.poisson(0.20 * per100 * style ** 2.0)
            report = True
            if v in device_fault and device_fault[v][0] <= d <= device_fault[v][1]:
                report = False
            if rng.random() < 0.006:  # occasional missed upload
                report = False
            if report:
                tele_rows.append(dict(vehicle_id=v, activity_date=d.isoformat(),
                                      driver_tag=drv_id if rng.random() > 0.025 else "",
                                      distance_km=round(km, 1), engine_hours=round(drive_hrs + idle_hrs + pto, 2),
                                      idle_hours=round(idle_hrs, 2), pto_hours=round(pto, 2),
                                      fuel_used_l=round(litres_used * rng.normal(1, 0.02), 1),
                                      harsh_brake_events=hb, harsh_accel_events=ha, speeding_events=sp,
                                      odometer_end_km=round(s["odo"], 1)))
            # Unplanned failures
            overdue = s["service_due_since"] is not None and (d - s["service_due_since"]).days > 10
            p = UNPLANNED_BASE[cls] * (1 + 0.11 * age) * (2.0 if overdue else 1.0)
            if rng.random() < p:
                cost = rng.lognormal(np.log(UNPLANNED_COST[cls]), 0.75)
                if rng.random() < 0.25:
                    add_wo(v, d, "Breakdown", f"Roadside breakdown - {rng.choice(REPAIRS).lower()}",
                           cost + rng.uniform(450, 1200), int(rng.integers(2, 9)), "External")
                else:
                    add_wo(v, d, "Unplanned repair", str(rng.choice(REPAIRS)), cost,
                           int(rng.integers(1, 6)), "Internal workshop" if dep != "TWB" else "External")
    # Service and tyre scheduling (all vehicles, used or not)
    for v, s in state.items():
        if s["workshop_until"] is not None:
            continue
        cls = vinfo[v]["vehicle_class"]
        dep = vinfo[v]["home_depot"]
        due = (s["odo"] - s["last_service_odo"] >= classes.loc[cls, "service_interval_km"]
               or (d - s["last_service_date"]).days >= 30.4 * classes.loc[cls, "service_interval_months"])
        if due and s["service_due_since"] is None:
            s["service_due_since"] = d
            s["service_book_date"] = d + timedelta(int(rng.exponential(SERVICE_LAG[dep])))
        if s["service_due_since"] is not None and d >= s["service_book_date"] and demand_factor(d, cls) > 0.5:
            add_wo(v, d, "Scheduled service", f"{classes.loc[cls, 'service_interval_km']:,} km service",
                   SERVICE_COST[cls] * rng.uniform(0.85, 1.35) * (1 + 0.03 * vinfo[v]["age_years"]), 1,
                   "Internal workshop" if dep != "TWB" else "External")
            s["last_service_odo"], s["last_service_date"], s["service_due_since"] = s["odo"], d, None
        if s["odo"] - s["last_tyre_odo"] >= TYRE_KM[cls]:
            add_wo(v, d, "Tyres", "Tyre replacement", TYRE_COST[cls] * rng.uniform(0.9, 1.2), 0, "External")
            s["last_tyre_odo"] = s["odo"]
    # Faults fixed in the workshop
    for v, (f0, up, fixed) in fuel_fault.items():
        if fixed == d:
            desc = "Injector replacement - high fuel use reported" if v == first_fixed else "DPF clean and EGR valve - high fuel use"
            add_wo(v, d, "Unplanned repair", desc, rng.uniform(2800, 4200), 2, "Internal workshop")

# ---------------------------------------------------------------------------
# Fuel card transactions that need a second look
# ---------------------------------------------------------------------------
tele = pd.DataFrame(tele_rows)
active = set(zip(tele.vehicle_id, tele.activity_date))
site_idx = sites.set_index("site_town")


def nonworking_days(v, n):
    pool = [d for d in days if (v, d.isoformat()) not in active and d.weekday() >= 5 and d not in PUBLIC_HOLIDAYS]
    return [pool[i] for i in rng.choice(len(pool), n, replace=False)]


# Pattern A: one ute card used for personal top-ups (ULP into a diesel ute, weekend fills)
for v, n_ulp, n_weekend in [("FL-012", 9, 7), ("FL-047", 6, 4)]:
    dep = vinfo[v]["home_depot"]
    local = local_sites[dep]
    for d in nonworking_days(v, n_weekend):
        add_fuel(v, d, local.sample(1, random_state=int(rng.integers(1_000_000_000))).iloc[0], rng.uniform(55, 78), hour=int(rng.integers(9, 16)))
    vt = tele[tele.vehicle_id == v].activity_date.sample(n_ulp, random_state=int(rng.integers(1_000_000_000)))
    for ds in vt:
        add_fuel(v, date.fromisoformat(ds), local.sample(1, random_state=int(rng.integers(1_000_000_000))).iloc[0],
                 rng.uniform(30, 52), product=str(rng.choice(["ULP 91", "Premium 98"])), hour=int(rng.integers(16, 20)))

# Pattern B: litres above the tank capacity (jerry cans or a second vehicle)
for v, n in [("FL-033", 6), ("FL-081", 4), ("FL-003", 2)]:
    cap = vinfo[v]["tank_capacity_l"]
    dep = vinfo[v]["home_depot"]
    for ds in tele[tele.vehicle_id == v].activity_date.sample(n, random_state=int(rng.integers(1_000_000_000))):
        add_fuel(v, date.fromisoformat(ds), local_sites[dep].sample(1, random_state=int(rng.integers(1_000_000_000))).iloc[0],
                 cap * rng.uniform(1.12, 1.45))

# Pattern C: fills far from where the vehicle worked
for v, town, n in [("FL-095", "Byron Bay", 3), ("FL-024", "Hervey Bay", 2), ("FL-012", "Stanthorpe", 2),
                   ("FL-066", "Dalby", 2), ("FL-110", "Tweed Heads", 2)]:
    for ds in tele[tele.vehicle_id == v].activity_date.sample(n, random_state=int(rng.integers(1_000_000_000))):
        add_fuel(v, date.fromisoformat(ds), site_idx.loc[[town]].reset_index().iloc[0], rng.uniform(55, 75)
                 if vinfo[v]["vehicle_class"] == "UTE" else rng.uniform(120, 180))

fuel = pd.DataFrame(fuel_rows)
# Duplicate transactions sent by the card provider (data issue, not a real purchase)
dups = fuel.sample(31, random_state=7).copy()
dups["transaction_id"] = [f"T{txn_id + i + 1:06d}" for i in range(len(dups))]
fuel = pd.concat([fuel, dups]).sort_values("transaction_ts").reset_index(drop=True)
# Rego is typed in by the card provider: inconsistent spacing and case
mask = rng.random(len(fuel)) < 0.18
fuel.loc[mask, "rego"] = fuel.loc[mask, "rego"].str.replace(" ", "")
mask = rng.random(len(fuel)) < 0.07
fuel.loc[mask, "rego"] = fuel.loc[mask, "rego"].str.lower()

# ---------------------------------------------------------------------------
# Work order data issues: a few credit notes and an open order
# ---------------------------------------------------------------------------
wo = pd.DataFrame(wo_rows)
credit = wo[wo.wo_type == "Unplanned repair"].sample(3, random_state=3).copy()
credit["wo_number"] = credit["wo_number"] + "-CR"
credit["description"] = "Credit note - warranty claim"
credit["parts_cost"] = -credit["parts_cost"]
credit["labour_cost"] = 0.0
wo = pd.concat([wo, credit]).sort_values(["opened_date", "wo_number"]).reset_index(drop=True)

# ---------------------------------------------------------------------------
# Write extracts
# ---------------------------------------------------------------------------
RAW.mkdir(parents=True, exist_ok=True)
veh_out = veh.drop(columns=["pick_score", "age_years"])
veh_out.to_csv(RAW / "fleet_register.csv", index=False)
drv.drop(columns=["style"]).to_csv(RAW / "drivers.csv", index=False)
pd.DataFrame({"card_number": list(card_of.values()), "vehicle_id": list(card_of.keys()),
              "card_status": "Active"}).to_csv(RAW / "fuel_cards.csv", index=False)
tele.to_csv(RAW / "telematics_daily.csv", index=False)
fuel.to_csv(RAW / "fuel_transactions.csv", index=False)
wo.to_csv(RAW / "work_orders.csv", index=False)

print(f"vehicles {len(veh_out)}, drivers {len(drv)}, telematics days {len(tele):,}, "
      f"fuel transactions {len(fuel):,}, work orders {len(wo):,}")
