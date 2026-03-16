#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import geopandas as gpd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import PROCESSED_PATHS
from core.explanations import build_failure_explanations
from core.io_utils import normalize_feature_collection, read_geojson, write_geojson


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Phase 5: explain unreachable origins.")
    parser.add_argument(
        "--constrained-network",
        type=Path,
        default=PROCESSED_PATHS["network_edges_constrained"],
        help="Constrained network GeoJSON (Phase 3).",
    )
    parser.add_argument(
        "--reachability",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "reachability_result.geojson",
        help="Reachability result GeoJSON (Phase 4).",
    )
    parser.add_argument(
        "--snapped-origins",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "snapped_origins.geojson",
        help="Snapped origins GeoJSON (Phase 4).",
    )
    parser.add_argument(
        "--shelters",
        type=Path,
        default=PROCESSED_PATHS["shelters"],
        help="Shelters GeoJSON.",
    )
    parser.add_argument(
        "--study-area",
        type=Path,
        default=PROCESSED_PATHS["study_area"],
        help="Study area GeoJSON.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs" / "geojson" / "failure_reason.geojson",
        help="Failure reason output GeoJSON.",
    )
    parser.add_argument(
        "--map-output",
        type=Path,
        default=ROOT / "outputs" / "figures" / "failure_reason_map.png",
        help="Failure reason map output.",
    )
    parser.add_argument(
        "--report-output",
        type=Path,
        default=ROOT / "outputs" / "reports" / "phase5_failure_explanation_report.md",
        help="Phase 5 report output.",
    )
    return parser.parse_args()


def save_failure_map(
    study_fc: dict,
    constrained_fc: dict,
    shelters_fc: dict,
    failure_fc: dict,
    out_path: Path,
) -> None:
    study_gdf = gpd.GeoDataFrame.from_features(study_fc.get("features", []), crs="EPSG:4326")
    net_gdf = gpd.GeoDataFrame.from_features(constrained_fc.get("features", []), crs="EPSG:4326")
    shelter_gdf = gpd.GeoDataFrame.from_features(shelters_fc.get("features", []), crs="EPSG:4326")
    fail_gdf = gpd.GeoDataFrame.from_features(failure_fc.get("features", []), crs="EPSG:4326")

    fig, ax = plt.subplots(figsize=(10, 8))
    if not study_gdf.empty:
        study_gdf.plot(ax=ax, facecolor="#edf6f9", edgecolor="#457b9d", linewidth=1.2, alpha=0.25)
    if not net_gdf.empty:
        traversable = net_gdf[net_gdf["blocked"] != True]
        blocked = net_gdf[net_gdf["blocked"] == True]
        if not traversable.empty:
            traversable.plot(ax=ax, color="#b0b0b0", linewidth=0.35, alpha=0.55)
        if not blocked.empty:
            blocked.plot(ax=ax, color="#d62828", linewidth=0.45, alpha=0.45)

    colors = {
        "flood_and_stairs_barrier": "#7b2cbf",
        "flood_barrier": "#d62828",
        "stairs_barrier": "#ff9f1c",
        "non_walkable_barrier": "#2a9d8f",
        "isolated_network_fragment": "#264653",
        "mixed_or_unknown_boundary_barrier": "#6c757d",
    }
    if not fail_gdf.empty:
        for cat, sub in fail_gdf.groupby("failure_reason_category"):
            color = colors.get(cat, "#6c757d")
            sub.plot(
                ax=ax,
                color=color,
                marker="o",
                markersize=38,
                alpha=0.95,
                label=f"{cat} ({len(sub)})",
                zorder=4,
            )
    if not shelter_gdf.empty:
        shelter_gdf.plot(ax=ax, color="#1d4ed8", marker="*", markersize=120, label="shelters", zorder=5)

    ax.set_title("Phase 5 Failure Reasons (Unreachable Origins)")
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
    reach_fc = read_geojson(args.reachability)
    snapped_fc = read_geojson(args.snapped_origins)
    shelters_fc = read_geojson(args.shelters)
    study_fc = read_geojson(args.study_area)

    features, summary = build_failure_explanations(
        constrained_fc=constrained_fc,
        reachability_fc=reach_fc,
        snapped_fc=snapped_fc,
        shelters_fc=shelters_fc,
    )
    out_fc = normalize_feature_collection("failure_reason", features)
    write_geojson(args.output, out_fc)
    save_failure_map(study_fc, constrained_fc, shelters_fc, out_fc, args.map_output)

    lines = [
        "# Phase 5 Failure Explanation Report",
        "",
        "## Target",
        "- target set: origins with `no_path_to_any_shelter` from Phase 4",
        "",
        "## Counts",
        f"- target_unreachable_count: {summary['target_unreachable_count']}",
        f"- explained_feature_count: {summary['explained_feature_count']}",
        "",
        "## Category counts",
    ]
    for cat, cnt in sorted(summary["category_counts"].items()):
        lines.append(f"- {cat}: {cnt}")
    lines.extend(
        [
            "",
            "## Outputs",
            f"- failure_reason_geojson: {args.output}",
            f"- failure_reason_map: {args.map_output}",
        ]
    )
    args.report_output.parent.mkdir(parents=True, exist_ok=True)
    args.report_output.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote failure reason geojson -> {args.output}")
    print(f"wrote failure reason map -> {args.map_output}")
    print(f"wrote phase5 report -> {args.report_output}")


if __name__ == "__main__":
    main()
