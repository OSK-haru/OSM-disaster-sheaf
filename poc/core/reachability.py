from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import networkx as nx
import numpy as np
from pyproj import Transformer
from shapely.geometry import GeometryCollection, LineString, MultiLineString, Point, shape


@dataclass
class OriginSnapResult:
    origin_id: str
    snapped: bool
    snap_distance_m: float | None
    node_key: tuple[float, float] | None
    exclusion_reason: str | None
    origin_lon: float
    origin_lat: float


def _iter_line_parts(geom) -> Iterable[LineString]:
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
                yield from _iter_line_parts(g)


def build_traversable_graph(network_fc: dict) -> nx.Graph:
    graph = nx.Graph()
    for ft in network_fc.get("features", []):
        props = ft.get("properties") or {}
        if props.get("blocked") is True:
            continue
        geom = shape(ft.get("geometry"))
        length_m = props.get("length_m")
        try:
            length_m = float(length_m)
        except (TypeError, ValueError):
            length_m = 1.0
        if length_m <= 0:
            length_m = 1.0

        for line in _iter_line_parts(geom):
            coords = list(line.coords)
            if len(coords) < 2:
                continue
            start = (float(coords[0][0]), float(coords[0][1]))
            end = (float(coords[-1][0]), float(coords[-1][1]))
            if start == end:
                continue
            if graph.has_edge(start, end):
                existing = graph[start][end].get("length_m", length_m)
                if length_m < existing:
                    graph[start][end]["length_m"] = length_m
            else:
                graph.add_edge(start, end, length_m=length_m)
    return graph


def build_component_index(graph: nx.Graph) -> dict[tuple[float, float], int]:
    comp_map: dict[tuple[float, float], int] = {}
    for comp_id, nodes in enumerate(nx.connected_components(graph), start=1):
        for n in nodes:
            comp_map[n] = comp_id
    return comp_map


def generate_grid_origins_3857(study_geom_3857, spacing_m: float) -> list[Point]:
    minx, miny, maxx, maxy = study_geom_3857.bounds
    xs = np.arange(minx + spacing_m / 2.0, maxx, spacing_m)
    ys = np.arange(miny + spacing_m / 2.0, maxy, spacing_m)
    origins: list[Point] = []
    for y in ys:
        for x in xs:
            pt = Point(float(x), float(y))
            if study_geom_3857.covers(pt):
                origins.append(pt)
    return origins


def transform_points(points: list[Point], from_epsg: int, to_epsg: int) -> list[Point]:
    if not points:
        return []
    transformer = Transformer.from_crs(f"EPSG:{from_epsg}", f"EPSG:{to_epsg}", always_xy=True)
    out: list[Point] = []
    for p in points:
        x, y = transformer.transform(p.x, p.y)
        out.append(Point(float(x), float(y)))
    return out


def node_arrays_for_snapping(
    node_keys: list[tuple[float, float]],
) -> tuple[np.ndarray, np.ndarray]:
    if not node_keys:
        return np.empty((0, 2)), np.empty((0, 2))
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    lonlat = np.asarray(node_keys, dtype=float)
    xs, ys = transformer.transform(lonlat[:, 0], lonlat[:, 1])
    node_xy_3857 = np.column_stack([xs, ys])
    return lonlat, node_xy_3857


def snap_points_to_nodes(
    point_ids: list[str],
    points_3857: list[Point],
    points_4326: list[Point],
    node_keys_lonlat: np.ndarray,
    node_xy_3857: np.ndarray,
    max_snap_distance_m: float,
) -> list[OriginSnapResult]:
    out: list[OriginSnapResult] = []
    if len(point_ids) != len(points_3857) or len(points_3857) != len(points_4326):
        raise ValueError("point id/geometry length mismatch")

    if node_xy_3857.size == 0:
        for pid, p4326 in zip(point_ids, points_4326):
            out.append(
                OriginSnapResult(
                    origin_id=pid,
                    snapped=False,
                    snap_distance_m=None,
                    node_key=None,
                    exclusion_reason="no_traversable_network_nodes",
                    origin_lon=float(p4326.x),
                    origin_lat=float(p4326.y),
                )
            )
        return out

    for pid, p3857, p4326 in zip(point_ids, points_3857, points_4326):
        deltas = node_xy_3857 - np.array([p3857.x, p3857.y], dtype=float)
        dist2 = np.sum(deltas * deltas, axis=1)
        idx = int(np.argmin(dist2))
        dist = float(np.sqrt(dist2[idx]))
        if dist <= max_snap_distance_m:
            n = node_keys_lonlat[idx]
            node_key = (float(n[0]), float(n[1]))
            out.append(
                OriginSnapResult(
                    origin_id=pid,
                    snapped=True,
                    snap_distance_m=dist,
                    node_key=node_key,
                    exclusion_reason=None,
                    origin_lon=float(p4326.x),
                    origin_lat=float(p4326.y),
                )
            )
        else:
            out.append(
                OriginSnapResult(
                    origin_id=pid,
                    snapped=False,
                    snap_distance_m=dist,
                    node_key=None,
                    exclusion_reason="snap_distance_exceeded",
                    origin_lon=float(p4326.x),
                    origin_lat=float(p4326.y),
                )
            )
    return out


def compute_shelter_distance_maps(
    graph: nx.Graph, shelter_node_by_id: dict[str, tuple[float, float]]
) -> dict[str, dict[tuple[float, float], float]]:
    distance_maps: dict[str, dict[tuple[float, float], float]] = {}
    for shelter_id, node in shelter_node_by_id.items():
        if node not in graph:
            continue
        distance_maps[shelter_id] = nx.single_source_dijkstra_path_length(
            graph, node, weight="length_m"
        )
    return distance_maps

