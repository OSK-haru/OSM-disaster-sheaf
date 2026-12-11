"""Turn Overpass `out body geom` ways into a compact undirected pedestrian graph.

Pure functions only (no network), so they can be unit-tested with small inputs.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

# Keep in sync with app/web/core/flags.js
FLAG_STAIRS = 1 << 0
FLAG_MAJOR_NO_SIDEWALK = 1 << 1
FLAG_TACTILE = 1 << 2
FLAG_CROSSING_UNSIGNALED = 1 << 3
FLAG_UNPAVED = 1 << 4
FLAG_RAMP = 1 << 5
FLAG_BRIDGE = 1 << 6
FLAG_TUNNEL = 1 << 7
FLAG_FOOTWAY = 1 << 8
FLAG_MAJOR_ROAD = 1 << 9
FLAG_WHEELCHAIR_NO = 1 << 10
FLAG_WHEELCHAIR_YES = 1 << 11
FLAG_SLOPE_UNKNOWN = 1 << 12
FLAG_NARROW = 1 << 13

EXCLUDED_HIGHWAY = {
    "motorway", "motorway_link", "construction", "proposed", "raceway", "bus_guideway",
    "abandoned", "platform", "escape", "corridor", "elevator", "services", "rest_area", "busway",
}
MAJOR = {"trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link"}
CARRIAGEWAY_WITH_SIDEWALK_CHECK = MAJOR | {"tertiary", "tertiary_link"}
FOOTWAY = {"footway", "pedestrian", "path", "steps", "living_street", "sidewalk"}
UNPAVED = {"unpaved", "gravel", "fine_gravel", "dirt", "earth", "ground", "grass", "sand", "mud",
           "pebblestone", "woodchips", "compacted"}
SIGNALIZED = {"traffic_signals"}

R = 6371008.8


def haversine(lon1, lat1, lon2, lat2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(a)))


def walkable(tags: dict) -> bool:
    hw = tags.get("highway")
    if not hw or hw in EXCLUDED_HIGHWAY:
        return False
    if tags.get("area") == "yes":
        return False
    if tags.get("foot") in {"no", "private"}:
        return False
    if tags.get("access") in {"no", "private"} and tags.get("foot") not in {"yes", "designated", "permissive"}:
        return False
    return True


def _float(v):
    if v is None:
        return None
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", str(v))
    return float(m.group(1)) if m else None


def way_flags(tags: dict) -> int:
    hw = tags.get("highway", "")
    f = 0
    if hw == "steps" or tags.get("stairs") == "yes":
        f |= FLAG_STAIRS
    if tags.get("ramp") == "yes" or tags.get("ramp:wheelchair") == "yes":
        f |= FLAG_RAMP
    if hw in MAJOR:
        f |= FLAG_MAJOR_ROAD
    if hw in CARRIAGEWAY_WITH_SIDEWALK_CHECK:
        sw = tags.get("sidewalk") or tags.get("sidewalk:both")
        # Only an explicit "no sidewalk" counts; an untagged road is not assumed to lack one.
        if sw in {"no", "none"}:
            f |= FLAG_MAJOR_NO_SIDEWALK
    if hw in FOOTWAY or tags.get("footway"):
        f |= FLAG_FOOTWAY
    if tags.get("tactile_paving") == "yes":
        f |= FLAG_TACTILE
    if tags.get("footway") == "crossing" and tags.get("crossing") not in SIGNALIZED and tags.get("crossing_ref") != "traffic_signals":
        f |= FLAG_CROSSING_UNSIGNALED
    if tags.get("surface") in UNPAVED or hw == "track":
        f |= FLAG_UNPAVED
    if tags.get("bridge") not in (None, "no"):
        f |= FLAG_BRIDGE
    if tags.get("tunnel") not in (None, "no"):
        f |= FLAG_TUNNEL
    if tags.get("wheelchair") == "no":
        f |= FLAG_WHEELCHAIR_NO
    if tags.get("wheelchair") in {"yes", "designated"}:
        f |= FLAG_WHEELCHAIR_YES
    width = _float(tags.get("width"))
    if width is not None and width < 1.0:
        f |= FLAG_NARROW
    return f


def tagged_incline(tags: dict):
    """Grade (fraction) from an explicit incline=*% tag, else None."""
    v = tags.get("incline")
    if not v or "%" not in v:
        return None
    x = _float(v)
    return abs(x) / 100 if x is not None else None


@dataclass
class Edge:
    u: int            # OSM node id
    v: int
    way: int
    flags: int
    incline: float | None
    coords: list = field(default_factory=list)  # [(lon, lat), ...] including both end points

    @property
    def length(self) -> float:
        return sum(haversine(*self.coords[i], *self.coords[i + 1]) for i in range(len(self.coords) - 1))


def build_edges(ways: list[dict], unsignaled_crossing_nodes: set[int] = frozenset()) -> list[Edge]:
    """Split ways at shared nodes and end points. `ways` are Overpass elements with nodes+geometry."""
    use = {}
    for w in ways:
        for nid in w["nodes"]:
            use[nid] = use.get(nid, 0) + 1
    edges = []
    for w in ways:
        nodes, geom, tags = w["nodes"], w["geometry"], w.get("tags", {})
        if len(nodes) < 2 or len(nodes) != len(geom):
            continue
        flags = way_flags(tags)
        incl = tagged_incline(tags)
        start = 0
        for i in range(1, len(nodes)):
            if i == len(nodes) - 1 or use[nodes[i]] > 1:
                seg_nodes = nodes[start:i + 1]
                f = flags
                if (flags & FLAG_FOOTWAY) and any(n in unsignaled_crossing_nodes for n in seg_nodes):
                    f |= FLAG_CROSSING_UNSIGNALED
                coords = [(p["lon"], p["lat"]) for p in geom[start:i + 1]]
                if nodes[start] != nodes[i]:
                    edges.append(Edge(nodes[start], nodes[i], w["id"], f, incl, coords))
                start = i
    return edges


def largest_component(edges: list[Edge]) -> list[Edge]:
    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for e in edges:
        ra, rb = find(e.u), find(e.v)
        if ra != rb:
            parent[ra] = rb
    size = {}
    for n in list(parent):
        r = find(n)
        size[r] = size.get(r, 0) + 1
    if not size:
        return []
    best = max(size, key=size.get)
    return [e for e in edges if find(e.u) == best]


def sample_points(coords, step: float = 5.0):
    """Points every `step` metres along a polyline (always including both ends), with distances."""
    pts = [(coords[0][0], coords[0][1], 0.0)]
    acc = 0.0
    for i in range(len(coords) - 1):
        (x1, y1), (x2, y2) = coords[i], coords[i + 1]
        d = haversine(x1, y1, x2, y2)
        n = max(1, int(d // step))
        for k in range(1, n + 1):
            t = k / n
            pts.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, acc + d * t))
        acc += d
    return pts


def max_grade(dists, heights, window: float = 10.0, bridge: bool = False):
    """Steepest |dh/dx| over spans of at least `window` metres. Returns None when heights are missing."""
    if any(h is None or (isinstance(h, float) and math.isnan(h)) for h in heights):
        return None
    total = dists[-1]
    if bridge or total < window:
        # Short edges and bridges: end-to-end grade only (DEM under a bridge is the ground below).
        return abs(heights[-1] - heights[0]) / max(total, window)
    best = 0.0
    j = 0
    for i in range(len(dists)):
        while j < len(dists) and dists[j] - dists[i] < window:
            j += 1
        if j >= len(dists):
            break
        best = max(best, abs(heights[j] - heights[i]) / (dists[j] - dists[i]))
    return best
