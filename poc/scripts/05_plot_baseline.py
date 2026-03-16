#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / 'data' / 'processed'
FIGURES = ROOT / 'outputs' / 'figures'


def load_geojson(path: Path) -> dict:
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def crs_name(fc: dict) -> str:
    return fc.get('crs', {}).get('properties', {}).get('name', '')


def plot_points(ax, features: list[dict], color: str, label: str) -> None:
    xs, ys = [], []
    for ft in features:
        geom = ft.get('geometry', {})
        if geom.get('type') != 'Point':
            continue
        x, y = geom.get('coordinates', [None, None])
        if x is not None and y is not None:
            xs.append(x)
            ys.append(y)
    if xs:
        ax.scatter(xs, ys, c=color, s=35, label=label, zorder=3)


def plot_lines(ax, features: list[dict], color: str, label: str) -> None:
    has = False
    for ft in features:
        geom = ft.get('geometry', {})
        gtype = geom.get('type')
        if gtype == 'LineString':
            coords = geom.get('coordinates', [])
            if len(coords) < 2:
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            ax.plot(xs, ys, color=color, linewidth=1.3, alpha=0.9, zorder=2)
            has = True
        elif gtype == 'MultiLineString':
            for part in geom.get('coordinates', []):
                if len(part) < 2:
                    continue
                xs = [c[0] for c in part]
                ys = [c[1] for c in part]
                ax.plot(xs, ys, color=color, linewidth=1.3, alpha=0.9, zorder=2)
                has = True
    if has:
        ax.plot([], [], color=color, linewidth=2, label=label)


def plot_polygons(ax, features: list[dict], edge: str, face: str, label: str) -> None:
    has = False
    for ft in features:
        geom = ft.get('geometry', {})
        gtype = geom.get('type')
        if gtype == 'Polygon':
            rings = geom.get('coordinates', [])
            if not rings:
                continue
            ring = rings[0]
            xs = [c[0] for c in ring]
            ys = [c[1] for c in ring]
            ax.fill(xs, ys, facecolor=face, edgecolor=edge, alpha=0.25, linewidth=1.2, zorder=1)
            has = True
        elif gtype == 'MultiPolygon':
            for poly in geom.get('coordinates', []):
                if not poly:
                    continue
                ring = poly[0]
                xs = [c[0] for c in ring]
                ys = [c[1] for c in ring]
                ax.fill(xs, ys, facecolor=face, edgecolor=edge, alpha=0.25, linewidth=1.2, zorder=1)
                has = True
    if has:
        ax.plot([], [], color=edge, linewidth=2, label=label)


