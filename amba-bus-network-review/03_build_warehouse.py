"""
Step 3: load the bronze extracts into DuckDB and build silver and gold in SQL.
Gold tables are exported to data/gold/ as Parquet for Power BI.
"""
from pathlib import Path

import duckdb

con = duckdb.connect("data/amba_bus.duckdb")
con.execute("""CREATE OR REPLACE TABLE bronze_sube AS
               SELECT * FROM read_csv('data/bronze/sube_national_bus_daily.csv.gz', all_varchar = true)""")
con.execute("""CREATE OR REPLACE TABLE ref_route_metrics AS
               SELECT * FROM read_csv('data/bronze/route_metrics.csv', types = {'line_id': 'VARCHAR', 'top_partner': 'VARCHAR'})""")
con.execute("CREATE OR REPLACE TABLE ref_line_mergers AS SELECT * FROM read_csv('ref/line_mergers.csv', all_varchar = true)")
con.execute("CREATE OR REPLACE TABLE ref_cnrt_published AS SELECT * FROM read_csv_auto('ref/cnrt_published_totals.csv')")
for layer in ["silver", "gold"]:
    con.execute(Path(f"sql/{layer}.sql").read_text())
    print(f"built {layer}")

out = Path("data/gold")
out.mkdir(parents=True, exist_ok=True)
for (t,) in con.execute("SELECT table_name FROM information_schema.tables "
                        "WHERE table_name LIKE 'dim_%' OR table_name LIKE 'fact_%' ORDER BY 1").fetchall():
    con.execute(f"COPY {t} TO '{out / t}.parquet' (FORMAT parquet)")
    print(f"{t:<20} {con.execute(f'SELECT count(*) FROM {t}').fetchone()[0]:>8,} rows")
con.close()
