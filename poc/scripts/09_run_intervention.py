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
from core.intervention import choose_single_intervention
from core.io_utils import normalize_feature_collection, read_geojson, write_geojson
from core.reachability import (
    build_component_index,
    compute_shelter_distance_maps,
    node_arrays_for_snapping,
    snap_points_to_nodes,
    transform_points,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Phase 6: run one intervention scenario and compare with baseline."
    )
    parser.add_argument(
        "--constrained-network",
        type=Path,
        default=PROCESSED_PATHS["network_edges_constrained"],
        help="Constrained network GeoJSON (Phase 3 baseline).",
    )
    parser.add_argument(
        "--shelters",
        type=Path,
        default=PROCESSED_PATHS["shelters"],
        help="Baseline shelters GeoJSON.",
    )
    parser.add_argument(
        "--study-area",
        type=Path,
        default=PROCESSED_PATHS["study_area"],
        help="Study area GeoJSON.",
    )
    parser.add_argument(
        "--baseline-reachability",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "reachability_result.geojson",
        help="Baseline reachability GeoJSON from Phase 4.",
    )
    parser.add_argument(
        "--baseline-snapped-origins",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "snapped_origins.geojson",
        help="Baseline snapped origins GeoJSON from Phase 4.",
    )
    parser.add_argument(
        "--baseline-failure-reason",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "failure_reason.geojson",
        help="Baseline failure reason GeoJSON from Phase 5.",
    )
    parser.add_argument(
        "--max-snap-distance-m",
        type=float,
        default=300.0,
        help="Shelter snapping distance used for intervention recomputation.",
    )
    parser.add_argument(
        "--intervention-reachability-output",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "intervention_reachability_result.geojson",
        help="Intervention reachability output GeoJSON.",
    )
    parser.add_argument(
        "--comparison-output",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "intervention_comparison.geojson",
        help="Intervention comparison GeoJSON.",
    )
    parser.add_argument(
        "--changed-output",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "intervention_changed_origins.geojson",
        help="Changed-origin subset GeoJSON.",
    )
    parser.add_argument(
        "--figure-output",
        type=Path,
        default=ROOT / "outputs" / "figures" / "intervention_comparison.png",
        help="Intervention comparison map.",
    )
    parser.add_argument(
        "--report-output",
        type=Path,
        default=ROOT / "outputs" / "reports" / "phase6_intervention_report.md",
        help="Phase 6 report path.",
    )
    return parser.parse_args()


def _feature_point(origin_id: str, point: Point, props: dict) -> dict:
    p = {"origin_id": origin_id}
    p.update(props)
    return {
        "type": "Feature",
        "properties": p,
        "geometry": {"type": "Point", "coordinates": [float(point.x), float(point.y)]},
    }


def _snap_shelters_to_graph(
    shelters_fc: dict,
    node_keys: list[tuple[float, float]],
    max_snap_distance_m: float,
) -> dict[str, tuple[float, float]]:
    shelter_ids: list[str] = []
    shelter_pts_4326: list[Point] = []
    for ft in shelters_fc.get("features", []):
        props = ft.get("properties") or {}
        sid = str(props.get("shelter_id", ""))
        geom = shape(ft.get("geometry"))
        if sid and geom.geom_type == "Point" and not geom.is_empty:
            shelter_ids.append(sid)
            shelter_pts_4326.append(Point(float(geom.x), float(geom.y)))

    shelter_pts_3857 = transform_points(shelter_pts_4326, from_epsg=4326, to_epsg=3857)
    node_lonlat, node_xy_3857 = node_arrays_for_snapping(node_keys)
    snaps = snap_points_to_nodes(
        point_ids=shelter_ids,
        points_3857=shelter_pts_3857,
        points_4326=shelter_pts_4326,
        node_keys_lonlat=node_lonlat,
        node_xy_3857=node_xy_3857,
        max_snap_distance_m=max_snap_distance_m,
    )
    return {r.origin_id: r.node_key for r in snaps if r.snapped and r.node_key is not None}


