"""Max-flow throughput on the corridor graph and shock-driven loss computation.

Two loss types are handled:
  1. Supply-side: node disabled or capacity-reduced (port closure, plant flood).
     Loss = baseline max-flow minus post-shock max-flow.
  2. Demand-side: buyer country imports reduced. Loss = direct value of lost
     orders to that buyer, not recoverable via rerouting because the demand
     itself disappears.

Compound shocks combine both. The demand-side loss is additive to the
supply-side residual loss when computing total economic impact.
"""
from __future__ import annotations

import json
from pathlib import Path

import networkx as nx
import pandas as pd


SUPER_SRC = "__SRC__"
SUPER_DST = "__DST__"


SPLIT_SUFFIX = "__out"


def to_flow_graph(g: nx.DiGraph) -> nx.DiGraph:
    """Build a graph with `capacity` attributes as required by max_flow.

    Nodes carrying a `capacity_usd_month` attribute are split into an inbound
    and an outbound copy joined by a single edge of that capacity. Max-flow
    constrains edges, not vertices, so a throughput limit that belongs to a
    facility rather than to a link can only be imposed this way. Without it the
    limit has to be duplicated onto every outbound edge, which either lets the
    facility exceed its capacity when more than one route is open, or forces an
    arbitrary split of capacity between routes.

    The first release did the latter: each plant carried a hardcoded 1e8 on both
    of its outbound edges, which both bound the solution and fixed the routing.
    """
    h = nx.DiGraph()
    split_nodes = {
        n for n, d in g.nodes(data=True)
        if d.get("capacity_usd_month") is not None
    }

    for n, d in g.nodes(data=True):
        h.add_node(n, **d)
        if n in split_nodes:
            h.add_node(f"{n}{SPLIT_SUFFIX}", **d)
            h.add_edge(n, f"{n}{SPLIT_SUFFIX}",
                       capacity=max(float(d["capacity_usd_month"]), 1.0))

    for u, v, d in g.edges(data=True):
        cap = max(float(d.get("capacity_usd_month", 0.0)), 1.0)
        src = f"{u}{SPLIT_SUFFIX}" if u in split_nodes else u
        h.add_edge(src, v, capacity=cap)
    return h


def _add_super_nodes(h: nx.DiGraph) -> None:
    # Attach the super source to the inbound copy of a split plant, so the
    # split edge, which carries the plant's capacity, is on the path.
    plants = [
        n for n, d in h.nodes(data=True)
        if d.get("type") == "plant" and not n.endswith(SPLIT_SUFFIX)
    ]
    buyers = [n for n, d in h.nodes(data=True) if d.get("type") == "buyer"]
    h.add_node(SUPER_SRC)
    h.add_node(SUPER_DST)
    big = 1e12
    for p in plants:
        h.add_edge(SUPER_SRC, p, capacity=big)
    for b in buyers:
        h.add_edge(b, SUPER_DST, capacity=big)


def total_throughput(g: nx.DiGraph) -> float:
    h = to_flow_graph(g)
    if not [n for n, d in h.nodes(data=True) if d.get("type") == "plant"]:
        return 0.0
    _add_super_nodes(h)
    val, _ = nx.maximum_flow(h, SUPER_SRC, SUPER_DST)
    return float(val)


def throughput_after_disruption(
    g: nx.DiGraph,
    disabled_nodes: list[str] | None = None,
    capacity_factor: dict[str, float] | None = None,
) -> float:
    """Recompute max flow after disabling nodes or scaling out-edge capacity.

    For supply-side disruption: plant or port nodes are disabled / reduced.
    For demand-side: passing a buyer in capacity_factor reduces its sink
    capacity, which IS captured by max-flow because buyer is a sink. So the
    flow value drops if buyer demand drops below available supply.
    """
    h = to_flow_graph(g)
    disabled_nodes = disabled_nodes or []
    capacity_factor = capacity_factor or {}

    for node in disabled_nodes:
        if node in h:
            for _, _, d in list(h.out_edges(node, data=True)):
                d["capacity"] = 0.0
            for _, _, d in list(h.in_edges(node, data=True)):
                d["capacity"] = 0.0
    for node, factor in capacity_factor.items():
        if node not in h:
            continue
        for _, _, d in list(h.out_edges(node, data=True)):
            d["capacity"] = max(d["capacity"] * float(factor), 1.0)
        # for buyer nodes (sinks) and corridor nodes (a single road/rail
        # link), a capacity_factor represents a disruption to the whole
        # segment, so in-edges must be reduced too, not just out-edges
        if h.nodes[node].get("type") in ("buyer", "corridor"):
            for _, _, d in list(h.in_edges(node, data=True)):
                d["capacity"] = max(d["capacity"] * float(factor), 1.0)

    if not [n for n, d in h.nodes(data=True) if d.get("type") == "plant"]:
        return 0.0
    _add_super_nodes(h)
    val, _ = nx.maximum_flow(h, SUPER_SRC, SUPER_DST)
    return float(val)


def buyer_value_shares(trade_csv: Path) -> dict[str, float]:
    """Compute fractional share of total export value per buyer ISO3.

    Returns dict like {'PHL': 0.32, 'VNM': 0.22, ...} based on 2015-2025
    historical trade data.
    """
    if not trade_csv.exists():
        return {}
    df = pd.read_csv(trade_csv)
    if df.empty or "value_usd" not in df.columns:
        return {}
    by = df.groupby("partner_iso3")["value_usd"].sum()
    total = by.sum()
    if total <= 0:
        return {}
    return (by / total).to_dict()


def demand_side_loss(
    base_throughput_monthly_usd: float,
    buyer_demand_reduction: dict[str, float],
    buyer_shares: dict[str, float],
    duration_days: int,
) -> float:
    """Compute economic loss from buyer-side demand reduction.

    Demand-side loss is NOT recoverable through rerouting because the demand
    itself has disappeared. Loss = base_throughput * buyer_share *
    demand_reduction * (duration/30).

    Parameters
    ----------
    base_throughput_monthly_usd : float
        Baseline monthly export throughput in USD.
    buyer_demand_reduction : dict
        Maps buyer ISO3 (e.g. 'PHL') to fractional demand drop (e.g. 0.30
        for 30% reduction).
    buyer_shares : dict
        Maps buyer ISO3 to its share of total export value (0-1).
    duration_days : int
        Disruption duration.

    Returns
    -------
    float
        Total demand-side loss in USD over the duration.
    """
    total_loss = 0.0
    duration_months = duration_days / 30.0
    for iso3, reduction in buyer_demand_reduction.items():
        share = buyer_shares.get(iso3, 0.0)
        loss = base_throughput_monthly_usd * share * reduction * duration_months
        total_loss += loss
    return total_loss
