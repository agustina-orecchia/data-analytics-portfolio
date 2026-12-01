"""
Step 6: map the pair of lines at the top of the network review list (129 and 195),
over the rest of the national network for context.

The density and overlap numbers in section 5 of the README say these two lines
share most of their corridor and carry few riders per km. The map shows where.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import shapely
from pyproj import Transformer
from shapely import wkt

PAIR = {"129": "#f47230", "195": "#257de0"}
GREY, INK2 = "#d4d4d4", "#666666"

routes = pd.read_csv("data/bronze/cnrt_route_branches.csv.gz", dtype={"line": str, "branch": str})
routes = routes[routes.direction == "IDA"]
to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32721", always_xy=True).transform
routes["geom"] = [shapely.transform(wkt.loads(w), lambda xy: list(zip(*to_utm(xy[:, 0], xy[:, 1]))))
                  .simplify(10) for w in routes.wkt]
score = pd.read_csv("outputs/line_scorecard.csv", dtype={"line_id": str}).set_index("line_id")

fig, ax = plt.subplots(figsize=(7.5, 7.5))
for g in routes[~routes.line.isin(PAIR)].geom:
    x, y = g.xy
    ax.plot(x, y, color=GREY, lw=0.5, zorder=1)
for line, colour in PAIR.items():
    r = score.loc[line]
    label = (f"Line {line}: {int(r.branches)} branches, {r.weekday_2024:,.0f} weekday boardings, "
             f"{r.boardings_per_corridor_km:.0f} per corridor km")
    for i, g in enumerate(routes[routes.line == line].geom):
        x, y = g.xy
        ax.plot(x, y, color=colour, lw=2.2 if line == "195" else 1.6, alpha=0.9, zorder=3 if line == "195" else 2,
                label=label if i == 0 else None, solid_capstyle="round")

# Frame the map on the two lines, with a margin
pair = shapely.unary_union(list(routes[routes.line.isin(PAIR)].geom))
minx, miny, maxx, maxy = pair.bounds
pad = 0.08 * max(maxx - minx, maxy - miny)
ax.set_xlim(minx - pad, maxx + pad)
ax.set_ylim(miny - pad, maxy + pad)
ax.set_aspect("equal")
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_visible(False)

# 10 km scale bar
x0, y0 = minx, miny - pad * 0.55
ax.plot([x0, x0 + 10_000], [y0, y0], color=INK2, lw=2)
ax.text(x0 + 5_000, y0 + pad * 0.12, "10 km", ha="center", va="bottom", fontsize=9, color=INK2)

ax.set_title("78% of line 195's corridor runs alongside line 129", loc="left", fontweight="bold", fontsize=12)
ax.legend(loc="upper left", bbox_to_anchor=(0, -0.02), frameon=False, fontsize=8.5)
ax.text(0, -0.17, "Outbound branches. Grey: other national lines. Source: CNRT route file.",
        transform=ax.transAxes, ha="left", fontsize=8, color=INK2)
Path("images").mkdir(exist_ok=True)
fig.savefig("images/review_lines_129_195.png", dpi=150, bbox_inches="tight")
print("saved images/review_lines_129_195.png")
