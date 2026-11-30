# Metric definitions

One definition per metric, so the numbers mean the same thing in the analysis, in Power BI and in a conversation with a depot manager.

| Metric | Definition | Grain | Source |
|---|---|---|---|
| Working day | Monday to Friday, excluding Queensland public holidays and the Christmas shutdown (22 Dec to 9 Jan) | Day | `dim_date` |
| Vehicle used | The telematics unit reported more than 0 km for the vehicle that day | Vehicle-day | `fact_vehicle_day.is_used` |
| Available day | A working day the vehicle was not in the workshop (open work order with downtime) | Vehicle-day | `fact_vehicle_day.in_workshop` |
| Utilisation | Working days used / available days | Vehicle, 12 months | `04_analysis.py` |
| Peak demand | 95th percentile of vehicles in use on a working day, per depot and vehicle type. Days when any unit in the group had an offline device are excluded | Depot x type | `04_analysis.py` |
| Vehicles needed | Peak demand + average number in the workshop on a working day, rounded up, capped at vehicles owned | Depot x type | `04_analysis.py` |
| Surplus | Vehicles owned - vehicles needed | Depot x type | `04_analysis.py` |
| Holding cost | Annual depreciation, registration, CTP and insurance per vehicle type. Excludes fuel and maintenance | Vehicle type | `ref/class_assumptions.csv` |
| Cost to own (peak-only trucks) | Holding cost + 12 months of maintenance | Vehicle | `04_analysis.py` |
| Cost to hire | Days used x dry hire day rate | Vehicle | `04_analysis.py` |
| Fuel exception | A card transaction that breaks at least one rule: litres over 105% of tank capacity; product not the vehicle's fuel type; vehicle didn't move that day (and its device was online); fuel site more than 100 km from the home depot | Transaction | `fact_fuel_txn` |
| Card vs engine gap | Litres bought on the card / litres reported by the engine (ECU), over 12 months, minus 1 | Vehicle | `04_analysis.py` |
| Device offline (suspected) | No telematics record for 7 days either side, while fuel was bought on at least 2 working days in that window | Vehicle-day | `fact_vehicle_day` |
| Driving L/100 km | (ECU litres - idle hours x idle burn rate - PTO hours x PTO burn rate) / km x 100 | Vehicle-week | `04_analysis.py` |
| Fuel-use alert | Driving L/100 km more than 8% above the vehicle's own median from 8 to 20 weeks earlier, for 4 weeks in a row. Weeks under 250 km are skipped | Vehicle | `04_analysis.py` |
| Idle share | Idle hours / (engine hours - PTO hours) | Vehicle | `04_analysis.py` |
| Driver event rate | (Harsh braking + harsh acceleration + speeding events) / km x 100. Drivers with under 2,000 km are not scored | Driver | `04_analysis.py` |
| Planned maintenance | Scheduled services and tyres. Everything else (repairs, breakdowns) is unplanned | Work order | `silver_work_order.work_category` |
| Late service | The service was done more than 10% past either the km interval or the time interval since the previous service | Service | `fact_service_event.is_late` |
| Maintenance cost per km | 12-month maintenance cost / 12-month km. Vehicles under 3,000 km are not scored | Vehicle | `04_analysis.py` |
| Replacement watchlist | Age 8 years or more and maintenance cost per km at least 1.5 times the class median | Vehicle | `04_analysis.py` |
