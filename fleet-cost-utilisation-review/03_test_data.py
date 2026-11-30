"""
Step 3: data quality tests on silver and gold.

Each test is a SQL query that returns the number of rows breaking a rule.
- error: the pipeline stops (exit code 1). The numbers can't be reported.
- warn:  reported but not blocking. A known issue the fleet team should fix at source.
"""
import sys

import duckdb

DB = "data/fleet.duckdb"

TESTS = [
    # Completeness and grain
    {"name": "Fuel: bronze rows = silver rows + removed duplicates", "severity": "error",
     "sql": """SELECT ABS((SELECT COUNT(*) FROM bronze_fuel_transactions)
                        - (SELECT COUNT(*) FROM silver_fuel_txn)
                        - (SELECT COUNT(*) FROM silver_fuel_duplicates))"""},
    {"name": "Fuel: every transaction is matched to a vehicle", "severity": "error",
     "sql": "SELECT COUNT(*) FROM silver_fuel_txn WHERE vehicle_id IS NULL"},
    {"name": "Fuel: card vehicle and typed rego agree", "severity": "warn",
     "sql": """SELECT COUNT(*) FROM silver_fuel_txn f JOIN silver_vehicle v USING (vehicle_id)
               WHERE f.rego_key <> v.rego_key"""},
    {"name": "Telematics: one row per vehicle per day", "severity": "error",
     "sql": """SELECT COUNT(*) FROM (SELECT vehicle_id, activity_date FROM silver_telematics
                                     GROUP BY ALL HAVING COUNT(*) > 1)"""},
    {"name": "Telematics: every vehicle is in the fleet register", "severity": "error",
     "sql": "SELECT COUNT(*) FROM silver_telematics WHERE vehicle_id NOT IN (SELECT vehicle_id FROM dim_vehicle)"},
    {"name": "Vehicle-day spine is complete (vehicles x days)", "severity": "error",
     "sql": """SELECT ABS((SELECT COUNT(*) FROM fact_vehicle_day)
                        - (SELECT COUNT(*) FROM dim_vehicle) * (SELECT COUNT(*) FROM dim_date))"""},
    {"name": "Work orders: every vehicle is in the fleet register", "severity": "error",
     "sql": "SELECT COUNT(*) FROM silver_work_order WHERE vehicle_id NOT IN (SELECT vehicle_id FROM dim_vehicle)"},
    # Validity
    {"name": "Telematics: no negative distance or hours", "severity": "error",
     "sql": """SELECT COUNT(*) FROM silver_telematics
               WHERE distance_km < 0 OR engine_hours < 0 OR idle_hours < 0 OR pto_hours < 0"""},
    {"name": "Telematics: idle + PTO hours never exceed engine hours", "severity": "error",
     "sql": "SELECT COUNT(*) FROM silver_telematics WHERE idle_hours + pto_hours > engine_hours + 0.01"},
    {"name": "Telematics: odometer never goes backwards", "severity": "error",
     "sql": """SELECT COUNT(*) FROM (
                 SELECT odometer_end_km - lag(odometer_end_km) OVER (PARTITION BY vehicle_id ORDER BY activity_date) AS delta
                 FROM silver_telematics) WHERE delta < 0"""},
    {"name": "Fuel: litres and price are positive", "severity": "error",
     "sql": "SELECT COUNT(*) FROM silver_fuel_txn WHERE litres <= 0 OR unit_price <= 0"},
    {"name": "Fuel: amount = litres x unit price (within 5c)", "severity": "error",
     "sql": "SELECT COUNT(*) FROM silver_fuel_txn WHERE abs(amount - litres * unit_price) > 0.05"},
    # Known source issues
    {"name": "Fuel: duplicate transactions removed", "severity": "warn",
     "sql": "SELECT COUNT(*) FROM silver_fuel_duplicates"},
    {"name": "Fuel: driver-keyed odometer >1,000 km from telematics", "severity": "warn",
     "sql": "SELECT COUNT(*) FROM fact_fuel_txn WHERE dq_odometer_mismatch"},
    {"name": "Telematics: trips with no driver tag", "severity": "warn",
     "sql": "SELECT COUNT(*) FROM silver_telematics WHERE driver_id IS NULL"},
    {"name": "Telematics: vehicles buying fuel with the device offline", "severity": "warn",
     "sql": "SELECT COUNT(DISTINCT vehicle_id) FROM fact_vehicle_day WHERE device_offline_suspected"},
    {"name": "Work orders: credit notes (negative cost)", "severity": "warn",
     "sql": "SELECT COUNT(*) FROM silver_work_order WHERE is_credit_note"},
    {"name": "Work orders: still open at period end", "severity": "warn",
     "sql": "SELECT COUNT(*) FROM silver_work_order WHERE closed_date IS NULL"},
]


def main() -> int:
    con = duckdb.connect(DB, read_only=True)
    failed = 0
    for t in TESTS:
        n = con.execute(t["sql"]).fetchone()[0]
        if n == 0:
            status = "PASS"
        elif t["severity"] == "error":
            status, failed = "FAIL", failed + 1
        else:
            status = "WARN"
        print(f"{status:<5} {t['name']:<62} {n:>6,}")
    print(f"\n{len(TESTS)} tests, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
