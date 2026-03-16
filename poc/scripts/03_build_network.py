#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys
from typing import Any

import osmnx as ox
from shapely.geometry import mapping, shape

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import PROCESSED_PATHS, RAW_DIR, TARGET_CITY, TARGET_SUBREGION
from core.io_utils import normalize_feature_collection, read_geojson, write_geojson


def _first_polygon_geometry(study_area_fc: dict) -> dict:
    for feature in study_area_fc.get("features", []):
        geom = feature.get("geometry", {})
        if geom.get("type") in {"Polygon", "MultiPolygon"}:
            return geom
    raise ValueError("No Polygon/MultiPolygon found in study area GeoJSON")


def _scalar(v: Any) -> Any:
    if isinstance(v, (list, tuple)):
        if len(v) == 0:
            return None
        return v[0]
    return v


def build_osm_walk_network(study_area_path: Path, output_path: Path, min_edges: int) -> None:
    study_area_fc = read_geojson(study_area_path)
    area_geom = shape(_first_polygon_geometry(study_area_fc))
    if not area_geom.is_valid:
        area_geom = area_geom.buffer(0)

    # Mandatory OSM build path: no synthetic fallback.
    graph = ox.graph_from_polygon(area_geom, network_type="walk", simplify=True, retain_all=True)
    _, edges_gdf = ox.graph_to_gdfs(graph, nodes=True, edges=True, fill_edge_geometry=True)
    edges_gdf = edges_gdf.reset_index()

    if len(edges_gdf) < min_edges:
        raise RuntimeError(
            f"OSM edge count too small ({len(edges_gdf)} < {min_edges}). "
            "Synthetic/fallback geometry is not allowed."
        )

    raw_osm_dump_path = RAW_DIR / "network" / "network_osm_raw.geojson"
    raw_osm_dump_path.parent.mkdir(parents=True, exist_ok=True)
    edges_gdf.to_file(raw_osm_dump_path, driver="GeoJSON")

    features: list[dict] = []
    for _, row in edges_gdf.iterrows():
        highway = _scalar(row.get("highway"))
        foot = _scalar(row.get("foot"))
        access = _scalar(row.get("access"))
        osmid = _scalar(row.get("osmid"))
        stairs = "yes" if str(highway) == "steps" else "no"

        features.append(
            {
                "type": "Feature",
                "properties": {
                    "edge_id": f"{row.get('u')}_{row.get('v')}_{row.get('key')}",
                    "osmid": osmid,
                    "highway": highway,
                    "foot": foot,
                    "access": access,
                    "name": _scalar(row.get("name")),
                    "length_m": float(row.get("length")) if row.get("length") is not None else None,
                    "oneway": _scalar(row.get("oneway")),
                    "bridge": _scalar(row.get("bridge")),
                    "tunnel": _scalar(row.get("tunnel")),
                    "surface": _scalar(row.get("surface")),
                    "sidewalk": _scalar(row.get("sidewalk")),
                    "stairs": stairs,
                    "walkable": "yes",
                    "city": TARGET_CITY,
                    "subregion": TARGET_SUBREGION,
                    "source_dataset": "osm",
                    "source_provider": "OpenStreetMap",
                    "source_method": "osmnx.graph_from_polygon(network_type='walk')",
                    "download_date": date.today().isoformat(),
                },
                "geometry": mapping(row.geometry),
            }
        )

    out_fc = normalize_feature_collection("network_edges_osm_walk", features)
    write_geojson(output_path, out_fc)

    print(f"OSM raw edges saved -> {raw_osm_dump_path}")
    print(f"OSM normalized edges saved -> {output_path}")
    print(f"OSM edge count: {len(features)}")
    print("OSM source confirmed: OpenStreetMap via osmnx.graph_from_polygon")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build OSM-derived walkable network edges for the study area."
    )
    parser.add_argument(
        "--study-area",
        type=Path,
        default=PROCESSED_PATHS["study_area"],
        help="Path to study area GeoJSON (Polygon/MultiPolygon).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_PATHS["network_edges"],
        help="Path to normalized network edges GeoJSON output.",
    )
    parser.add_argument(
        "--min-edges",
        type=int,
        default=100,
        help="Minimum acceptable OSM edge count.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    build_osm_walk_network(args.study_area, args.output, args.min_edges)


if __name__ == "__main__":
    main()
