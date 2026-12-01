# Buenos Aires buses: what 2024's fare shock did to demand, and where the network carries too few riders

![Weekday boardings 2023 vs 2024](images/weekday_demand_2023_vs_2024.png)

Around 9,800 buses run the national-jurisdiction bus lines of the Buenos Aires metropolitan area (AMBA); 134 of them have full SUBE data for both years and are analysed here. In early 2024 the minimum fare went from ARS 52.96 to ARS 270 in three weeks, as transport subsidies were cut. This project uses two years of real SUBE smart-card data (every boarding on every line, every day of 2023 and 2024) and CNRT's route map to answer the questions a transport planner or a bus operator would ask:

1. Can the open SUBE data be trusted for planning?
2. How much demand did the fare increase cost, and did the fleet and kilometres adjust?
3. Which lines and operators lost the most riders?
4. What did the bus strikes cost, and which lines kept running?
5. Where do lines run on top of each other on corridors with few riders?

Everything here is public data. Sources are listed at the end.

## Executive summary

| | |
|---|---|
| Data quality | SUBE matches CNRT's published monthly passenger totals to within **0.07%** in all 12 months checked |
| Demand, 2024 vs 2023 | Weekday boardings **-3.6%** (4.49m to 4.33m a day). Saturdays **-8.7%**, Sundays **-2.3%** |
| Supply, May 2024 vs May 2023 | Passengers **-5.4%**, kilometres operated **-3.5%**, fleet **-0.4%**. Passengers per km (IPK) **2.23 to 2.19**, then **2.10** in July |
| Line level | Median line **-3%**, but 10 lines lost more than 10%. All 5 lines of one operator fell, by **14.5%** combined |
| Strikes | Four strike days in the data. The worst two ran at **9-10%** of a normal day, about **4m boardings lost** each |
| Network | Median line shares **88%** of its corridor with other lines. **8 lines** share half or more with a single partner and sit in the bottom quarter for riders per km |

## Findings

### 1. The open data is good enough to plan with

CNRT (the national transport regulator) publishes a monthly report with passengers, fleet and kilometres for the national lines. I compared the SUBE open data with 12 of those reports, six from each year ([full table](outputs/reconciliation_cnrt.csv)):

| Month | CNRT passengers | SUBE boardings | Difference |
|---|---|---|---|
| Jan 2023 | 93,100,573 | 93,054,707 | -0.05% |
| Mar 2024 | 104,016,470 | 103,951,969 | -0.06% |
| May 2024 | 114,070,710 | 114,147,135 | +0.07% (largest) |
| Nov 2023 | 122,538,248 | 122,538,316 | 0.00% (smallest) |
| **All 12 months** | | | **average 0.03%, never above 0.07%** |

That check is a pipeline test: if a future file drifts more than 0.5% from the published total, the build fails.

The raw file needed work before it could be used. Line labels come in at least six formats (`LINEA 1`, `BSAS_LINEA_002`, `BSAS_LINEA_25`, `LINEA_119_AMBA`...). In May 2024, 30-odd lines also appear under temporary four-digit codes (8012 for line 12, and so on), always under the same operator. One line changed operator mid-year, and line 5 stopped reporting on 20 December 2023.

### 2. Fares rose five-fold; weekday demand fell 4%, and the fleet barely moved

Weekday commuting held up: average weekday boardings fell 3.6%, with the worst month (April) down 7.2%. Saturdays fell 8.7%. Weekday trips are mostly to work or study and are hard to give up; Saturday trips are easier to drop.

Supply didn't follow demand down. Between May 2023 and May 2024 the fleet went from 9,838 to 9,795 buses (-0.4%) and kilometres operated fell 3.5%, while passengers fell 5.4%. Passengers per kilometre (IPK), the regulator's own productivity measure, slipped from 2.23 to 2.19 and was 2.10 by July. The fleet's average age rose from 5.9 to 6.3 years over the same period. That is consistent with operators holding off on replacing buses.

### 3. Losses were local: one operator lost riders on all five of its lines

![Change by line](images/line_change_by_operator.png)

Across the 134 lines with full coverage in both years, the median line lost 3%. A quarter lost more than 6.8%, and 10 lost more than 10%.

- **Route length barely explained it.** The correlation between a line's change and its corridor length is -0.13: longer lines lost slightly more, but length accounts for under 2% of the variation between lines. Longer trips cost more under the distance-based fare, yet that wasn't what separated the big losers.
- **Operator did.** All five lines run by La Central de Vicente López fell, by 8% to 19% each and 14.5% combined. When every line of one operator drops together, frequency or reliability at that operator is the first thing to check, before the fare.
- **Mergers are handled before the comparison.** Line 8 took over the former line 5 (same operator) at the end of 2023. Compared separately, line 8 looked up 84%. The pipeline now reports line 5's boardings under line 8 ([ref/line_mergers.csv](ref/line_mergers.csv)), and the combined line fell 4.6%, in line with the network.

### 4. Strikes: two days near zero, and 11 April showed which operators kept running

![Strike days](images/strike_days.png)

Each line is compared with the median of the same weekday in the three weeks either side.

