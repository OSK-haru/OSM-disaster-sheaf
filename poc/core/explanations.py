from __future__ import annotations

from collections import Counter, defaultdict
from typing import Iterable

from pyproj import Transformer
from shapely.geometry import GeometryCollection, LineString, MultiLineString, Point, shape

from core.reachability import build_component_index, build_traversable_graph


def iter_line_parts(geom) -> Iterable[LineString]:
    if geom.is_empty:
        return
    if isinstance(geom, LineString):
        yield geom
        return
    if isinstance(geom, MultiLineString):
        for part in geom.geoms:
            if not part.is_empty:
                yield part
        return
    if isinstance(geom, GeometryCollection):
        for g in geom.geoms:
            if isinstance(g, (LineString, MultiLineString)):
                yield from iter_line_parts(g)


def extract_blocked_edges(network_fc: dict) -> list[dict]:
    blocked: list[dict] = []
    for ft in network_fc.get("features", []):
        props = ft.get("properties") or {}
        if props.get("blocked") is not True:
            continue
        geom = shape(ft.get("geometry"))
        for line in iter_line_parts(geom):
            coords = list(line.coords)
            if len(coords) < 2:
                continue
            u = (float(coords[0][0]), float(coords[0][1]))
            v = (float(coords[-1][0]), float(coords[-1][1]))
            if u == v:
                continue
            blocked.append(
                {
                    "u": u,
                    "v": v,
                    "blocked_reason": props.get("blocked_reason", ""),
                    "rule_flood_blocked": bool(props.get("rule_flood_blocked")),
                    "rule_stairs_blocked": bool(props.get("rule_stairs_blocked")),
                    "rule_non_walkable_blocked": bool(props.get("rule_non_walkable_blocked")),
                }
            )
    return blocked


def classify_failure_reason(
    adj_flood_count: int,
    adj_stairs_count: int,
    adj_non_walkable_count: int,
    adjacent_blocked_count: int,
) -> tuple[str, str]:
    if adj_flood_count > 0 and adj_stairs_count > 0:
        return (
            "flood_and_stairs_barrier",
            "Component boundary has both flood-blocked edges and stairs-blocked edges.",
        )
    if adj_flood_count > 0:
        return (
            "flood_barrier",
            "Component boundary is primarily blocked by flood-affected edges.",
        )
    if adj_stairs_count > 0:
        return (
            "stairs_barrier",
            "Component boundary includes stairs-blocked edges.",
        )
    if adj_non_walkable_count > 0:
        return (
            "non_walkable_barrier",
            "Component boundary includes non-walkable blocked edges.",
        )
    if adjacent_blocked_count > 0:
        return (
            "mixed_or_unknown_boundary_barrier",
            "Component boundary has blocked edges with mixed/unclear rule attribution.",
        )
    return (
        "isolated_network_fragment",
        "Origin is in a disconnected traversable fragment without nearby blocked boundary edges.",
    )


def build_failure_explanations(
    constrained_fc: dict,
    reachability_fc: dict,
    snapped_fc: dict,
    shelters_fc: dict,
) -> tuple[list[dict], dict]:
    graph = build_traversable_graph(constrained_fc)
    component_map = build_component_index(graph)
    blocked_edges = extract_blocked_edges(constrained_fc)

    component_sizes: Counter[int] = Counter(component_map.values())
    comp_blocked = defaultdict(list)
    for edge in blocked_edges:
        cu = component_map.get(edge["u"])
        cv = component_map.get(edge["v"])
        if cu is not None:
            comp_blocked[cu].append(edge)
        if cv is not None and cv != cu:
            comp_blocked[cv].append(edge)

    shelter_points = []
    for ft in shelters_fc.get("features", []):
        geom = shape(ft.get("geometry"))
        if geom.geom_type == "Point" and not geom.is_empty:
            shelter_points.append(Point(float(geom.x), float(geom.y)))

    to_3857 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    shelter_xy_3857 = [to_3857.transform(p.x, p.y) for p in shelter_points]

    snapped_by_id = {
        (ft.get("properties") or {}).get("origin_id"): ft for ft in snapped_fc.get("features", [])
    }

    features: list[dict] = []
    category_counter: Counter[str] = Counter()
    target_count = 0

    for ft in reachability_fc.get("features", []):
        props = ft.get("properties") or {}
        if not (
            props.get("snapped") is True
            and props.get("reachable") is False
            and props.get("exclusion_reason") == "no_path_to_any_shelter"
        ):
            continue
        target_count += 1
        origin_id = props.get("origin_id")
        snap_ft = snapped_by_id.get(origin_id)
        if snap_ft is None:
            continue
        sp = snap_ft.get("properties") or {}
        node = (float(sp.get("node_lon")), float(sp.get("node_lat")))
        component_id = component_map.get(node)

        adjacent_edges = comp_blocked.get(component_id, [])
        adjacent_blocked_count = len(adjacent_edges)
        adj_flood_count = sum(1 for e in adjacent_edges if e["rule_flood_blocked"])
        adj_stairs_count = sum(1 for e in adjacent_edges if e["rule_stairs_blocked"])
        adj_non_walkable_count = sum(1 for e in adjacent_edges if e["rule_non_walkable_blocked"])

        category, detail = classify_failure_reason(
            adj_flood_count=adj_flood_count,
            adj_stairs_count=adj_stairs_count,
            adj_non_walkable_count=adj_non_walkable_count,
            adjacent_blocked_count=adjacent_blocked_count,
        )
        category_counter[category] += 1

        nearest_shelter_straight_m = None
        if shelter_xy_3857:
            ox, oy = to_3857.transform(float(node[0]), float(node[1]))
            ds = [((ox - sx) ** 2 + (oy - sy) ** 2) ** 0.5 for sx, sy in shelter_xy_3857]
            nearest_shelter_straight_m = min(ds)

        geom = ft.get("geometry")
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "origin_id": origin_id,
                    "failure_reason_category": category,
                    "failure_reason_detail": detail,
                    "component_id": component_id,
                    "component_size_nodes": int(component_sizes.get(component_id, 0)),
                    "adjacent_blocked_count": int(adjacent_blocked_count),
                    "adj_flood_blocked_count": int(adj_flood_count),
                    "adj_stairs_blocked_count": int(adj_stairs_count),
                    "adj_non_walkable_blocked_count": int(adj_non_walkable_count),
                    "snap_distance_m": props.get("snap_distance_m"),
                    "nearest_shelter_straight_m": round(float(nearest_shelter_straight_m), 2)
                    if nearest_shelter_straight_m is not None
                    else None,
                    "source_exclusion_reason": props.get("exclusion_reason"),
                },
                "geometry": geom,
            }
        )

    summary = {
        "target_unreachable_count": target_count,
        "explained_feature_count": len(features),
        "category_counts": dict(category_counter),
    }
    return features, summary

