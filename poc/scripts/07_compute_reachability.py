#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys

import geopandas as gpd
import matplotlib.pyplot as plt
from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import PROCESSED_PATHS
from core.io_utils import normalize_feature_collection, read_geojson, write_geojson
from core.reachability import (
    build_component_index,
    build_traversable_graph,
    compute_shelter_distance_maps,
    generate_grid_origins_3857,
    node_arrays_for_snapping,
    snap_points_to_nodes,
    transform_points,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Phase 4: compute wheelchair reachability from grid origins to shelters."
    )
    parser.add_argument(
        "--study-area",
        type=Path,
        default=PROCESSED_PATHS["study_area"],
        help="Study area GeoJSON path.",
    )
    parser.add_argument(
        "--shelters",
        type=Path,
        default=PROCESSED_PATHS["shelters"],
        help="Shelters GeoJSON path.",
    )
    parser.add_argument(
        "--constrained-network",
        type=Path,
        default=PROCESSED_PATHS["network_edges_constrained"],
        help="Constrained network GeoJSON from Phase 3.",
    )
    parser.add_argument(
        "--grid-spacing-m",
        type=float,
        default=400.0,
        help="Origin grid spacing in meters (EPSG:3857).",
    )
    parser.add_argument(
        "--max-snap-distance-m",
        type=float,
        default=300.0,
        help="Maximum snap distance from origin/shelter to traversable network node.",
    )
    parser.add_argument(
        "--reachability-output",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "reachability_result.geojson",
        help="Reachability output GeoJSON path.",
    )
    parser.add_argument(
        "--origin-output",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "origin_points.geojson",
        help="Origin points output GeoJSON path.",
    )
    parser.add_argument(
        "--snapped-output",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "snapped_origins.geojson",
        help="Snapped origins output GeoJSON path.",
    )
    parser.add_argument(
        "--figure-output",
        type=Path,
        default=ROOT / "outputs" / "figures" / "reachability_map.png",
        help="Reachability map figure output path.",
    )
    parser.add_argument(
        "--report-output",
        type=Path,
        default=ROOT / "outputs" / "reports" / "phase4_reachability_report.md",
        help="Phase 4 report output path.",
    )
    return parser.parse_args()


def _feature_point(origin_id: str, point_4326: Point, props: dict) -> dict:
    merged = {"origin_id": origin_id}
    merged.update(props)
    return {
        "type": "Feature",
        "properties": merged,
        "geometry": {"type": "Point", "coordinates": [float(point_4326.x), float(point_4326.y)]},
    }


def _snap_shelters_to_nodes(
    shelters_fc: dict,
    node_keys_lonlat,
    node_xy_3857,
    max_snap_distance_m: float,
):
    shelter_ids: list[str] = []
    shelters_4326: list[Point] = []
    for ft in shelters_fc.get("features", []):
        props = ft.get("properties") or {}
        sid = str(props.get("shelter_id", ""))
        geom = shape(ft.get("geometry"))
        if not sid or geom.is_empty or geom.geom_type != "Point":
            continue
        shelter_ids.append(sid)
        shelters_4326.append(Point(float(geom.x), float(geom.y)))

    shelters_3857 = transform_points(shelters_4326, from_epsg=4326, to_epsg=3857)
    snap_results = snap_points_to_nodes(
        point_ids=shelter_ids,
        points_3857=shelters_3857,
        points_4326=shelters_4326,
        node_keys_lonlat=node_keys_lonlat,
        node_xy_3857=node_xy_3857,
        max_snap_distance_m=max_snap_distance_m,
    )

    snapped_by_id = {
        r.origin_id: r.node_key
        for r in snap_results
        if r.snapped and r.node_key is not None
    }
    snap_meta = {r.origin_id: r for r in snap_results}
    return snapped_by_id, snap_meta


