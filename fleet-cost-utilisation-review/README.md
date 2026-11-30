# Fleet cost and utilisation review: a 122-vehicle service fleet in South East Queensland

![Annual savings by lever](images/opportunity_summary.png)

A civil and infrastructure services contractor runs 122 vehicles out of five depots: Eagle Farm, Bundamba (Ipswich), Yatala, Kunda Park (Sunshine Coast) and Wilsonton (Toowoomba). Utes, light tippers, heavy tippers, water carts and crane trucks. The fleet costs about **$5.0m a year** to own and run, and the business has three systems that each hold part of the picture: telematics, the fuel card provider and the workshop.

The operations manager's question is simple: **are we running the right fleet, and where is money leaking?** This review answers it from 12 months of data (December 2025 to November 2026) and turns each finding into an action list someone can work through.

**About the data.** Fleet telematics and fuel card data is commercially sensitive and isn't published, so the dataset is simulated ([generator](01_simulate_fleet.py)). It is built to behave like real extracts, problems included: devices that go offline, rego numbers typed three different ways, duplicate card transactions, driver-keyed odometers with typos, and credit notes in the workshop file. The method is the point; every number below comes from running it.

## Executive summary

| | |
|---|---|
| Annual cost of the fleet | **$5.05m**: $2.81m holding cost (depreciation, rego, insurance), $1.42m fuel, $0.83m maintenance |
| Savings identified | **$200k a year** (4.0% of annual cost) plus **$152k one-off** from selling surplus vehicles |
| Biggest lever | **7 utes** sit above what the busiest days need, 5 of them at Eagle Farm: **$88k a year** |
| Second lever | **8 trucks** are only used on peak days. Hiring on those days would cost **$77k less** than owning them |
| Fuel card | **97 transactions ($26.7k)** break a rule. **8 cards** hold 55% of that and are confirmed by engine data |
| Maintenance | **40%** of maintenance spend is unplanned: 93 jobs, 324 days off the road |

## Recommendations

| # | Action | Owner | Saving | First step |
|---|---|---|---|---|
| 1 | Retire 7 utes (5 Eagle Farm, 1 Bundamba, 1 Kunda Park) and move the remaining utes into a depot pool | Fleet manager | $88k/yr + $152k sale | Confirm with depot managers against the [candidate list](outputs/rightsizing_candidates.csv) |
| 2 | Get dry hire quotes for the 8 peak-only trucks before their next major service or rego renewal | Fleet manager, procurement | up to $77k/yr | [Hire vs own table](outputs/peak_only_hire_vs_own.csv) |
| 3 | Review the 8 high-priority fuel cards with the drivers' managers; set product and litre limits on all cards | Finance, depot managers | $15k/yr | [Fuel card review list](outputs/fuel_card_review.csv) |
| 4 | Book FL-041 and FL-093 in for a fuel system check; run the fuel-use alert every Monday | Workshop | $2.5k/yr, plus avoided breakdowns | [Alert list](outputs/fuel_efficiency_alerts.csv) |
| 5 | Pilot an engine-off policy and idle alerts on the heavy tippers at one depot for 8 weeks | Operations | $18k/yr if a 25% cut holds | Measure idle share before and after |
| 6 | Coach the 12 drivers with more than twice the fleet event rate | WHS | Risk, not dollars | [Driver scorecard](outputs/driver_scorecard.csv) |
| 7 | Book services from the forecast, not when they fall due; start with Kunda Park, Wilsonton and Bundamba | Workshop | Fewer late services | [Service forecast](outputs/service_forecast.csv) |
| 8 | Fix two telematics units that stopped reporting (FL-020, FL-069) | Fleet systems | Data quality | Without them, both vehicles look under-used and suspicious |

## Findings

### 1. Eagle Farm has five more utes than it needs

![Ute utilisation by depot](images/ute_utilisation_by_depot.png)

Average utilisation hides the question that matters: on the busiest days, how many vehicles were actually out? For each depot and vehicle type I took the 95th percentile of vehicles in use on a working day, then added the average number in the workshop. That is the fleet the work needs.

