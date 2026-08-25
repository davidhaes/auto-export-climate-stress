from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import networkx as nx
import pandas as pd

from ..io_utils.paths import get_paths


# Share of combined plant output attributed to each estate, used to split the
# observed national throughput between the two plant nodes.
#
# There is no public production-volume series per industrial estate, so the
# split uses published gross estate area, the same figures used to build the
# hazard footprints in scripts/prepare_plant_footprints.py: KIIC 1,400 ha and
# MM2100 805 ha. This is a transparent allocation rule, not a measurement, and
# it is the quantity to vary first in any sensitivity analysis of the network
# results.
PLANT_GROSS_AREA_HA = {"plant_kiic": 1400.0, "plant_mm2100": 805.0}

# Quantile of observed monthly export value taken as installed monthly
# throughput capacity. The 95th percentile is used rather than the maximum so a
# single exceptional month does not set capacity, and rather than the mean
# because capacity is an envelope, not an average utilisation.
CAPACITY_QUANTILE = 0.95


@dataclass
class NodeSpec:
    name: str
    ntype: str
    geom_path: str | None = None
    iso3: str | None = None


def base_topology() -> list[NodeSpec]:
    return [
        # Estate-scale footprints, one per node. These replace the shared
        # four-kabupaten polygon used in the first release, under which the two
        # plant nodes were geometrically identical and both inherited the
        # deepest flood cell across 6,563 km2. See
        # scripts/prepare_plant_footprints.py for construction and provenance.
        NodeSpec("plant_kiic", "plant", "data/aoi/plant_kiic.geojson"),
        NodeSpec("plant_mm2100", "plant", "data/aoi/plant_mm2100.geojson"),
        NodeSpec("corridor_priok", "corridor", "data/aoi/corridor_priok.geojson"),
        NodeSpec("corridor_patimban", "corridor", "data/aoi/corridor_patimban.geojson"),
        NodeSpec("port_tanjung_priok", "port", "data/aoi/port_tanjung_priok.geojson"),
        NodeSpec("port_patimban", "port", "data/aoi/port_patimban.geojson"),
        NodeSpec("buyer_PHL", "buyer", None, "PHL"),
        NodeSpec("buyer_VNM", "buyer", None, "VNM"),
        NodeSpec("buyer_SAU", "buyer", None, "SAU"),
        NodeSpec("buyer_MEX", "buyer", None, "MEX"),
        NodeSpec("buyer_THA", "buyer", None, "THA"),
        NodeSpec("buyer_AUS", "buyer", None, "AUS"),
    ]


def base_edges() -> list[tuple[str, str]]:
    return [
        ("plant_mm2100", "corridor_priok"),
        ("plant_kiic", "corridor_priok"),
        ("plant_kiic", "corridor_patimban"),
        ("plant_mm2100", "corridor_patimban"),
        ("corridor_priok", "port_tanjung_priok"),
        ("corridor_patimban", "port_patimban"),
        ("port_tanjung_priok", "buyer_PHL"),
        ("port_tanjung_priok", "buyer_VNM"),
        ("port_tanjung_priok", "buyer_SAU"),
        ("port_tanjung_priok", "buyer_MEX"),
        ("port_tanjung_priok", "buyer_THA"),
        ("port_tanjung_priok", "buyer_AUS"),
        ("port_patimban", "buyer_PHL"),
        ("port_patimban", "buyer_VNM"),
        ("port_patimban", "buyer_AUS"),
    ]


def buyer_share_from_trade(trade_csv: Path) -> dict[str, float]:
    df = pd.read_csv(trade_csv)
    if df.empty:
        return {}
    by = df.groupby("partner_iso3")["value_usd"].sum()
    total = by.sum()
    if total <= 0:
        return {}
    return (by / total).to_dict()


def buyer_capacity_from_trade(trade_csv: Path) -> dict[str, float]:
    df = pd.read_csv(trade_csv)
    if df.empty:
        return {}
    df["year_month"] = df["year_month"].astype(str)
    monthly = df.groupby(["partner_iso3", "year_month"])["value_usd"].sum().reset_index()
    cap = monthly.groupby("partner_iso3")["value_usd"].quantile(CAPACITY_QUANTILE)
    return cap.to_dict()


