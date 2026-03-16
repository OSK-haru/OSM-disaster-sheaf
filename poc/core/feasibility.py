from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from shapely.geometry import shape
from shapely.strtree import STRtree


class FloodContractError(ValueError):
    pass


@dataclass
class FloodContractSummary:
    feature_count: int
    geometry_counts: dict[str, int]
    source_values: list[str]


def _norm(v: Any) -> str:
    if v is None:
        return ""
    return str(v).strip().lower()


def validate_flood_input_contract(flood_fc: dict, contract: dict) -> FloodContractSummary:
    if flood_fc.get("type") != "FeatureCollection":
        raise FloodContractError("Flood input must be GeoJSON FeatureCollection")

    required_crs = contract["required_crs"]
    crs_name = flood_fc.get("crs", {}).get("properties", {}).get("name")
    if crs_name != required_crs:
        raise FloodContractError(f"Flood CRS must be {required_crs}, got {crs_name!r}")

    allowed = set(contract["allowed_geometry_types"])
    required_props = set(contract["required_properties"])

    features = flood_fc.get("features", [])
    if len(features) == 0:
        return FloodContractSummary(
            feature_count=0,
            geometry_counts={},
            source_values=[],
        )

    geometry_counts: Counter[str] = Counter()
    source_values: set[str] = set()

    for i, ft in enumerate(features, start=1):
        geom = ft.get("geometry", {})
        gtype = geom.get("type")
        geometry_counts[gtype] += 1
        if gtype not in allowed:
            raise FloodContractError(
                f"Flood feature {i} geometry must be Polygon/MultiPolygon, got {gtype!r}"
            )
        props = ft.get("properties") or {}
        missing = required_props - set(props.keys())
        if missing:
            raise FloodContractError(
                f"Flood feature {i} missing required properties: {sorted(missing)}"
            )
        if props.get("source_dataset") is not None:
            source_values.add(str(props.get("source_dataset")))

    return FloodContractSummary(
        feature_count=len(features),
        geometry_counts=dict(geometry_counts),
        source_values=sorted(source_values),
    )


def _is_stairs(props: dict) -> bool:
    stairs = _norm(props.get("stairs"))
    if stairs in {"yes", "true", "1"}:
        return True
    return _norm(props.get("highway")) == "steps"


def _is_non_walkable(props: dict) -> bool:
    walkable = _norm(props.get("walkable"))
    if walkable in {"no", "false", "0", "limited"}:
        return True
    foot = _norm(props.get("foot"))
    access = _norm(props.get("access"))
    if foot in {"no", "private"}:
        return True
    if access in {"no", "private"}:
        return True
    return False


def annotate_network_with_feasibility(
    network_fc: dict,
    flood_fc: dict,
    flood_contract: dict,
    flood_is_provisional: bool = True,
) -> tuple[dict, dict]:
    flood_summary = validate_flood_input_contract(flood_fc, flood_contract)

    flood_geoms = [shape(ft["geometry"]) for ft in flood_fc.get("features", [])]
    flood_geoms = [g for g in flood_geoms if not g.is_empty]
    flood_index = STRtree(flood_geoms) if flood_geoms else None

    def flood_intersects(geom_obj) -> bool:
        if flood_index is None:
            return False
        # Shapely 2: query returns candidate indexes with cheap spatial prefilter.
        candidate_idx = flood_index.query(geom_obj, predicate="intersects")
        return len(candidate_idx) > 0

    out_features: list[dict] = []
    reason_counter: Counter[str] = Counter()
    blocked_count = 0

    for ft in network_fc.get("features", []):
        props = dict(ft.get("properties") or {})
        geom = ft.get("geometry")
        geom_obj = shape(geom)

        flood_blocked = flood_intersects(geom_obj)
        stairs_blocked = _is_stairs(props)
        non_walkable_blocked = _is_non_walkable(props)

        reasons: list[str] = []
        if flood_blocked:
            reasons.append("flood_affected_edge")
        if stairs_blocked:
            reasons.append("stairs")
        if non_walkable_blocked:
            reasons.append("non_walkable_edge")

        blocked = len(reasons) > 0
        traversable = not blocked
        if blocked:
            blocked_count += 1
            for r in reasons:
                reason_counter[r] += 1

        props.update(
            {
                "traversable": traversable,
                "blocked": blocked,
                "blocked_reasons": reasons,
                "blocked_reason": "|".join(reasons),
                "rule_flood_blocked": flood_blocked,
                "rule_stairs_blocked": stairs_blocked,
                "rule_non_walkable_blocked": non_walkable_blocked,
                "flood_input_contract_version": "v1",
                "flood_input_provisional": flood_is_provisional,
            }
        )
        out_features.append(
            {
                "type": "Feature",
                "properties": props,
                "geometry": geom,
            }
        )

    out_fc = {
        "type": "FeatureCollection",
        "name": "network_edges_constrained",
        "crs": network_fc.get("crs"),
        "features": out_features,
    }

    summary = {
        "network_feature_count": len(out_features),
        "blocked_feature_count": blocked_count,
        "traversable_feature_count": len(out_features) - blocked_count,
        "blocked_reason_counts": dict(reason_counter),
        "flood_contract_summary": {
            "feature_count": flood_summary.feature_count,
            "geometry_counts": flood_summary.geometry_counts,
            "source_values": flood_summary.source_values,
        },
        "flood_input_provisional": flood_is_provisional,
    }
    return out_fc, summary
