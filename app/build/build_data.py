"""Build the Hitachinaka routing data for the web app.

Usage (from app/):
    python -m venv .venv && .venv/bin/pip install -r build/requirements.txt
    .venv/bin/python build/build_data.py            # writes web/data/
    .venv/bin/python build/build_data.py --shelters-csv shelters.csv   # use the city's own list

Network access is needed to: overpass-api.de, cyberjapandata.gsi.go.jp, disaportaldata.gsi.go.jp.
Downloaded tiles are cached in build/.cache so a re-run is fast and gentle on the servers.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np
import requests
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, mapping, shape
from shapely.ops import polygonize, unary_union
from shapely.prepared import prep

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sources as S  # noqa: E402
from graph_build import (FLAG_BRIDGE, FLAG_SLOPE_UNKNOWN, FLAG_TUNNEL, build_edges, haversine,  # noqa: E402
                         largest_component, max_grade, sample_points, walkable)
from tiles import (RasterLayer, TileFetcher, classify_landslide, classify_water, dem_decode,  # noqa: E402
                   tiles_for_bbox)
from writer import write_graph  # noqa: E402

HERE = Path(__file__).resolve().parent
APP = HERE.parent
SCALE = 1e7


def log(*a):
    print(*a, flush=True)


def overpass(query: str) -> dict:
    r = requests.post(S.OVERPASS_URL, data={"data": query}, headers={"User-Agent": S.USER_AGENT}, timeout=600)
    r.raise_for_status()
    return r.json()


def fetch_boundary(cache: Path):
    path = cache / "boundary.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        q = f'[out:json][timeout:120];rel["boundary"="administrative"]["name"="{S.CITY_NAME}"];out geom;'
        data = overpass(q)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    rels = [e for e in data["elements"] if e["type"] == "relation"]
    if not rels:
        raise SystemExit(f"boundary relation for {S.CITY_NAME} not found")
    rels.sort(key=lambda r: (r.get("tags", {}).get("admin_level") != "7", -len(r.get("members", []))))
    rel = rels[0]
    lines = [LineString([(p["lon"], p["lat"]) for p in m["geometry"]])
             for m in rel["members"] if m["type"] == "way" and m.get("role") in ("outer", "") and "geometry" in m]
    polys = list(polygonize(unary_union(lines)))
    if not polys:
        raise SystemExit("could not assemble the city boundary polygon")
    return unary_union(polys), data.get("osm3s", {}).get("timestamp_osm_base")


def fetch_ways(bbox, cache: Path):
    path = cache / "ways.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    w, s, e, n = bbox
    excluded = "|".join(sorted({"motorway", "motorway_link", "construction", "proposed", "raceway",
                                "bus_guideway", "abandoned", "platform", "escape", "corridor", "elevator"}))
    q = (f'[out:json][timeout:600][bbox:{s},{w},{n},{e}];'
         f'(way["highway"]["highway"!~"^({excluded})$"];);out body geom;'
         f'node["highway"="crossing"];out body;')
    log("Overpass: downloading pedestrian network ...")
    data = overpass(q)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def buffered_bbox(poly, metres):
    w, s, e, n = poly.bounds
    dlat = metres / 111320
    dlon = metres / (111320 * math.cos(math.radians((s + n) / 2)))
    return (w - dlon, s - dlat, e + dlon, n + dlat)


def load_shelters_from_tiles(fetcher: TileFetcher, bbox):
    by_key = {}
    for hazard, tmpl in S.SHELTER_TILES.items():
        for tx, ty in tiles_for_bbox(*bbox, S.SHELTER_ZOOM):
            raw = fetcher.get(tmpl.format(z=S.SHELTER_ZOOM, x=tx, y=ty))
            if not raw:
                continue
            for f in json.loads(raw.decode("utf-8")).get("features", []):
                lon, lat = f["geometry"]["coordinates"][:2]
                p = f.get("properties", {})
                if not by_key:
                    log(f"   shelter properties look like: {sorted(p.keys())}")
                name = next((p[k] for k in ("name", "名称", "施設・場所名") if p.get(k)), None) or \
                    next((v for v in p.values() if isinstance(v, str)), "避難場所")
                addr = next((p[k] for k in ("address", "住所", "所在地") if p.get(k)), "")
                key = (round(lon, 5), round(lat, 5), name)
                s = by_key.setdefault(key, {"name": name, "address": addr, "lon": lon, "lat": lat, "types": {}})
                s["types"][hazard] = True
    return list(by_key.values())


def load_shelters_from_csv(path: Path):
    def pick(row, keys):
        return next((row[k] for k in keys if k in row and row[k] not in (None, "")), None)

    out = []
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            lat, lon = pick(row, S.CSV_COLUMNS["lat"]), pick(row, S.CSV_COLUMNS["lon"])
            if lat is None or lon is None:
                continue
            types = {h: str(pick(row, S.CSV_COLUMNS[h]) or "").strip() in {"1", "○", "◯", "TRUE", "true", "yes"}
                     for h in ("flood", "landslide", "takashio", "earthquake", "tsunami")}
            out.append({"name": pick(row, S.CSV_COLUMNS["name"]) or "避難場所", "address": pick(row, S.CSV_COLUMNS["address"]) or "",
                        "lon": float(lon), "lat": float(lat), "types": {k: True for k, v in types.items() if v}})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=APP / "web" / "data")
    ap.add_argument("--cache", type=Path, default=HERE / ".cache")
    ap.add_argument("--shelters-csv", type=Path, help="指定緊急避難場所CSV（国土地理院・市の公開データの列名に対応）")
    ap.add_argument("--offline", action="store_true", help="use only cached downloads (for re-runs and tests)")
    ap.add_argument("--sample-step", type=float, default=5.0, help="metres between elevation/hazard samples")
    args = ap.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    fetcher = TileFetcher(args.cache / "tiles", offline=args.offline)

    log(f"1/6 boundary of {S.CITY_NAME}")
    city, osm_base = fetch_boundary(args.cache)
    bbox = buffered_bbox(city, S.BUFFER_M)
    region = prep(Polygon.from_bounds(*bbox))
    city_p = prep(city)

    log("2/6 OpenStreetMap network")
    data = fetch_ways(bbox, args.cache)
    osm_base = data.get("osm3s", {}).get("timestamp_osm_base") or osm_base
    ways = [e for e in data["elements"] if e["type"] == "way" and walkable(e.get("tags", {}))]
    crossings = {e["id"] for e in data["elements"] if e["type"] == "node"
                 and e.get("tags", {}).get("crossing") not in ("traffic_signals",)
                 and e.get("tags", {}).get("crossing_ref") != "traffic_signals"}
    edges = largest_component(build_edges(ways, crossings))
    log(f"   {len(ways)} ways -> {len(edges)} edges in the largest connected network")

    node_index, node_xy = {}, []
    for e in edges:
        for nid, c in ((e.u, e.coords[0]), (e.v, e.coords[-1])):
            if nid not in node_index:
                node_index[nid] = len(node_xy)
                node_xy.append(c)
    N, E = len(node_xy), len(edges)
    lon0, lat0 = city.bounds[0], city.bounds[1]

    log("3/6 elevation (国土地理院 DEM) and slope")
    dems = [RasterLayer(fetcher, url, z, dem_decode) for _, z, url in S.DEM_TILES]

    def elevation(lon, lat):
        for d in dems:
            v = d.sample(lon, lat)
            if v is not None and not np.isnan(v):
                return float(v)
        return None

    log("4/6 hazard maps (重ねるハザードマップ)")
    hz_layers = {}
    for layer, urls in S.HAZARD_TILES.items():
        dec = classify_landslide if layer == "landslide" else classify_water
        hz_layers[layer] = [RasterLayer(fetcher, u, S.HAZARD_ZOOM, dec) for u in urls]

    def hazard_at(layer, lon, lat):
        """Highest depth class at a point; 7 (colour not in the legend) only when nothing else matches."""
        vals = [int(v) for rl in hz_layers[layer] if (v := rl.sample(lon, lat)) is not None]
        known = [v for v in vals if 1 <= v <= 6]
        return max(known) if known else (7 if 7 in vals else 0)

    edge_u = np.zeros(E, np.uint32); edge_v = np.zeros(E, np.uint32)
    edge_len = np.zeros(E, np.float32); edge_grade = np.zeros(E, np.uint8)
    edge_flags = np.zeros(E, np.uint16); edge_way = np.zeros(E, np.uint32)
    hz = {k: np.zeros(E, np.uint8) for k in S.HAZARD_TILES}
    geom_off = np.zeros(E + 1, np.uint32); gx, gy = [], []
    unknown_slope = 0
    for i, e in enumerate(edges):
        if i % 5000 == 0:
            log(f"   edge {i}/{E}  tiles fetched={fetcher.stats['fetched']} cached={fetcher.stats['cached']}")
        edge_u[i], edge_v[i] = node_index[e.u], node_index[e.v]
        edge_len[i] = e.length
        edge_way[i] = e.way & 0xFFFFFFFF
        f = e.flags
        pts = sample_points(e.coords, args.sample_step)
        if e.incline is not None:
            g = e.incline
        else:
            hs = [elevation(x, y) for x, y, _ in pts]
            g = max_grade([d for _, _, d in pts], hs, bridge=bool(f & (FLAG_BRIDGE | FLAG_TUNNEL)))
        if g is None:
            f |= FLAG_SLOPE_UNKNOWN; unknown_slope += 1; g = 0
        edge_grade[i] = min(255, int(round(g * 1000)))
        edge_flags[i] = f
        for layer in hz:
            hz[layer][i] = max(hazard_at(layer, x, y) for x, y, _ in pts)
        for (x, y) in e.coords[1:-1]:
            gx.append(round((x - lon0) * SCALE)); gy.append(round((y - lat0) * SCALE))
        geom_off[i + 1] = len(gx)
    for layer, rls in hz_layers.items():
        log(f"   {layer}: {sum(r.nonempty for r in rls)} tiles with data, {int((hz[layer] > 0).sum())} edges affected")
        if sum(r.nonempty for r in rls) == 0:
            log(f"   NOTE: no {layer} tiles found. Either the area has no such hazard or the tile URL in sources.py changed.")

    node_x = np.array([round((x - lon0) * SCALE) for x, _ in node_xy], np.int32)
    node_y = np.array([round((y - lat0) * SCALE) for _, y in node_xy], np.int32)
    in_city = np.array([1 if city_p.contains(Point(x, y)) else 0 for x, y in node_xy], np.uint8)

    log("5/6 shelters (指定緊急避難場所)")
    shelters = load_shelters_from_csv(args.shelters_csv) if args.shelters_csv else load_shelters_from_tiles(fetcher, bbox)
    shelters = [s for s in shelters if region.contains(Point(s["lon"], s["lat"]))]
    lons = np.array([x for x, _ in node_xy]); lats = np.array([y for _, y in node_xy])
    kx = 111320 * math.cos(math.radians(lat0))
    out_shelters = []
    for i, s in enumerate(shelters):
        d2 = ((lons - s["lon"]) * kx) ** 2 + ((lats - s["lat"]) * 111320) ** 2
        j = int(d2.argmin())
        snap = haversine(s["lon"], s["lat"], lons[j], lats[j])
        out_shelters.append({
            "id": f"s{i}", "name": s["name"], "address": s.get("address", ""),
            "lon": round(s["lon"], 7), "lat": round(s["lat"], 7),
            "node": j if snap <= 500 else -1, "snapDist": round(snap, 1),
            "types": s["types"], "inCity": bool(city_p.contains(Point(s["lon"], s["lat"]))),
            "hazardAt": {layer: hazard_at(layer, s["lon"], s["lat"]) for layer in hz_layers},
        })
    log(f"   {len(out_shelters)} shelters ({sum(1 for s in out_shelters if s['node'] < 0)} too far from the network)")

    log("6/6 writing")
    today = dt.date.today().isoformat()
    meta = {
        "version": 1, "city": S.CITY_NAME, "cityCode": S.CITY_CODE, "demo": False,
        "builtAt": today, "osmBase": osm_base,
        "nodeCount": N, "edgeCount": E, "origin": [lon0, lat0], "scale": SCALE,
        "bbox": list(bbox), "boundary": mapping(city.simplify(0.0002, preserve_topology=True)),
        "hazardLayers": {k: int((v > 0).sum()) for k, v in hz.items()},
        "unknownSlopeEdges": unknown_slope,
        "sources": S.ATTRIBUTION,
        "fetched": {"tiles": today, "shelters": "csv" if args.shelters_csv else f"国土地理院タイル {today}"},
    }
    arrays = {
        "nodeX": node_x, "nodeY": node_y, "nodeInCity": in_city,
        "edgeU": edge_u, "edgeV": edge_v, "edgeLen": edge_len, "edgeGrade": edge_grade,
        "edgeFlags": edge_flags, "edgeWay": edge_way,
        **{f"hz_{k}": v for k, v in hz.items()},
        "geomOff": geom_off, "geomX": np.array(gx, np.int32), "geomY": np.array(gy, np.int32),
    }
    shelters_json = json.dumps(out_shelters, ensure_ascii=False)
    m = write_graph(args.out, meta, arrays, extra_hash=shelters_json.encode("utf-8"))
    (args.out / "shelters.json").write_text(shelters_json, encoding="utf-8")
    log(f"done: {N} nodes, {E} edges, {m['bytes'] / 1e6:.1f} MB, "
        f"dataVersion={m['dataVersion']} -> {args.out}")


if __name__ == "__main__":
    main()