- **Eagle Farm owns 20 utes and its busiest days need 15.** Bundamba and Kunda Park each have one spare.
- **Which utes go?** Low use of a particular ute mostly reflects which keys people grab, not what the work needs. So the list retires the **oldest** units in each surplus group and lets the newer ones work harder. That is why an 8-year-old ute used on 48% of days is on the list and a 4-year-old one that never moved is not.
- **Days when a telematics unit was offline are left out.** Two units stopped reporting for weeks while their vehicles kept buying fuel. Counted naively, both would have looked under-used.
- **Trucks are the opposite case.** In 23 of the 25 depot and vehicle-type groups, every vehicle was in use on at least one day. Cutting trucks would mean turning work away, but 8 of them are only needed on those peak days. For those, owning costs more than hiring on the days they're used: a 12-year-old tipper at Eagle Farm went out on 46 days and cost $57k to own and maintain, against about $36k of dry hire ([table](outputs/peak_only_hire_vs_own.csv)). Hire rates are assumptions to be quoted, and hire depends on availability on peak days, so this is rated medium confidence.

### 2. Fuel card exceptions: most are noise, a few cards are a pattern

![Fuel card exceptions](images/fuel_card_exceptions.png)

Four rules run on every transaction: litres over the tank capacity, the wrong fuel product (unleaded in a diesel vehicle), a purchase on a day the vehicle didn't move, and a purchase more than 100 km from the home depot. 97 transactions ($26.7k, 1.9% of fuel spend) break at least one.

Rules on their own generate noise: 34 cards have only one or two exceptions and no gap between fuel bought and fuel burnt, usually a missed telematics upload. So each card is checked against a second, independent source: **litres bought on the card vs litres the engine reports burning**. Fleet-wide they agree within 2%. The priority list is cards with repeated exceptions **and** more fuel bought than burnt:

- **FL-033 (heavy tipper):** six fills of 450 to 570 litres into a 400-litre tank. The card bought 42% more fuel than the engine used. This looks like a second vehicle or plant being filled on the truck's card, which may be legitimate but should go through its own card.
- **FL-012 and FL-047 (utes):** unleaded and premium fills into diesel utes, weekend fills on days the ute didn't move, and for FL-012 two fills in Stanthorpe. Card litres are 22 to 26% above engine litres.
- Eight cards in total, **$14.8k**. These are exceptions to explain, not proof of misuse.

Two data issues would have distorted this if left in: **31 duplicate transactions ($7.9k)** resent by the card provider, removed before analysis, and the **two offline telematics units**. Their cards show 29% and 64% more fuel than the engine reported only because the engine data is missing. They are routed to "check the device first" rather than to an investigation.

### 3. Engine data catches faults before the workshop does

![Fuel efficiency alerts](images/fuel_efficiency_alerts.png)

Each vehicle's weekly driving fuel use (L/100 km, with idle and PTO fuel taken out) is compared to its own baseline from 8 to 20 weeks earlier. Four weeks in a row more than 8% above baseline raises an alert. The rule only uses past data, so it can run every Monday.

- **FL-025 (light tipper):** alert on 20 April, repaired on 22 June for an injector fault. It ran 16% high for nine weeks after the alert.
- **FL-041 and FL-093 (utes):** running 15% and 20% high since June and August. Both have been in the workshop since, FL-041 for its scheduled service in October, and neither had the fuel system looked at. A standard service doesn't catch this; the alert has to travel with the job card.
- **What it missed:** FL-056, a heavy tipper, had a DPF and EGR repair for high fuel use in April. The rule didn't flag it because the rise started in January (from 50 to 56 L/100 km), before the vehicle had enough history to set a baseline. In production the baseline would come from the previous year.

The fuel cost is small ($2.5k a year for the two open alerts). The value is in finding a failing component before it becomes a breakdown on a job site.

### 4. Idling is a fleet-wide habit, so it needs a policy, not coaching

Engines idled for **17,121 hours**, 22% of running time (PTO work excluded). That is **37,200 litres, $73k and about 100 tonnes CO2-e** a year.

The spread between vehicles is narrow (the middle half sits between 17% and 24%), so there is no small group of bad idlers to coach. Bringing everyone down to the best quarter of their class would save only $3k. The lever is fleet-wide: an engine-off rule, idle alerts in the telematics platform, or auto stop-start at replacement.

**Heavy tippers are 15% of the fleet but 57% of idle fuel**, most likely from queuing at quarries and on site. That makes them the place to pilot. A 25% cut across the fleet would be worth $18k and 25 t CO2-e a year; the pilot is how to find out whether 25% is realistic.

### 5. One in ten drivers accounts for a third of risky events

12 of the 112 drivers have more than twice the fleet rate of harsh braking, harsh acceleration and speeding events. They drive 12% of the kilometres but account for **34% of all events and 39% of speeding events**. This is a safety finding first; the [scorecard](outputs/driver_scorecard.csv) is normalised per 100 km so drivers on long runs aren't penalised for distance.

