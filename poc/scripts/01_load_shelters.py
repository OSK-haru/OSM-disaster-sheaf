#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys

import geopandas as gpd
from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import (
    PROCESSED_PATHS,
    RAW_PATHS,
    SHELTER_SCOPE_BUFFER_M,
    TARGET_CITY,
    TARGET_SUBREGION,
)
from core.io_utils import normalize_feature_collection, read_geojson, write_geojson


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Normalize shelters and apply explicit study-area scope filtering."
    )
    parser.add_argument(
        "--raw-shelters",
        type=Path,
        default=RAW_PATHS["shelters"],
        help="Input shelter seed GeoJSON.",
    )
    parser.add_argument(
        "--study-area",
        type=Path,
        default=PROCESSED_PATHS["study_area"],
        help="Study area GeoJSON used for shelter scope filtering.",
    )
    parser.add_argument(
        "--study-area-fallback",
        type=Path,
        default=RAW_PATHS["study_area"],
        help="Fallback study area when processed study area is missing.",
    )
    parser.add_argument(
        "--buffer-m",
        type=float,
        default=float(SHELTER_SCOPE_BUFFER_M),
        help="Meters around study area to retain nearby shelters.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_PATHS["shelters"],
        help="Output normalized shelters GeoJSON.",
    )
    parser.add_argument(
        "--scope-report",
        type=Path,
        default=Path("outputs/reports/shelter_scope_report.md"),
        help="Output scope report path.",
    )
    return parser.parse_args()


def _load_study_area_geom(study_path: Path, fallback_path: Path):
    selected = study_path if study_path.exists() else fallback_path
    study_fc = read_geojson(selected)
    geoms = [shape(ft.get("geometry", {})) for ft in study_fc.get("features", [])]
    geoms = [g for g in geoms if not g.is_empty]
    if not geoms:
        raise ValueError(f"No valid geometry found in study area file: {selected}")
    return selected, gpd.GeoSeries(geoms, crs="EPSG:4326").union_all()


def _as_point_geometry(feature: dict) -> Point | None:
    geom = feature.get("geometry", {})
    if geom.get("type") != "Point":
        return None
    coords = geom.get("coordinates", [])
    if len(coords) != 2:
        return None
    x, y = coords
    if x is None or y is None:
        return None
    return Point(x, y)


def main() -> None:
    args = parse_args()
    scope_rule = f"inside_study_area_or_within_{int(args.buffer_m)}m_buffer"

    raw = read_geojson(args.raw_shelters)
    study_path_used, study_geom = _load_study_area_geom(args.study_area, args.study_area_fallback)

    raw_records: list[dict] = []
    for idx, feature in enumerate(raw.get("features", []), start=1):
        point = _as_point_geometry(feature)
        if point is None:
            continue
        props = feature.get("properties", {})
        raw_records.append(
            {
                "feature": feature,
                "point": point,
                "shelter_id": props.get("id", f"S{idx}"),
                "name": props.get("name", f"shelter_{idx}"),
                "capacity": int(props.get("capacity", 0)),
                "source_dataset": props.get("source", "unknown"),
            }
        )

    if not raw_records:
        write_geojson(args.output, normalize_feature_collection("shelters_normalized", []))
        print(f"wrote 0 shelters -> {args.output}")
        return

    shelter_gdf = gpd.GeoDataFrame(raw_records, geometry="point", crs="EPSG:4326").to_crs(3857)
    study_3857 = gpd.GeoSeries([study_geom], crs="EPSG:4326").to_crs(3857).iloc[0]
    distances_m = shelter_gdf.geometry.distance(study_3857)
    inside_flags = shelter_gdf.geometry.apply(study_3857.covers)
    keep_flags = inside_flags | (distances_m <= args.buffer_m)

    kept_features: list[dict] = []
    inside_count = 0
    buffered_count = 0
    excluded_count = 0

    for idx, row in shelter_gdf.iterrows():
        dist_m = float(distances_m.loc[idx])
        inside = bool(inside_flags.loc[idx])
        keep = bool(keep_flags.loc[idx])
        if not keep:
            excluded_count += 1
            continue

        if inside:
            inside_count += 1
            scope_status = "inside_study_area"
        else:
            buffered_count += 1
            scope_status = "within_buffer"

        kept_features.append(
            {
                "type": "Feature",
                "properties": {
                    "shelter_id": row["shelter_id"],
                    "name": row["name"],
                    "capacity": row["capacity"],
                    "city": TARGET_CITY,
                    "subregion": TARGET_SUBREGION,
                    "source_dataset": row["source_dataset"],
                    "ingestion_date": date.today().isoformat(),
                    "within_study_area": inside,
                    "distance_to_study_area_m": round(dist_m, 1),
                    "shelter_scope_status": scope_status,
                    "shelter_scope_buffer_m": float(args.buffer_m),
                    "shelter_scope_rule": scope_rule,
                },
                "geometry": row["feature"].get("geometry"),
            }
        )

    write_geojson(args.output, normalize_feature_collection("shelters_normalized", kept_features))

    report_lines = [
        "# Shelter Scope Report",
        "",
        "## Rule",
        f"- rule: {scope_rule}",
        f"- buffer_m: {args.buffer_m}",
        f"- study_area_path_used: {study_path_used}",
        "",
        "## Counts",
        f"- raw_shelters: {len(raw_records)}",
        f"- kept_shelters: {len(kept_features)}",
        f"- inside_study_area: {inside_count}",
        f"- within_buffer: {buffered_count}",
        f"- excluded_as_distant: {excluded_count}",
    ]
    args.scope_report.parent.mkdir(parents=True, exist_ok=True)
    args.scope_report.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print(f"wrote {len(kept_features)} shelters -> {args.output}")
    print(f"wrote shelter scope report -> {args.scope_report}")


if __name__ == "__main__":
    main()
