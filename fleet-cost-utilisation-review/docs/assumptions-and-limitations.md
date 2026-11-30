# Assumptions and limitations

## Why the data is simulated

Telematics, fuel card and workshop data belongs to the fleet operator and is rarely published. A public dataset of private car trips would show the techniques but not the business problem. So the data comes from [01_simulate_fleet.py](../01_simulate_fleet.py), which is seeded and fully reproducible.

The generator was written to create the conditions an analyst meets in a real fleet, not to produce a neat answer:

| Real-world behaviour | How it appears in the data |
|---|---|
| Some vehicles are everyone's favourite, some sit in the yard | Allocation by preference, with newer vehicles picked first |
| Demand drops in the wet season and over Christmas | Lower demand January to March and during the shutdown; water carts busier in the dry |
| Telematics only sends a row when the vehicle moves | No row on unused days; occasional missed uploads; two units offline for weeks |
| The card provider feed isn't keyed by vehicle ID | Card number plus free-text rego with inconsistent spacing and case |
| Duplicate transactions | 31 transactions resent under new IDs |
| Driver-keyed odometers | About 3% of fuel transactions have a typo in the odometer |
| Workshop credit notes and open jobs | Negative-cost warranty credits; jobs still open at period end |
| Faults show up as fuel use before they show up as a breakdown | Four vehicles develop a 14-20% rise in fuel use; two are repaired |
| Fuel card misuse is rare and looks like normal activity | A handful of cards with over-capacity fills, wrong product, weekend fills or distant sites |

Knowing what was planted is not the same as finding it. The rules were written as they would be for real data, and the README reports what they found and missed (the FL-056 fault was missed, and two offline devices would have produced false fraud flags without the device check).

## Cost assumptions

All in [ref/class_assumptions.csv](../ref/class_assumptions.csv). They are round, defensible figures for a planning-level review and should be replaced with the company's own numbers.

| Vehicle type | Holding cost / yr | Dry hire / day | Idle burn (L/h) | Service interval |
|---|---|---|---|---|
| Dual-cab ute | $12,500 | $110 | 1.0 | 15,000 km or 6 months |
| Light tipper truck | $21,000 | $280 | 1.6 | 20,000 km or 6 months |
| Heavy tipper (6x4) | $52,000 | $780 | 3.2 | 25,000 km or 6 months |
| Water cart | $41,000 | $690 | 3.0 | 20,000 km or 6 months |
| Service truck (crane body) | $28,000 | $450 | 2.2 | 20,000 km or 6 months |

- **Resale value** declines from a new price by a fixed rate per year. It is a rough estimate for the one-off figure only.
- **Emissions:** about 2.7 kg CO2-e per litre of diesel (scope 1, National Greenhouse Accounts Factors).
- **Idle policy saving:** a 25% cut is an assumption to be tested in a pilot, not a finding. That lever is marked low confidence.

## Limitations

- **One year of history.** Peak demand in a year with a large project could be higher. The 95th percentile is a starting point for a conversation with depot managers.
- **Hire depends on availability.** Hiring trucks for peak days only works if hire trucks are available on those same peak days, which in a busy market they may not be.
- **All refuelling is assumed to go through fuel cards.** Many civil fleets also run a bulk diesel tank at the depot, which would need its own reconciliation.
- **The fuel-use alert needs history.** It needs at least 6 weeks of data from 8 to 20 weeks earlier, so a fault that starts in the first months of data can be missed.
- **Exceptions are not conclusions.** Every flagged fuel transaction has a possible innocent explanation until someone asks.