def save_report(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def network_attribute_keys(fc: dict) -> set[str]:
    keys: set[str] = set()
    for ft in fc.get('features', []):
        keys.update((ft.get('properties') or {}).keys())
    return keys


def network_source_values(fc: dict) -> set[str]:
    vals: set[str] = set()
    for ft in fc.get('features', []):
        props = ft.get('properties') or {}
        if props.get('source_dataset') is not None:
            vals.add(str(props.get('source_dataset')))
    return vals


def property_values(fc: dict, key: str) -> set[str]:
    vals: set[str] = set()
    for ft in fc.get('features', []):
        props = ft.get('properties') or {}
        if props.get(key) is not None:
            vals.add(str(props.get(key)))
    return vals


def main() -> None:
    shelters = load_geojson(PROCESSED / 'shelters.geojson')
    study_area = load_geojson(PROCESSED / 'study_area.geojson')
    network = load_geojson(PROCESSED / 'network_edges.geojson')
    floods = load_geojson(PROCESSED / 'flood_polygons.geojson')

    FIGURES.mkdir(parents=True, exist_ok=True)

    fig1, ax1 = plt.subplots(figsize=(8, 6))
    plot_polygons(ax1, study_area.get('features', []), edge='#0B3C5D', face='#9FD3C7', label='study area')
    plot_lines(ax1, network.get('features', []), color='#1D7874', label='network')
    plot_points(ax1, shelters.get('features', []), color='#D7263D', label='shelters')
    ax1.set_title('Baseline: Shelters over Network')
    ax1.set_xlabel('Longitude')
    ax1.set_ylabel('Latitude')
    ax1.grid(True, linestyle=':', alpha=0.4)
    ax1.legend(loc='best')
    fig1.tight_layout()
    fig1_path = FIGURES / 'baseline_shelters_network.png'
    fig1.savefig(fig1_path, dpi=180)
    revised_fig1_path = FIGURES / 'revised_baseline_shelters_network.png'
    fig1.savefig(revised_fig1_path, dpi=180)
    plt.close(fig1)

    fig2, ax2 = plt.subplots(figsize=(8, 6))
    plot_lines(ax2, network.get('features', []), color='#264653', label='network')
    plot_polygons(ax2, floods.get('features', []), edge='#9D0208', face='#F4A261', label='flood polygons')
    plot_points(ax2, shelters.get('features', []), color='#3A86FF', label='shelters')
    ax2.set_title('Baseline: Network with Flood Overlay')
    ax2.set_xlabel('Longitude')
    ax2.set_ylabel('Latitude')
    ax2.grid(True, linestyle=':', alpha=0.4)
    ax2.legend(loc='best')
    fig2.tight_layout()
    fig2_path = FIGURES / 'baseline_network_flood.png'
    fig2.savefig(fig2_path, dpi=180)
    revised_fig2_path = FIGURES / 'revised_baseline_network_flood.png'
    fig2.savefig(revised_fig2_path, dpi=180)
    plt.close(fig2)

    expected_crs = 'urn:ogc:def:crs:EPSG::4326'
    checks = {
        'shelters': crs_name(shelters),
        'study_area': crs_name(study_area),
        'network_edges': crs_name(network),
        'flood_polygons': crs_name(floods),
    }
    mismatches = {k: v for k, v in checks.items() if v != expected_crs}
    edge_count = len(network.get('features', []))
    source_vals = network_source_values(network)
    attr_keys = network_attribute_keys(network)
    required_attrs = {'highway', 'foot', 'access', 'osmid'}
    missing_attrs = sorted(required_attrs - attr_keys)
    source_is_osm = 'osm' in {v.lower() for v in source_vals}
    edge_count_ok = edge_count >= 100
    flood_source_vals = property_values(floods, 'flood_source')
    flood_dataset_vals = property_values(floods, 'source_dataset')
    shelter_scope_rule_vals = property_values(shelters, 'shelter_scope_rule')
    shelter_scope_status_vals = property_values(shelters, 'shelter_scope_status')
    shelter_scope_buffer_vals = property_values(shelters, 'shelter_scope_buffer_m')
    shelter_inside_count = 0
    shelter_buffered_count = 0
    for ft in shelters.get('features', []):
        props = ft.get('properties') or {}
        if props.get('shelter_scope_status') == 'inside_study_area':
            shelter_inside_count += 1
        elif props.get('shelter_scope_status') == 'within_buffer':
            shelter_buffered_count += 1

    report = [
        '# Phase 2 Sanity Report',
        '',
        '## Geometry counts',
        f"- shelters: {len(shelters.get('features', []))}",
        f"- study_area: {len(study_area.get('features', []))}",
        f"- network_edges: {len(network.get('features', []))}",
        f"- flood_polygons: {len(floods.get('features', []))}",
        '',
        '## Data source notes',
        f"- flood_source values: {sorted(flood_source_vals)}",
        f"- flood source_dataset values: {sorted(flood_dataset_vals)}",
        f"- official flood data in use: {'yes' if 'official' in {v.lower() for v in flood_source_vals} else 'no'}",
        '',
        '## Shelter scope',
        f"- shelter_scope_rule values: {sorted(shelter_scope_rule_vals)}",
        f"- shelter_scope_buffer_m values: {sorted(shelter_scope_buffer_vals)}",
        f"- shelter_scope_status values: {sorted(shelter_scope_status_vals)}",
        f"- inside_study_area shelters: {shelter_inside_count}",
        f"- within_buffer shelters: {shelter_buffered_count}",
        '',
        '## CRS checks',
        f"- expected: {expected_crs}",
    ]
    for k, v in checks.items():
        report.append(f"- {k}: {v}")
    report.append('')
    report.append(f"- CRS consistent: {'yes' if not mismatches else 'no'}")
    report.append('')
    report.append('## Strengthened acceptance checks')
    report.append(f"- network edge count: {edge_count}")
    report.append(f"- edge count >= 100: {'yes' if edge_count_ok else 'no'}")
    report.append(f"- network source values: {sorted(source_vals)}")
    report.append(f"- OSM source confirmed: {'yes' if source_is_osm else 'no'}")
    report.append(f"- required attrs present ({sorted(required_attrs)}): {'yes' if not missing_attrs else 'no'}")
    if missing_attrs:
        report.append(f"- missing attrs: {missing_attrs}")
    report.append(
        "- synthetic/fallback geometry detected: "
        + ("no" if source_is_osm else "yes")
    )
    report.append(
        "- overall strengthened acceptance: "
        + ("pass" if (edge_count_ok and source_is_osm and not missing_attrs) else "fail")
    )

    report_path = FIGURES / 'phase2_sanity_report.md'
    save_report(report_path, report)

    print(f'wrote: {fig1_path}')
    print(f'wrote: {revised_fig1_path}')
    print(f'wrote: {fig2_path}')
    print(f'wrote: {revised_fig2_path}')
    print(f'wrote: {report_path}')


if __name__ == '__main__':
    main()