def save_reachability_map(
    study_fc: dict,
    network_fc: dict,
    shelter_fc: dict,
    reachability_fc: dict,
    out_path: Path,
) -> None:
    study_gdf = gpd.GeoDataFrame.from_features(study_fc.get("features", []), crs="EPSG:4326")
    network_gdf = gpd.GeoDataFrame.from_features(network_fc.get("features", []), crs="EPSG:4326")
    shelter_gdf = gpd.GeoDataFrame.from_features(shelter_fc.get("features", []), crs="EPSG:4326")
    result_gdf = gpd.GeoDataFrame.from_features(reachability_fc.get("features", []), crs="EPSG:4326")

    fig, ax = plt.subplots(figsize=(10, 8))
    if not study_gdf.empty:
        study_gdf.plot(ax=ax, facecolor="#d8f3dc", edgecolor="#2d6a4f", linewidth=1.2, alpha=0.25)
    if not network_gdf.empty:
        traversable = network_gdf[network_gdf["blocked"] != True]
        traversable.plot(ax=ax, color="#b0b0b0", linewidth=0.35, alpha=0.6)

    snapped_reachable = result_gdf[(result_gdf["snapped"] == True) & (result_gdf["reachable"] == True)]
    snapped_unreachable = result_gdf[(result_gdf["snapped"] == True) & (result_gdf["reachable"] == False)]
    unsnapped = result_gdf[result_gdf["snapped"] == False]

    if not snapped_reachable.empty:
        snapped_reachable.plot(
            ax=ax, color="#2a9d8f", marker="o", markersize=24, label="reachable origins", zorder=3
        )
    if not snapped_unreachable.empty:
        snapped_unreachable.plot(
            ax=ax, color="#d62828", marker="o", markersize=24, label="unreachable origins", zorder=3
        )
    if not unsnapped.empty:
        unsnapped.plot(
            ax=ax, color="#6c757d", marker="x", markersize=28, label="excluded (unsnapped)", zorder=3
        )
    if not shelter_gdf.empty:
        shelter_gdf.plot(
            ax=ax, color="#1d4ed8", marker="*", markersize=120, label="shelters", zorder=4
        )

    ax.set_title("Phase 4 Reachability: Grid Origins to Shelters")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.grid(True, linestyle=":", alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def main() -> None:
    args = parse_args()

    study_fc = read_geojson(args.study_area)
    shelters_fc = read_geojson(args.shelters)
    constrained_fc = read_geojson(args.constrained_network)

    study_geoms = [shape(ft.get("geometry")) for ft in study_fc.get("features", [])]
    study_geoms = [g for g in study_geoms if not g.is_empty]
    if not study_geoms:
        raise ValueError("Study area is empty")
    study_geom_4326 = gpd.GeoSeries(study_geoms, crs="EPSG:4326").union_all()
    study_geom_3857 = gpd.GeoSeries([study_geom_4326], crs="EPSG:4326").to_crs(3857).iloc[0]
    study_props = (study_fc.get("features", [{}])[0].get("properties") or {})
    scope_city = study_props.get("city", "")
    scope_subregion = study_props.get("subregion", "")

    graph = build_traversable_graph(constrained_fc)
    node_keys = list(graph.nodes)
    node_keys_lonlat, node_xy_3857 = node_arrays_for_snapping(node_keys)
    component_map = build_component_index(graph)

    origin_pts_3857 = generate_grid_origins_3857(study_geom_3857, spacing_m=args.grid_spacing_m)
    origin_ids = [f"O{i:05d}" for i in range(1, len(origin_pts_3857) + 1)]
    origin_pts_4326 = transform_points(origin_pts_3857, from_epsg=3857, to_epsg=4326)

    origin_snap_results = snap_points_to_nodes(
        point_ids=origin_ids,
        points_3857=origin_pts_3857,
        points_4326=origin_pts_4326,
        node_keys_lonlat=node_keys_lonlat,
        node_xy_3857=node_xy_3857,
        max_snap_distance_m=args.max_snap_distance_m,
    )

    shelter_node_by_id, shelter_snap_meta = _snap_shelters_to_nodes(
        shelters_fc=shelters_fc,
        node_keys_lonlat=node_keys_lonlat,
        node_xy_3857=node_xy_3857,
        max_snap_distance_m=args.max_snap_distance_m,
    )
    shelter_distance_maps = compute_shelter_distance_maps(graph, shelter_node_by_id)
    shelter_comp_ids = {
        sid: component_map[node]
        for sid, node in shelter_node_by_id.items()
        if node in component_map
    }

    origin_point_features: list[dict] = []
    snapped_origin_features: list[dict] = []
    reachability_features: list[dict] = []

    snapped_count = 0
    excluded_count = 0
    reachable_count = 0
    unreachable_count = 0
    exclusion_reasons: Counter[str] = Counter()

    for res in origin_snap_results:
        origin_point_features.append(
            _feature_point(
                origin_id=res.origin_id,
                point_4326=Point(res.origin_lon, res.origin_lat),
                props={"snapped": bool(res.snapped)},
            )
        )

        reachable = False
        nearest_shelter_id = None
        network_distance_m = None
        exclusion_reason = res.exclusion_reason

        if res.snapped and res.node_key is not None:
            snapped_count += 1
            snapped_origin_features.append(
                _feature_point(
                    origin_id=res.origin_id,
                    point_4326=Point(res.origin_lon, res.origin_lat),
                    props={
                        "snapped": True,
                        "snap_distance_m": round(float(res.snap_distance_m or 0.0), 2),
                        "node_lon": float(res.node_key[0]),
                        "node_lat": float(res.node_key[1]),
                    },
                )
            )

            origin_comp = component_map.get(res.node_key)
            if origin_comp is None:
                reachable = False
                exclusion_reason = "origin_node_not_in_component_index"
            else:
                candidate_shelters = [
                    sid for sid, comp_id in shelter_comp_ids.items() if comp_id == origin_comp
                ]
                if not candidate_shelters:
                    reachable = False
                    exclusion_reason = "no_path_to_any_shelter"
                else:
                    best_sid = None
                    best_dist = None
                    for sid in candidate_shelters:
                        d = shelter_distance_maps.get(sid, {}).get(res.node_key)
                        if d is None:
                            continue
                        if best_dist is None or d < best_dist:
                            best_dist = float(d)
                            best_sid = sid
                    if best_sid is None:
                        reachable = False
                        exclusion_reason = "distance_map_missing"
                    else:
                        reachable = True
                        nearest_shelter_id = best_sid
                        network_distance_m = best_dist
                        exclusion_reason = None
        else:
            excluded_count += 1
            exclusion_reasons[exclusion_reason or "unknown_exclusion"] += 1

        if res.snapped and not reachable:
            unreachable_count += 1
        elif res.snapped and reachable:
            reachable_count += 1

        reachability_features.append(
            _feature_point(
                origin_id=res.origin_id,
                point_4326=Point(res.origin_lon, res.origin_lat),
                props={
                    "snapped": bool(res.snapped),
                    "reachable": bool(reachable),
                    "nearest_shelter_id": nearest_shelter_id,
                    "snap_distance_m": round(float(res.snap_distance_m), 2)
                    if res.snap_distance_m is not None
                    else None,
                    "network_distance_m": round(float(network_distance_m), 2)
                    if network_distance_m is not None
                    else None,
                    "exclusion_reason": exclusion_reason,
                    "notes": "reachable means at least one path exists to any snapped shelter node in constrained graph",
                },
            )
        )

    reachability_fc = normalize_feature_collection("reachability_result", reachability_features)
    origin_fc = normalize_feature_collection("origin_points", origin_point_features)
    snapped_fc = normalize_feature_collection("snapped_origins", snapped_origin_features)

    write_geojson(args.reachability_output, reachability_fc)
    write_geojson(args.origin_output, origin_fc)
    write_geojson(args.snapped_output, snapped_fc)
    save_reachability_map(
        study_fc=study_fc,
        network_fc=constrained_fc,
        shelter_fc=shelters_fc,
        reachability_fc=reachability_fc,
        out_path=args.figure_output,
    )

    unsnapped_shelters = [
        sid for sid, snap in shelter_snap_meta.items() if not snap.snapped
    ]
    lines = [
        "# Phase 4 Reachability Report",
        "",
        "## Inputs",
        f"- constrained_network: {args.constrained_network}",
        f"- study_area: {args.study_area}",
        f"- shelters: {args.shelters}",
        "",
        "## Assumptions",
        f"- scope_city: {scope_city}",
        f"- scope_subregion: {scope_subregion}",
        "- mobility profile: wheelchair users",
        "- blocked-edge rules inherited from Phase 3 (flood/stairs/non-walkable)",
        "- reachability definition: path existence to any shelter in constrained graph",
        "- travel distance/time cap: none",
        f"- origin grid spacing: {args.grid_spacing_m} m",
        f"- max snap distance: {args.max_snap_distance_m} m",
        "",
        "## Counts",
        f"- origins_generated: {len(origin_snap_results)}",
        f"- origins_snapped: {snapped_count}",
        f"- origins_excluded: {excluded_count}",
        f"- origins_reachable: {reachable_count}",
        f"- origins_unreachable: {unreachable_count}",
        "",
        "## Exclusion reasons",
    ]
    if exclusion_reasons:
        for reason, cnt in sorted(exclusion_reasons.items()):
            lines.append(f"- {reason}: {cnt}")
    else:
        lines.append("- none")

    lines.extend(
        [
            "",
            "## Shelter snap status",
            f"- shelters_total: {len(shelter_snap_meta)}",
            f"- shelters_snapped: {len(shelter_node_by_id)}",
            f"- shelters_unsnapped: {len(unsnapped_shelters)}",
        ]
    )
    if unsnapped_shelters:
        lines.append(f"- unsnapped_shelter_ids: {unsnapped_shelters}")

    lines.extend(
        [
            "",
            "## Outputs",
            f"- reachability_geojson: {args.reachability_output}",
            f"- origin_points_geojson: {args.origin_output}",
            f"- snapped_origins_geojson: {args.snapped_output}",
            f"- reachability_map: {args.figure_output}",
        ]
    )
    args.report_output.parent.mkdir(parents=True, exist_ok=True)
    args.report_output.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote reachability -> {args.reachability_output}")
    print(f"wrote origins -> {args.origin_output}")
    print(f"wrote snapped origins -> {args.snapped_output}")
    print(f"wrote reachability map -> {args.figure_output}")
    print(f"wrote phase4 report -> {args.report_output}")


if __name__ == "__main__":
    main()
