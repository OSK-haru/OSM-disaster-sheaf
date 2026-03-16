#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys

import geopandas as gpd
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon, mapping, shape

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import PROCESSED_PATHS, TARGET_CITY, TARGET_SUBREGION
from core.io_utils import normalize_feature_collection, read_geojson, write_geojson


OFFICIAL_GEOJSON_DIR = ROOT / "data" / "raw" / "関東局" / "A31a-24_83_10_GeoJSON" / "20_想定最大規模_kamisu_subset"
DEFAULT_TONE_UNIT_FILE = "A31a-20-24_83_8303030001_10.geojson"
INGEST_REPORT = ROOT / "outputs" / "reports" / "flood_official_ingest_report.md"


def _iter_polygonal_parts(geom):
    if geom.is_empty:
        return
    if isinstance(geom, Polygon):
        yield geom
    elif isinstance(geom, MultiPolygon):
        for part in geom.geoms:
            if not part.is_empty:
                yield part
    elif isinstance(geom, GeometryCollection):
        for g in geom.geoms:
            if isinstance(g, (Polygon, MultiPolygon)):
                yield from _iter_polygonal_parts(g)


def _flood_source_from_path(p: Path) -> str:
    return p.name.replace(".geojson", "")


def _prop_value(props: dict, *keys: str) -> str:
    for k in keys:
        v = props.get(k)
        if v not in (None, ""):
            return str(v)
    return ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Prepare official flood polygons for the study area from NLNI A31 data."
    )
    parser.add_argument(
        "--official-geojson-dir",
        type=Path,
        default=OFFICIAL_GEOJSON_DIR,
        help="Directory containing official NLNI flood GeoJSON tiles.",
    )
    parser.add_argument(
        "--target-unit-file",
        type=str,
        default=DEFAULT_TONE_UNIT_FILE,
        help="Target official unit GeoJSON filename (single-river scope).",
    )
    parser.add_argument(
        "--study-area",
        type=Path,
        default=PROCESSED_PATHS["study_area"],
        help="Study area GeoJSON path.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_PATHS["flood_polygons"],
        help="Output flood polygons GeoJSON path.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=INGEST_REPORT,
        help="Output ingestion report path.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    dataset_id = next(
        (part for part in args.official_geojson_dir.parts if part.startswith("A31")),
        "NLNI_A31_official",
    )

    study_fc = read_geojson(args.study_area)
    study_geom = shape(study_fc["features"][0]["geometry"])
    study_geom_m = gpd.GeoSeries([study_geom], crs="EPSG:4326").to_crs(3857).iloc[0]

    geojson_files = sorted(
        [
            p
            for p in args.official_geojson_dir.glob("*.geojson")
            if ":" not in p.name and p.name == args.target_unit_file
        ]
    )
    if not geojson_files:
        raise FileNotFoundError(
            f"Target official GeoJSON file not found: {args.target_unit_file} in {args.official_geojson_dir}"
        )

    out_features: list[dict] = []
    selected_units: list[dict] = []
    nearest_unit = None
    nearest_dist = float("inf")

    for p in geojson_files:
        gdf = gpd.read_file(p, bbox=study_geom.bounds)
        if gdf.empty:
            continue
        if gdf.crs is not None and gdf.crs.to_string() != "EPSG:4326":
            gdf = gdf.to_crs(4326)

        # Distance diagnostic for nearest official unit near current study area.
        gdf_m = gdf.to_crs(3857)
        dist = float(gdf_m.geometry.distance(study_geom_m).min())
        if dist < nearest_dist:
            nearest_dist = dist
            nearest_unit = p.name

        # Lightweight prefilter before exact clipping/intersection.
        sindex = gdf.sindex
        candidate_idx = sindex.query(study_geom, predicate="intersects")
        if len(candidate_idx) == 0:
            continue
        inter = gdf.iloc[candidate_idx]
        if inter.empty:
            continue

        selected_units.append(
            {
                "file": p.name,
                "total_features": int(len(gdf)),
                "intersecting_features": int(len(inter)),
                "river_name": _prop_value(inter.iloc[0].to_dict(), "A31a_202", "A31_202"),
                "unit_code": _prop_value(inter.iloc[0].to_dict(), "A31a_201", "A31_201"),
            }
        )

        for _, row in inter.iterrows():
            clipped = row.geometry.intersection(study_geom)
            for geom in _iter_polygonal_parts(clipped):
                props = row.to_dict()
                unit_code = _prop_value(props, "A31a_201", "A31_201") or _flood_source_from_path(p)
                river_name = _prop_value(props, "A31a_202", "A31_202")
                feature_id = str(props.get("FID", ""))
                flood_id = f"{unit_code}_{feature_id}" if feature_id else unit_code

                out_features.append(
                    {
                        "type": "Feature",
                        "properties": {
                            "flood_id": flood_id,
                            "scenario": "assumed_maximum",
                            "flooded": True,
                            "flood_source": "official",
                            "hazard_type": "flood",
                            "source_dataset": dataset_id,
                            "source_provider": "National Land Numerical Information (MLIT)",
                            "source_path": str(p),
                            "source_unit_code": unit_code,
                            "river_name": river_name,
                            "city": TARGET_CITY,
                            "subregion": TARGET_SUBREGION,
                            "ingestion_date": date.today().isoformat(),
                        },
                        "geometry": mapping(geom),
                    }
                )

    out_fc = normalize_feature_collection("flood_polygons_official", out_features)
    write_geojson(args.output, out_fc)

    report_lines = [
        "# Official Flood Ingestion Report",
        "",
        "## Source",
        f"- directory: {args.official_geojson_dir}",
        f"- target_unit_file: {args.target_unit_file}",
        "- dataset family: National Land Numerical Information A31 flood inundation assumption polygons",
        "- scenario: assumed maximum scale",
        "",
        "## Study area extraction",
        f"- study_area file: {args.study_area}",
        "- extraction rule: polygon intersection with study_area geometry",
        f"- selected unit files: {len(selected_units)}",
        f"- extracted polygon features: {len(out_features)}",
        "",
        "## Smallest official unit diagnostic",
        f"- nearest official unit to study_area: {nearest_unit}",
        f"- nearest distance (meters, EPSG:3857 approx): {nearest_dist}",
        "",
        "## Notes",
    ]
    if selected_units:
        report_lines.append("- Official polygons intersect study_area and were clipped to study_area.")
    else:
        report_lines.append(
            "- No official polygons intersected current study_area. Output is empty but official-data based."
        )
        report_lines.append(
            "- This indicates a coverage mismatch between current study_area seed and available official unit extents."
        )
    report_lines.append(
        "- No synthetic fallback geometry was used."
    )
    report_lines.append(
        "- Downstream logic remains unchanged; only flood input was replaced."
    )
    if selected_units:
        report_lines.extend(["", "## Selected official units"])
        for u in selected_units:
            report_lines.append(
                f"- {u['file']} (unit={u['unit_code']}, river={u['river_name']}, total={u['total_features']}, intersect={u['intersecting_features']})"
            )

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print(f"wrote official flood polygons -> {args.output}")
    print(f"wrote ingest report -> {args.report}")
    print(f"selected_units={len(selected_units)} extracted_features={len(out_features)}")


if __name__ == "__main__":
    main()
