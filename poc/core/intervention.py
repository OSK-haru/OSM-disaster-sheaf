from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

import networkx as nx

from core.explanations import extract_blocked_edges
from core.reachability import build_component_index, build_traversable_graph


@dataclass
class InterventionScenario:
    intervention_id: str
    intervention_type: str
    intervention_note: str
    selected_edge: dict | None
    added_shelter: dict | None
    fallback_reason: str | None


def _component_unreachable_counts(
    reachability_fc: dict, snapped_fc: dict, component_map: dict
) -> tuple[Counter[int], dict[str, tuple[float, float]]]:
    snapped_by_id = {
        (ft.get("properties") or {}).get("origin_id"): ft.get("properties") or {}
        for ft in snapped_fc.get("features", [])
    }
    origin_node_by_id: dict[str, tuple[float, float]] = {}
    counts: Counter[int] = Counter()
    for ft in reachability_fc.get("features", []):
        p = ft.get("properties") or {}
        if not (
            p.get("snapped") is True
            and p.get("reachable") is False
            and p.get("exclusion_reason") == "no_path_to_any_shelter"
        ):
            continue
        oid = p.get("origin_id")
        sp = snapped_by_id.get(oid) or {}
        if sp.get("node_lon") is None or sp.get("node_lat") is None:
            continue
        node = (float(sp.get("node_lon")), float(sp.get("node_lat")))
        cid = component_map.get(node)
        if cid is None:
            continue
        counts[cid] += 1
        origin_node_by_id[oid] = node
    return counts, origin_node_by_id


def _shelter_components(
    shelter_node_by_id: dict[str, tuple[float, float]], component_map: dict
) -> set[int]:
    return {component_map[n] for n in shelter_node_by_id.values() if n in component_map}


def choose_single_intervention(
    constrained_fc: dict,
    reachability_fc: dict,
    snapped_fc: dict,
    failure_fc: dict,
    shelter_node_by_id: dict[str, tuple[float, float]],
) -> tuple[InterventionScenario, nx.Graph]:
    """
    Preferred policy:
    1) unblock one blocked edge bottleneck if feasible
    2) otherwise add one alternative shelter targeting isolated fragment
    """
    graph = build_traversable_graph(constrained_fc)
    component_map = build_component_index(graph)
    shelter_comps = _shelter_components(shelter_node_by_id, component_map)
    unreachable_counts, _ = _component_unreachable_counts(reachability_fc, snapped_fc, component_map)

    blocked_edges = extract_blocked_edges(constrained_fc)
    edge_candidates: list[dict] = []
    for e in blocked_edges:
        cu = component_map.get(e["u"])
        cv = component_map.get(e["v"])
        if cu is None or cv is None or cu == cv:
            continue
        cu_has_shelter = cu in shelter_comps
        cv_has_shelter = cv in shelter_comps
        if cu_has_shelter == cv_has_shelter:
            continue

        if cu_has_shelter and not cv_has_shelter:
            target_comp = cv
        else:
            target_comp = cu
        potential = int(unreachable_counts.get(target_comp, 0))
        if potential <= 0:
            continue
        edge_candidates.append(
            {
                **e,
                "cu": cu,
                "cv": cv,
                "target_comp": target_comp,
                "potential_improved_origins": potential,
            }
        )

    if edge_candidates:
        edge_candidates.sort(
            key=lambda d: (
                -int(d["potential_improved_origins"]),
                not bool(d.get("rule_flood_blocked")),
                bool(d.get("rule_stairs_blocked")),
                str(d.get("blocked_reason", "")),
                str(d.get("u")),
                str(d.get("v")),
            )
        )
        selected = edge_candidates[0]
        length_m = float(selected.get("length_m") or 1.0)
        intervention_graph = graph.copy()
        intervention_graph.add_edge(selected["u"], selected["v"], length_m=length_m)
        scenario = InterventionScenario(
            intervention_id=f"phase6_unblock_edge_{selected['target_comp']}",
            intervention_type="unblock_blocked_edge",
            intervention_note=(
                "Unblocked one blocked edge linking a shelter-connected component and "
                "an unreachable-origin component."
            ),
            selected_edge=selected,
            added_shelter=None,
            fallback_reason=None,
        )
        return scenario, intervention_graph

    # Option 1 not feasible -> Option 2
    isolated_by_comp: defaultdict[int, list[tuple[str, tuple[float, float]]]] = defaultdict(list)
    snapped_by_id = {
        (ft.get("properties") or {}).get("origin_id"): ft.get("properties") or {}
        for ft in snapped_fc.get("features", [])
    }
    for ft in failure_fc.get("features", []):
        p = ft.get("properties") or {}
        if p.get("failure_reason_category") != "isolated_network_fragment":
            continue
        oid = p.get("origin_id")
        comp_id = p.get("component_id")
        sp = snapped_by_id.get(oid) or {}
        if comp_id is None or sp.get("node_lon") is None or sp.get("node_lat") is None:
            continue
        node = (float(sp.get("node_lon")), float(sp.get("node_lat")))
        isolated_by_comp[int(comp_id)].append((str(oid), node))

    if not isolated_by_comp:
        raise RuntimeError(
            "No edge bottleneck candidate and no isolated_network_fragment origins available."
        )

    comp_order = sorted(
        isolated_by_comp.items(),
        key=lambda kv: (-len(kv[1]), kv[0]),
    )
    comp_id, entries = comp_order[0]
    entries_sorted = sorted(entries, key=lambda x: x[0])
    target_origin_id, target_node = entries_sorted[0]
    add_shelter = {
        "shelter_id": f"INT_SHELTER_COMP_{comp_id}",
        "origin_id_anchor": target_origin_id,
        "node": target_node,
        "target_component_id": comp_id,
        "target_component_unreachable_count": len(entries),
    }
    scenario = InterventionScenario(
        intervention_id=f"phase6_add_shelter_comp_{comp_id}",
        intervention_type="add_alternative_shelter",
        intervention_note=(
            "Added one hypothetical local shelter at a node in the largest isolated "
            "unreachable component."
        ),
        selected_edge=None,
        added_shelter=add_shelter,
        fallback_reason=(
            "No single blocked edge directly connected an unreachable component to any "
            "shelter-connected component."
        ),
    )
    return scenario, graph

