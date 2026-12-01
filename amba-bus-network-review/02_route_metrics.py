"""
Step 2: route metrics per line from the CNRT geometry.

For each line:
- corridor_km: length of the union of all its outbound (IDA) branches. Branches that
  share streets are counted once, and inbound is left out so a two-way avenue isn't
  counted twice. This is the denominator for demand density.
- branches: number of distinct branches (recorridos).
- overlap_share: share of the corridor that runs within 60 m of another national line
  (either direction). 60 m allows for the inbound running one block over on one-way pairs.
- top_partner / partner_share: the single line sharing the most of this corridor.

Coordinates are projected to UTM 21S (EPSG:32721) so lengths are in metres.
"""
from pathlib import Path

import pandas as pd
from pyproj import Transformer
import shapely
from shapely import STRtree, wkt
from shapely.ops import unary_union

BUFFER_M = 60
BRONZE = Path("data/bronze")

routes = pd.read_csv(BRONZE / "cnrt_route_branches.csv.gz", dtype={"line": str, "branch": str})
to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32721", always_xy=True).transform
# Project, then simplify to 5 m: the source digitises every few metres, which
# makes buffering slow without changing any length meaningfully
routes["geom"] = [shapely.transform(wkt.loads(w), lambda xy: list(zip(*to_utm(xy[:, 0], xy[:, 1]))))
                  .simplify(5) for w in routes.wkt]

lines = sorted(routes.line.unique())
corridor = {l: unary_union(list(routes[(routes.line == l) & (routes.direction == "IDA")].geom)) for l in lines}
footprint = {l: unary_union(list(routes[routes.line == l].geom)).buffer(BUFFER_M, quad_segs=2) for l in lines}
tree_ids = list(footprint)
tree = STRtree([footprint[l] for l in tree_ids])

rows = []
for l in lines:
    c = corridor[l]
    others = [tree_ids[i] for i in tree.query(c) if tree_ids[i] != l]
    by_partner = {o: c.intersection(footprint[o]).length for o in others}
    # Clip the corridor by each partner in turn: what's left is the unshared part
    rest = c
    for o in sorted(others, key=by_partner.get, reverse=True):
        if by_partner[o] > 0:
            rest = rest.difference(footprint[o])
    shared_any = c.length - rest.length
    top = max(by_partner, key=by_partner.get) if by_partner else None
    g = routes[routes.line == l]
    rows.append(dict(
        line_id=l,
        operator=g.operator.mode().iloc[0],
        branches=g.branch.nunique(),
        corridor_km=round(c.length / 1000, 2),
        longest_branch_km=round(g[g.direction == "IDA"].geom.map(lambda x: x.length).max() / 1000, 2),
        overlap_share=round(shared_any / c.length, 3) if c.length else None,
        top_partner=top,
        partner_share=round(by_partner[top] / c.length, 3) if top else None,
    ))

out = pd.DataFrame(rows)
out.to_csv(BRONZE / "route_metrics.csv", index=False)
print(out.describe().round(2).to_string())
print(out.sort_values("partner_share", ascending=False).head(10).to_string(index=False))