def save_intervention_map(
    study_fc: dict,
    comparison_fc: dict,
    shelters_fc: dict,
    intervention_shelter: dict | None,
    out_path: Path,
) -> None:
    study_gdf = gpd.GeoDataFrame.from_features(study_fc.get("features", []), crs="EPSG:4326")
    comp_gdf = gpd.GeoDataFrame.from_features(comparison_fc.get("features", []), crs="EPSG:4326")
    shelter_gdf = gpd.GeoDataFrame.from_features(shelters_fc.get("features", []), crs="EPSG:4326")

    fig, ax = plt.subplots(figsize=(10, 8))
    if not study_gdf.empty:
        study_gdf.plot(ax=ax, facecolor="#f1faee", edgecolor="#457b9d", linewidth=1.2, alpha=0.25)

    colors = {
        "unchanged_reachable": "#2a9d8f",
        "unchanged_unreachable": "#d62828",
        "improved": "#1d4ed8",
        "worsened": "#7b2cbf",
    }
    if not comp_gdf.empty:
        for ctype, sub in comp_gdf.groupby("change_type"):
            sub.plot(
                ax=ax,
                color=colors.get(ctype, "#6c757d"),
                marker="o",
                markersize=28,
                alpha=0.9,
                label=f"{ctype} ({len(sub)})",
                zorder=3,
            )

    if not shelter_gdf.empty:
        shelter_gdf.plot(ax=ax, color="#1f5fbf", marker="*", markersize=120, label="baseline shelters", zorder=4)

    if intervention_shelter is not None:
        p = intervention_shelter["point"]
        gpd.GeoSeries([Point(float(p[0]), float(p[1]))], crs="EPSG:4326").plot(
            ax=ax,
            color="#ffb703",
            marker="*",
            markersize=160,
            label="intervention shelter",
            zorder=5,
        )

    ax.set_title("Phase 6 Intervention Comparison")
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

    constrained_fc = read_geojson(args.constrained_network)
    shelters_fc = read_geojson(args.shelters)
    study_fc = read_geojson(args.study_area)
    baseline_fc = read_geojson(args.baseline_reachability)
    snapped_fc = read_geojson(args.baseline_snapped_origins)
    failure_fc = read_geojson(args.baseline_failure_reason)

    # Build baseline graph and shelter nodes for intervention selection.
    from core.reachability import build_traversable_graph

    baseline_graph = build_traversable_graph(constrained_fc)
    baseline_node_keys = list(baseline_graph.nodes)
    shelter_node_by_id = _snap_shelters_to_graph(
        shelters_fc=shelters_fc,
        node_keys=baseline_node_keys,
        max_snap_distance_m=args.max_snap_distance_m,
    )
    if not shelter_node_by_id:
        raise RuntimeError("No shelters could be snapped to traversable network; cannot run intervention.")

    scenario, intervention_graph = choose_single_intervention(
        constrained_fc=constrained_fc,
        reachability_fc=baseline_fc,
        snapped_fc=snapped_fc,
        failure_fc=failure_fc,
        shelter_node_by_id=shelter_node_by_id,
    )

    intervention_shelter_meta = None
    intervention_shelter_nodes = dict(shelter_node_by_id)
    if scenario.added_shelter is not None:
        sid = str(scenario.added_shelter["shelter_id"])
        n = scenario.added_shelter["node"]
        intervention_shelter_nodes[sid] = (float(n[0]), float(n[1]))
        intervention_shelter_meta = {
            "shelter_id": sid,
            "point": (float(n[0]), float(n[1])),
            "target_component_id": int(scenario.added_shelter["target_component_id"]),
            "target_component_unreachable_count": int(
                scenario.added_shelter["target_component_unreachable_count"]
            ),
            "origin_id_anchor": str(scenario.added_shelter["origin_id_anchor"]),
        }

    comp_map = build_component_index(intervention_graph)
    shelter_comp_ids = {
        sid: comp_map[n]
        for sid, n in intervention_shelter_nodes.items()
        if n in comp_map
    }
    distance_maps = compute_shelter_distance_maps(intervention_graph, intervention_shelter_nodes)

    snapped_by_id = {
        (ft.get("properties") or {}).get("origin_id"): ft.get("properties") or {}
        for ft in snapped_fc.get("features", [])
    }
    baseline_failure_by_origin = {
        (ft.get("properties") or {}).get("origin_id"): (ft.get("properties") or {}).get(
            "failure_reason_category"
        )
        for ft in failure_fc.get("features", [])
    }

    intervention_features: list[dict] = []
    comparison_features: list[dict] = []
    changed_features: list[dict] = []

    baseline_unreachable_total = 0
    baseline_unreachable_true = 0
    intervention_unreachable_total = 0
    intervention_unreachable_true = 0
    improved_count = 0
    worsened_count = 0
    affected_categories: Counter[str] = Counter()

    for ft in baseline_fc.get("features", []):
        p = ft.get("properties") or {}
        geom = shape(ft.get("geometry"))
        origin_id = p.get("origin_id")
        snapped = bool(p.get("snapped"))
        baseline_reachable = bool(p.get("reachable"))
        baseline_excl = p.get("exclusion_reason")

        if not baseline_reachable:
            baseline_unreachable_total += 1
            if snapped and baseline_excl == "no_path_to_any_shelter":
                baseline_unreachable_true += 1

        intervention_reachable = False
        intervention_excl = baseline_excl if not snapped else "no_path_to_any_shelter"
        intervention_nearest_shelter_id = None
        intervention_network_distance_m = None

        if snapped:
            sp = snapped_by_id.get(origin_id) or {}
            node = (float(sp.get("node_lon")), float(sp.get("node_lat")))
            comp_id = comp_map.get(node)
            if comp_id is None:
                intervention_excl = "origin_node_not_in_component_index"
                intervention_reachable = False
            else:
                candidate_shelters = [
                    sid for sid, sid_comp in shelter_comp_ids.items() if sid_comp == comp_id
                ]
                if candidate_shelters:
                    best_sid = None
                    best_dist = None
                    for sid in candidate_shelters:
                        d = distance_maps.get(sid, {}).get(node)
                        if d is None:
                            continue
                        if best_dist is None or d < best_dist:
                            best_dist = float(d)
                            best_sid = sid
                    if best_sid is not None:
                        intervention_reachable = True
                        intervention_excl = None
                        intervention_nearest_shelter_id = best_sid
                        intervention_network_distance_m = best_dist
                    else:
                        intervention_reachable = False
                        intervention_excl = "distance_map_missing"
                else:
                    intervention_reachable = False
                    intervention_excl = "no_path_to_any_shelter"
        else:
            intervention_reachable = False

        if not intervention_reachable:
            intervention_unreachable_total += 1
            if snapped and intervention_excl == "no_path_to_any_shelter":
                intervention_unreachable_true += 1

        if (not baseline_reachable) and intervention_reachable:
            change_type = "improved"
            improved_count += 1
            cat = baseline_failure_by_origin.get(origin_id)
            if cat is not None:
                affected_categories[cat] += 1
        elif baseline_reachable and (not intervention_reachable):
            change_type = "worsened"
            worsened_count += 1
        elif baseline_reachable and intervention_reachable:
            change_type = "unchanged_reachable"
        else:
            change_type = "unchanged_unreachable"
        status_changed = baseline_reachable != intervention_reachable

        intervention_features.append(
            _feature_point(
                origin_id=str(origin_id),
                point=Point(float(geom.x), float(geom.y)),
                props={
                    "snapped": snapped,
                    "reachable": intervention_reachable,
                    "nearest_shelter_id": intervention_nearest_shelter_id,
                    "network_distance_m": round(float(intervention_network_distance_m), 2)
                    if intervention_network_distance_m is not None
                    else None,
                    "exclusion_reason": intervention_excl,
                    "intervention_id": scenario.intervention_id,
                    "intervention_type": scenario.intervention_type,
                },
            )
        )

        comp_props = {
            "origin_id": str(origin_id),
            "snapped": snapped,
            "baseline_reachable": baseline_reachable,
            "intervention_reachable": intervention_reachable,
            "status_changed": status_changed,
            "change_type": change_type,
            "baseline_failure_reason": baseline_failure_by_origin.get(origin_id),
            "baseline_exclusion_reason": baseline_excl,
            "intervention_exclusion_reason": intervention_excl,
            "intervention_id": scenario.intervention_id,
            "intervention_type": scenario.intervention_type,
            "intervention_note": scenario.intervention_note,
            "notes": "single hypothetical intervention scenario for planning experiment",
        }
        comp_feature = _feature_point(
            origin_id=str(origin_id),
            point=Point(float(geom.x), float(geom.y)),
            props=comp_props,
        )
        comparison_features.append(comp_feature)
        if status_changed:
            changed_features.append(comp_feature)

    intervention_fc = normalize_feature_collection(
        "intervention_reachability_result", intervention_features
    )
    comparison_fc = normalize_feature_collection("intervention_comparison", comparison_features)
    changed_fc = normalize_feature_collection("intervention_changed_origins", changed_features)

    write_geojson(args.intervention_reachability_output, intervention_fc)
    write_geojson(args.comparison_output, comparison_fc)
    write_geojson(args.changed_output, changed_fc)
    save_intervention_map(
        study_fc=study_fc,
        comparison_fc=comparison_fc,
        shelters_fc=shelters_fc,
        intervention_shelter=intervention_shelter_meta,
        out_path=args.figure_output,
    )

    lines = [
        "# Phase 6 Intervention Report",
        "",
        "## Intervention scenario",
        f"- intervention_id: {scenario.intervention_id}",
        f"- intervention_type: {scenario.intervention_type}",
        f"- intervention_note: {scenario.intervention_note}",
    ]
    if scenario.fallback_reason:
        lines.append(f"- selection_fallback_reason: {scenario.fallback_reason}")
    if scenario.selected_edge is not None:
        e = scenario.selected_edge
        lines.extend(
            [
                f"- selected_edge_u: {e['u']}",
                f"- selected_edge_v: {e['v']}",
                f"- selected_edge_blocked_reason: {e.get('blocked_reason')}",
                f"- selected_edge_potential_improved_origins: {e.get('potential_improved_origins')}",
            ]
        )
    if intervention_shelter_meta is not None:
        lines.extend(
            [
                f"- added_shelter_id: {intervention_shelter_meta['shelter_id']}",
                f"- added_shelter_anchor_origin: {intervention_shelter_meta['origin_id_anchor']}",
                f"- added_shelter_node_lonlat: {intervention_shelter_meta['point']}",
                f"- target_component_id: {intervention_shelter_meta['target_component_id']}",
                (
                    "- target_component_unreachable_count: "
                    f"{intervention_shelter_meta['target_component_unreachable_count']}"
                ),
            ]
        )

    lines.extend(
        [
            "",
            "## Comparison counts",
            f"- baseline_unreachable_total: {baseline_unreachable_total}",
            f"- intervention_unreachable_total: {intervention_unreachable_total}",
            f"- baseline_true_unreachable_no_path: {baseline_unreachable_true}",
            f"- intervention_true_unreachable_no_path: {intervention_unreachable_true}",
            f"- improved_origins_count: {improved_count}",
            f"- worsened_origins_count: {worsened_count}",
            "",
            "## Changed origins",
            (
                f"- changed_origin_ids: {[f['properties']['origin_id'] for f in changed_features]}"
                if changed_features
                else "- changed_origin_ids: []"
            ),
            "",
            "## Affected baseline failure categories (improved origins)",
        ]
    )
    if affected_categories:
        for cat, cnt in sorted(affected_categories.items()):
            lines.append(f"- {cat}: {cnt}")
    else:
        lines.append("- none")

    lines.extend(
        [
            "",
            "## Limitations",
            "- This is a single hypothetical planning experiment, not an official recommendation.",
            "- Unsnapped origins (`snap_distance_exceeded`) are unchanged by network/shelter intervention.",
            "- Baseline study area and wheelchair blocking rules are unchanged.",
            "",
            "## Outputs",
            f"- intervention_reachability_result: {args.intervention_reachability_output}",
            f"- intervention_comparison: {args.comparison_output}",
            f"- intervention_changed_origins: {args.changed_output}",
            f"- intervention_comparison_figure: {args.figure_output}",
        ]
    )
    args.report_output.parent.mkdir(parents=True, exist_ok=True)
    args.report_output.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote intervention reachability -> {args.intervention_reachability_output}")
    print(f"wrote intervention comparison -> {args.comparison_output}")
    print(f"wrote changed origins -> {args.changed_output}")
    print(f"wrote intervention figure -> {args.figure_output}")
    print(f"wrote phase6 report -> {args.report_output}")


if __name__ == "__main__":
    main()