- **7 July 2023 (UTA bus strike) and 9 May 2024 (general strike):** 9% and 10% of a normal day, about 4.3m and 4.1m boardings lost.
- **11 April 2024 (UTA bus strike in AMBA):** 31% of normal. 43 lines kept running at least half their usual demand. Press reports said the DOTA group and a few others would keep operating, and the data shows which ones did.
- **9 May 2024:** a list reported in the press that day named 27 lines that would keep running. Of those, 25 had kept running on 11 April, but on 9 May none reached half of a normal day. The announcement didn't turn into service.
- **24 January 2024 (general strike):** 64%. Buses ran for most of the day.

### 5. Eight lines share their corridor with one other line and carry few riders

![Overlap vs density](images/overlap_vs_density.png)

From the CNRT route map, each line's corridor is the union of its outbound branches (median 33 km). Two measures come from it:

- **Overlap:** how much of the corridor runs within 60 m of another line. Overlap is the norm in a dense network (the median is 88%). What matters is when most of a line runs on top of a single other line.
- **Density:** weekday boardings per corridor km (median 769).

[Eight lines](outputs/network_review_candidates.csv) share at least half their corridor with one partner and are in the bottom quarter for density (under 555 boardings per km). Lines 129 and 195 are each other's main partner: 78% of line 195's corridor runs alongside line 129, and both carry under 100 boardings per corridor km. Line 129 also lost 19% of its riders in 2024. Both run the Buenos Aires to La Plata corridor:

![Lines 129 and 195](images/review_lines_129_195.png)
 These are candidates for a frequency or branch review, not conclusions. Overlap on paper can hide different stops or different times of day.

Two lines share all their corridor with a route that has no boardings in SUBE (164 with 165, 119 with 112). Those are stale entries in the route file, so they are excluded rather than flagged.

### 6. Sundays need about a third of the weekday fleet

Sunday demand is 36% of a weekday across the network (median line 34%; Saturdays 59%). Five lines run at 13-19% of weekday demand on Sundays ([scorecard](outputs/line_scorecard.csv)). That is where Sunday timetables, and maintenance windows for the fleet, have the most room.

## How it's built

| Step | Script | What it does |
|---|---|---|
| 1 | [01_extract.py](01_extract.py) | Filters the national SUBE files (~1m rows, every mode) to national-jurisdiction buses and parses the CNRT KML into one row per branch and direction |
| 2 | [02_route_metrics.py](02_route_metrics.py) | Projects routes to UTM 21S and computes corridor length, branches, overlap and top partner per line (Shapely) |
| 3 | [03_build_warehouse.py](03_build_warehouse.py) | DuckDB: [silver](sql/silver.sql) cleans and maps line labels; [gold](sql/gold.sql) builds `dim_date` (with a same-weekday baseline), `dim_line` and `fact_line_day`. Exports Parquet for Power BI |
| 4 | [04_test_data.py](04_test_data.py) | 11 tests, including the CNRT reconciliation and "no boardings lost between bronze and silver" |
| 5 | [05_analysis.py](05_analysis.py) | The five questions above. Tables to `outputs/`, charts to `images/` |
| 6 | [06_map_review_lines.py](06_map_review_lines.py) | Map of the top pair on the network review list (lines 129 and 195) |

```bash
pip install -r requirements.txt
python 01_extract.py        # downloads the SUBE files if they aren't in data/raw/
python 02_route_metrics.py
python 03_build_warehouse.py
python 04_test_data.py
python 05_analysis.py
python 06_map_review_lines.py
```

## Definitions

| Term | Meaning |
|---|---|
| Boardings | SUBE validations (`CANTIDAD`). A trip with a transfer counts twice; these are not unique passengers |
| Normal weekday | Monday to Friday carrying at least 70% of the median of the same weekday in the surrounding three weeks. Holidays, bridge days and strikes fall below that |
| Corridor km | Length of the union of a line's outbound branches. Street length served, not kilometres driven |
| Boardings per corridor km | 2024 normal-weekday boardings / corridor km. A route-level density, not IPK |
| IPK | Passengers per kilometre operated, as published by CNRT (network level only) |

## Limitations

- **No fleet or kilometres per line.** CNRT publishes those only by service type, so productivity per line uses route length, not kilometres driven or buses assigned. With per-line fleet data, the density measure becomes boardings per bus.
- **The route file has no date.** Two routes have no boardings, which suggests it predates some changes. Route changes during 2023-2024 aren't reflected.
- **A fare effect isn't isolated.** Other things changed in 2024 besides the fare. The 3.6% is the change in demand, not a fare elasticity.
- **Fuel cost isn't included.** The national fuel price dataset (Resolución 314/2016) was not reachable when this was built.

## Sources

- SUBE: cantidad de transacciones (usos) por fecha, 2023 and 2024, Ministerio de Transporte, [datos.gob.ar](https://datos.gob.ar/dataset/transporte-sube---cantidad-transacciones-usos-por-fecha)
- CNRT routes of national lines in the metropolitan region (`lineas_jn_rmba_cnrt.kml`), [datos.transporte.gob.ar](https://datos.transporte.gob.ar)
- CNRT monthly urban transport reports (fleet, km, passengers, IPK) for 12 months of 2023-2024, each linked in [ref/cnrt_published_totals.csv](ref/cnrt_published_totals.csv)
- Fare changes and strike dates: press coverage listed with links in [ref/known_events.csv](ref/known_events.csv)
