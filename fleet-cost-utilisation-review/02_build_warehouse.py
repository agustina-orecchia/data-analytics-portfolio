"""
Step 2: load the raw extracts into DuckDB and build the bronze, silver and gold layers.

bronze  raw CSVs as received, every column as text
silver  typed and cleaned (sql/silver.sql)
gold    star schema and business rules (sql/gold.sql)

The gold tables are also exported to data/gold/ as Parquet so they can be loaded
straight into Power BI.
"""
from pathlib import Path

import duckdb

DB = "data/fleet.duckdb"
RAW = Path("data/raw")
REF = Path("ref")
GOLD_OUT = Path("data/gold")

con = duckdb.connect(DB)

# Bronze: everything as VARCHAR so nothing is silently coerced on the way in
for csv in sorted(RAW.glob("*.csv")):
    table = f"bronze_{csv.stem}"
    con.execute(f"CREATE OR REPLACE TABLE {table} AS "
                f"SELECT * FROM read_csv('{csv}', all_varchar = true, header = true)")
    n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"{table:<32} {n:>8,} rows")

# Reference tables keep their inferred types
for csv in sorted(REF.glob("*.csv")):
    con.execute(f"CREATE OR REPLACE TABLE ref_{csv.stem} AS SELECT * FROM read_csv_auto('{csv}')")
con.execute("CREATE OR REPLACE VIEW ref_class AS SELECT * FROM ref_class_assumptions")

for layer in ["silver", "gold"]:
    con.execute(Path(f"sql/{layer}.sql").read_text())
    print(f"built {layer}")

GOLD_OUT.mkdir(parents=True, exist_ok=True)
for (table,) in con.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_name LIKE 'dim_%' OR table_name LIKE 'fact_%' ORDER BY 1").fetchall():
    con.execute(f"COPY {table} TO '{GOLD_OUT / table}.parquet' (FORMAT parquet)")
    n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"{table:<32} {n:>8,} rows -> data/gold/{table}.parquet")
con.close()