2.7% of trips have no driver tag, so they can't be attributed to anyone. That should be close to zero.

### 6. Maintenance: 40% unplanned, servicing slips at three depots

| | |
|---|---|
| Maintenance spend | $827k: 60% planned (services, tyres), 40% unplanned (repairs, breakdowns) |
| Unplanned | 93 jobs, $329k, 324 days off the road |
| Services done more than 10% past the interval | Kunda Park 24%, Wilsonton 19%, Bundamba 17%, Eagle Farm 3%, Yatala 0% |
| Overdue today or due in the next 30 days | 4 overdue, 15 due ([forecast](outputs/service_forecast.csv)) |

Late servicing is a scheduling problem, not a capacity one: services get booked when they fall due rather than ahead of time. The service forecast projects each vehicle's next due date from its recent kilometres, so the workshop (and Wilsonton's external provider) can book a month ahead.

Maintenance cost per km rises with age, steeply for water carts (8+ years: $1.18/km vs $0.58/km for 0 to 3 years). **12 vehicles** aged 8 years or more cost at least 1.5 times their class median per km and go on the [replacement watchlist](outputs/replacement_watchlist.csv) for the next capital plan. Three are water carts at Eagle Farm and Bundamba.

## How it's built

```mermaid
flowchart LR
    A[Telematics<br/>daily summary] --> B[(Bronze<br/>raw text)]
    C[Fuel card<br/>transactions] --> B
    D[Workshop<br/>work orders] --> B
    E[Fleet register,<br/>cards, drivers] --> B
    B --> F[(Silver<br/>typed, deduplicated,<br/>card-to-vehicle match)]
    F --> G[(Gold<br/>star schema +<br/>business rules)]
    G --> H[18 data tests]
    G --> I[Analysis and<br/>action lists]
    G --> J[Parquet for<br/>Power BI]
```

| Step | Script | What it does |
|---|---|---|
| 1 | [01_simulate_fleet.py](01_simulate_fleet.py) | Generates the 12 months of extracts into `data/raw/` (seeded, so every run is identical) |
| 2 | [02_build_warehouse.py](02_build_warehouse.py) | Loads DuckDB: bronze as raw text, then [silver](sql/silver.sql) and [gold](sql/gold.sql) in SQL |
| 3 | [03_test_data.py](03_test_data.py) | 18 data quality tests. Errors stop the pipeline; warnings are known source issues to fix upstream |
| 4 | [04_analysis.py](04_analysis.py) | The six questions above. Writes action lists to `outputs/` and charts to `images/` |

**Gold model.** `fact_vehicle_day` (one row per vehicle per day, including days the vehicle didn't move: 44,530 rows), `fact_fuel_txn` (with exception flags), `fact_work_order`, `fact_service_event`, `dim_vehicle`, `dim_driver`, `dim_date`. All are exported to `data/gold/` as Parquet and load straight into Power BI.

**Decisions worth calling out:**
- **A row for every vehicle-day.** Telematics only reports days a vehicle moved. Utilisation needs the days it didn't, so the fact table is built on a calendar spine.
- **Vehicles are matched to fuel by card, not rego.** Rego in the card feed is free text (`512 KDH`, `512KDH`, `512kdh`). It's kept as a cross-check test.
- **Business rules live in one place.** Thresholds, working days and costs sit in `ref/` and `sql/gold.sql`, not scattered through the analysis.
- **Every rule has a second check.** Fuel exceptions are confirmed against engine litres; utilisation excludes offline devices; fault alerts compare a vehicle with its own history rather than a class average.

Metric definitions are in [docs/metric-definitions.md](docs/metric-definitions.md) and assumptions in [docs/assumptions-and-limitations.md](docs/assumptions-and-limitations.md).

## Run it

```bash
pip install -r requirements.txt
python 01_simulate_fleet.py
python 02_build_warehouse.py
python 03_test_data.py
python 04_analysis.py
```

## Limitations

- **Simulated data.** The generator encodes how I expect these systems to behave. Real data will have problems I haven't thought of, which is why the tests and the second checks matter more than the specific numbers.
- **Holding cost and hire rates are assumptions** per vehicle class ([ref/class_assumptions.csv](ref/class_assumptions.csv)). The right-sizing saving scales directly with them.
- **12 months is one cycle.** Peak demand could be higher in a year with a large project. The 95th percentile plus workshop allowance is a starting point to test with depot managers, not a final number.
- **Fuel exceptions are not findings of misuse.** Each one has a plausible innocent explanation until someone has asked.
