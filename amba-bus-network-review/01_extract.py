"""
Step 1: extract the two public sources into small bronze files.

Sources (both from the national transport open data portal, datos.transporte.gob.ar):
- SUBE boardings per line per day, one CSV per year (2023, 2024), ~60 MB each
- CNRT routes of the national-jurisdiction bus lines in the Buenos Aires metro area (KML)

The full SUBE files cover every mode and jurisdiction in the country. This project
only needs national-jurisdiction buses, so the extract keeps those rows (about 1 in 8)
and is committed as a gzip file. The raw files are not committed; put them in data/raw/
(or let the script download them) to rebuild from scratch.

KML is parsed with the standard library: one row per branch and direction, with
the geometry kept as WKT for the route metrics step.
"""
import gzip
import re
import urllib.request
from pathlib import Path

import pandas as pd

RAW, BRONZE = Path("data/raw"), Path("data/bronze")
BRONZE.mkdir(parents=True, exist_ok=True)
SUBE_URL = "https://archivos-datos.transporte.gob.ar/upload/Dat_Ab_Usos/dat-ab-usos-{year}.csv"
YEARS = [2023, 2024]

# --- SUBE ---------------------------------------------------------------------
frames = []
for year in YEARS:
    path = RAW / f"dat-ab-usos-{year}.csv"
    if not path.exists():
        print(f"downloading {path.name} ...")
        urllib.request.urlretrieve(SUBE_URL.format(year=year), path)
    df = pd.read_csv(path, dtype=str)
    print(f"{path.name}: {len(df):,} rows, all modes and jurisdictions")
    frames.append(df[(df.TIPO_TRANSPORTE == "COLECTIVO") & (df.JURISDICCION == "NACIONAL")])
sube = pd.concat(frames)
sube.to_csv(BRONZE / "sube_national_bus_daily.csv.gz", index=False, compression="gzip")
print(f"bronze SUBE extract: {len(sube):,} rows, {sube.LINEA.nunique()} raw line labels")

# --- CNRT route geometry -------------------------------------------------------
kml = (RAW / "lineas_jn_rmba_cnrt.kml").read_text(encoding="utf-8")
rows = []
for pm in re.findall(r"<Placemark>(.*?)</Placemark>", kml, re.S):
    attrs = dict(re.findall(r'<SimpleData name="(\w+)">(.*?)</SimpleData>', pm))
    coords = re.search(r"<coordinates>(.*?)</coordinates>", pm, re.S).group(1).split()
    wkt = "LINESTRING (" + ", ".join(c.replace(",", " ") for c in coords) + ")"
    rows.append(dict(line=attrs.get("Linea"), branch=attrs.get("Recorrido"), direction=attrs.get("Sentido"),
                     operator=attrs.get("Razon_soci"), jurisdiction=attrs.get("Jurisdicci"),
                     n_points=len(coords), wkt=wkt))
routes = pd.DataFrame(rows)
with gzip.open(BRONZE / "cnrt_route_branches.csv.gz", "wt", encoding="utf-8") as f:
    routes.to_csv(f, index=False)
print(f"bronze routes: {len(routes):,} branch-directions across {routes.line.nunique()} lines")
