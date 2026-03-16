#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import FLOOD_INPUT_CONTRACT, PROCESSED_PATHS
from core.feasibility import annotate_network_with_feasibility
from core.io_utils import read_geojson, write_geojson


def _plot_lines(ax, features: list[dict], color: str, linewidth: float, alpha: float) -> None:
    for ft in features:
        geom = ft.get("geometry", {})
        gtype = geom.get("type")
        if gtype == "LineString":
            coords = geom.get("coordinates", [])
            if len(coords) < 2:
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            ax.plot(xs, ys, color=color, linewidth=linewidth, alpha=alpha)
        elif gtype == "MultiLineString":
            for part in geom.get("coordinates", []):
                if len(part) < 2:
                    continue
                xs = [c[0] for c in part]
                ys = [c[1] for c in part]
                ax.plot(xs, ys, color=color, linewidth=linewidth, alpha=alpha)


def save_blocked_edges_figure(constrained_fc: dict, out_path: Path) -> None:
    feats = constrained_fc.get("features", [])
    blocked = [f for f in feats if (f.get("properties") or {}).get("blocked") is True]
    traversable = [f for f in feats if (f.get("properties") or {}).get("blocked") is not True]

    fig, ax = plt.subplots(figsize=(8, 6))
    _plot_lines(ax, traversable, color="#b8b8b8", linewidth=0.6, alpha=0.5)
    _plot_lines(ax, blocked, color="#d62828", linewidth=0.9, alpha=0.85)
    ax.set_title("Phase 3: Blocked Edges (Wheelchair Rules)")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.grid(True, linestyle=":", alpha=0.3)
    ax.plot([], [], color="#d62828", linewidth=2, label="blocked")
    ax.plot([], [], color="#b8b8b8", linewidth=2, label="traversable")
    ax.legend(loc="best")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def write_phase3_report(path: Path, summary: dict, constrained_path: Path, figure_path: Path) -> None:
    provisional = summary["flood_input_provisional"]
    scope_note = (
        "Current flood polygons are **provisional placeholder data** for logic development only."
        if provisional
        else "Flood polygons are sourced from official inundation polygons for this run."
    )
    reason_counts = {
        "flood_affected_edge": 0,
        "stairs": 0,
        "non_walkable_edge": 0,
    }
    reason_counts.update(summary["blocked_reason_counts"])

    lines = [
        "# Phase 3 Feasibility Report",
        "",
        "## Scope note",
        scope_note,
        (
            "They are not evidence-quality hazard data for final PoC conclusions."
            if provisional
            else "Provenance fields are retained in the flood input and constrained edges."
        ),
        "",
        "## Counts",
        f"- network features: {summary['network_feature_count']}",
        f"- blocked features: {summary['blocked_feature_count']}",
        f"- traversable features: {summary['traversable_feature_count']}",
        "",
        "## Blocking reason counts",
    ]
    for reason, cnt in sorted(reason_counts.items()):
        lines.append(f"- {reason}: {cnt}")

    flood_summary = summary["flood_contract_summary"]
    lines.extend(
        [
            "",
            "## Flood input contract check (v1)",
            f"- feature_count: {flood_summary['feature_count']}",
            f"- geometry_counts: {flood_summary['geometry_counts']}",
            f"- source_values: {flood_summary['source_values']}",
            f"- provisional: {summary['flood_input_provisional']}",
            "",
            "## Artifacts",
            f"- constrained edges: {constrained_path}",
            f"- blocked edge figure: {figure_path}",
            "",
            "## Replacement reminder",
            "Replace the flood input file only when newer official polygons become available.",
            "Downstream feasibility logic should remain unchanged as long as contract v1 is satisfied.",
            "",
            "## Remaining limitation",
            (
                f"- `non_walkable_edge` count is currently {reason_counts['non_walkable_edge']}."
                " This is expected for an OSM walk network where most extracted edges are already walk-oriented"
                " and explicit non-walkability tags are sparse."
            ),
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_flood_replacement_note(path: Path, provisional: bool) -> None:
    if provisional:
        state_line = "Current flood input is provisional."
        replace_header = "Replace when real data is available:"
    else:
        state_line = "Current flood input is official."
        replace_header = "Replace only when newer official data is available:"

    lines = [
        "# Flood Data Replacement Note",
        "",
        state_line,
        "",
        replace_header,
        "1. Prepare flood polygons as GeoJSON FeatureCollection.",
        "2. Use geometry types Polygon or MultiPolygon only.",
        "3. Keep CRS as EPSG:4326 (`urn:ogc:def:crs:EPSG::4326`).",
        "4. Ensure required properties exist on each feature: `flood_id`, `scenario`.",
        "5. Save as `data/processed/flood_polygons.geojson` (or pass `--flood-input`).",
        "",
        "No downstream code changes are needed if this contract is satisfied.",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Apply wheelchair feasibility rules to network edges.")
    parser.add_argument(
        "--network-input",
        type=Path,
        default=PROCESSED_PATHS["network_edges"],
        help="Input network edges GeoJSON.",
    )
    parser.add_argument(
        "--flood-input",
        type=Path,
        default=PROCESSED_PATHS["flood_polygons"],
        help="Flood polygons GeoJSON (contract v1).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_PATHS["network_edges_constrained"],
        help="Output constrained network GeoJSON.",
    )
    parser.add_argument(
        "--blocked-figure",
        type=Path,
        default=ROOT / "outputs" / "figures" / "blocked_edges.png",
        help="Output blocked-edge figure path.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=ROOT / "outputs" / "reports" / "phase3_feasibility_report.md",
        help="Output report path.",
    )
    parser.add_argument(
        "--replacement-note",
        type=Path,
        default=ROOT / "outputs" / "reports" / "flood_data_replacement_note.md",
        help="Output replacement note path.",
    )
    parser.add_argument(
        "--flood-provisional",
        action="store_true",
        default=False,
        help="Treat flood input as provisional placeholder data.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    network_fc = read_geojson(args.network_input)
    flood_fc = read_geojson(args.flood_input)

    constrained_fc, summary = annotate_network_with_feasibility(
        network_fc=network_fc,
        flood_fc=flood_fc,
        flood_contract=FLOOD_INPUT_CONTRACT,
        flood_is_provisional=args.flood_provisional,
    )
    write_geojson(args.output, constrained_fc)
    save_blocked_edges_figure(constrained_fc, args.blocked_figure)
    write_phase3_report(args.report, summary, args.output, args.blocked_figure)
    write_flood_replacement_note(args.replacement_note, args.flood_provisional)

    print(f"wrote constrained edges -> {args.output}")
    print(f"wrote blocked figure -> {args.blocked_figure}")
    print(f"wrote phase3 report -> {args.report}")
    print(f"wrote replacement note -> {args.replacement_note}")


if __name__ == "__main__":
    main()
