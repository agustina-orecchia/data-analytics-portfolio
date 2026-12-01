"""
Step 4: data quality tests. error = stop; warn = known issue, reported.
"""
import sys

import duckdb

TESTS = [
    {"name": "Every SUBE line label parses to a line number", "severity": "error",
     "sql": "SELECT count(*) FROM silver_line_label WHERE line_num IS NULL"},
    {"name": "AMBA boardings preserved from bronze to silver", "severity": "error",
     "sql": """SELECT abs((SELECT sum(CAST("CANTIDAD" AS BIGINT)) FROM bronze_sube WHERE "AMBA" = 'SI')
                        - (SELECT sum(boardings) FROM silver_line_day))"""},
    {"name": "One row per line per day", "severity": "error",
     "sql": "SELECT count(*) FROM (SELECT service_date, line_id FROM fact_line_day GROUP BY ALL HAVING count(*) > 1)"},
    {"name": "No zero or negative boardings", "severity": "error",
     "sql": "SELECT count(*) FROM fact_line_day WHERE boardings <= 0"},
    {"name": "Every day of 2023-2024 has data", "severity": "error",
     "sql": "SELECT count(*) FROM dim_date WHERE network_boardings IS NULL"},
    {"name": "SUBE matches CNRT published monthly passengers within 0.5%", "severity": "error",
     "sql": """SELECT count(*) FROM ref_cnrt_published p JOIN silver_national_month s USING (year_month)
               WHERE abs(s.boardings / p.passengers - 1) > 0.005"""},
    {"name": "AMBA lines in SUBE with no CNRT route", "severity": "warn",
     "sql": "SELECT count(*) FROM dim_line WHERE in_sube AND NOT in_cnrt_routes"},
    {"name": "CNRT routes with no SUBE boardings", "severity": "warn",
     "sql": "SELECT count(*) FROM dim_line WHERE in_cnrt_routes AND NOT in_sube"},
    {"name": "Lines reported on fewer than 700 of 731 days", "severity": "warn",
     "sql": "SELECT count(*) FROM dim_line WHERE in_sube AND days_reported < 700"},
    {"name": "Lines with more than one operator label", "severity": "warn",
     "sql": "SELECT count(*) FROM dim_line WHERE operator_changed"},
    {"name": "Line-days that include alternative 8xxx codes", "severity": "warn",
     "sql": "SELECT count(*) FROM fact_line_day WHERE has_alt_code_rows"},
]


def main() -> int:
    con = duckdb.connect("data/amba_bus.duckdb", read_only=True)
    failed = 0
    for t in TESTS:
        n = con.execute(t["sql"]).fetchone()[0]
        status = "PASS" if n == 0 else ("FAIL" if t["severity"] == "error" else "WARN")
        failed += status == "FAIL"
        print(f"{status:<5} {t['name']:<62} {n:>6,}")
    print(f"\n{len(TESTS)} tests, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