def plant_capacity_from_trade(trade_csv: Path) -> dict[str, float]:
    """Monthly production capacity per plant node, in USD, derived from trade data.

    Replaces the hardcoded 1e8 placeholder that the first release left on every
    plant-to-corridor edge. That placeholder was the binding constraint in the
    max-flow problem, so baseline throughput, every loss share, every annualised
    loss and every benefit-cost ratio in the published results was a function of
    an arbitrary round number rather than of the trade data the manuscript says
    the capacities were calibrated from.

    National capacity is the CAPACITY_QUANTILE of observed monthly export value
    summed across all partners. It is then split between the two estates in
    proportion to published gross estate area.
    """
    if not trade_csv.exists():
        return {}
    df = pd.read_csv(trade_csv)
    if df.empty:
        return {}
    df["year_month"] = df["year_month"].astype(str)
    monthly_total = df.groupby("year_month")["value_usd"].sum()
    national = float(monthly_total.quantile(CAPACITY_QUANTILE))

    total_area = sum(PLANT_GROSS_AREA_HA.values())
    return {
        node: national * area / total_area
        for node, area in PLANT_GROSS_AREA_HA.items()
    }


def build_graph() -> nx.DiGraph:
    p = get_paths()
    g = nx.DiGraph()
    for ns in base_topology():
        g.add_node(ns.name, type=ns.ntype, geom_path=ns.geom_path, iso3=ns.iso3)

    trade_csv = p.data_raw / "trade" / "exports_id_to_buyers_monthly.csv"
    shares = buyer_share_from_trade(trade_csv) if trade_csv.exists() else {}
    caps = buyer_capacity_from_trade(trade_csv) if trade_csv.exists() else {}
    plant_caps = plant_capacity_from_trade(trade_csv)

    # Plant capacity is a property of the node, not of either outbound edge. It
    # is stored on the node and enforced by node splitting in
    # flow_propagation.to_flow_graph, so a plant can route its whole output
    # through either corridor while its total remains bounded.
    for node, cap in plant_caps.items():
        if node in g:
            g.nodes[node]["capacity_usd_month"] = float(cap)

    # default split: Tanjung Priok 70%, Patimban 30% (informed by GAIKINDO 2024
    # operational reports; refine in sensitivity analysis)
    port_split = {"port_tanjung_priok": 0.70, "port_patimban": 0.30}

    # hitung kapasitas riil tiap port dari sisi buyer, supaya edge
    # corridor -> port punya batas yang benar benar mencerminkan
    # throughput sebenarnya, bukan angka flat sembarangan
    port_total_capacity: dict[str, float] = {}
    for pu, pv in base_edges():
        if g.nodes[pu]["type"] == "port" and g.nodes[pv]["type"] == "buyer":
            iso = g.nodes[pv]["iso3"]
            cap = caps.get(iso, 0.0)
            port_total_capacity[pu] = (
                    port_total_capacity.get(pu, 0.0) + cap * port_split.get(pu, 0.5)
            )

    for u, v in base_edges():
        u_type = g.nodes[u]["type"]
        v_type = g.nodes[v]["type"]
        edge_attrs = {"volume_share": 0.0, "capacity_usd_month": 0.0}
        if v_type == "buyer":
            iso = g.nodes[v]["iso3"]
            share = shares.get(iso, 0.0)
            cap = caps.get(iso, 0.0)
            edge_attrs["volume_share"] = float(share * port_split.get(u, 0.5))
            edge_attrs["capacity_usd_month"] = float(cap * port_split.get(u, 0.5))
        elif u_type == "plant":
            # The plant's own capacity bounds its total output (node splitting),
            # so each outbound edge is allowed to carry all of it and the
            # routing between corridors is decided by the max-flow solution
            # rather than fixed here.
            plant_cap = plant_caps.get(u, 0.0)
            edge_attrs["volume_share"] = 0.5
            edge_attrs["capacity_usd_month"] = float(plant_cap) if plant_cap else 1e9
        elif u_type == "corridor" and v_type == "port":
            # kapasitas corridor -> port sekarang mengikuti throughput riil
            # port tujuan, bukan angka flat 1e9 yang selalu jauh lebih besar
            # dari kebutuhan nyata sehingga tidak pernah jadi bottleneck
            edge_attrs["volume_share"] = 1.0
            edge_attrs["capacity_usd_month"] = max(port_total_capacity.get(v, 1e9), 1.0)
        else:
            edge_attrs["volume_share"] = 1.0
            edge_attrs["capacity_usd_month"] = 1e9
        g.add_edge(u, v, **edge_attrs)

    return g


def graph_to_json(g: nx.DiGraph) -> dict:
    return {
        "nodes": [{"id": n, **{k: v for k, v in d.items() if v is not None}} for n, d in g.nodes(data=True)],
        "edges": [{"src": u, "dst": v, **d} for u, v, d in g.edges(data=True)],
    }


def save_graph(g: nx.DiGraph, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(graph_to_json(g), indent=2), encoding="utf-8")
