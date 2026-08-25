import pandas as pd

from auto_export_climate.network.graph_builder import build_graph


def test_corridor_definitions_consistent_with_graph_nodes():
    from .scripts_pkg_proxy import CORRIDORS  # see note below
    g = build_graph()
    node_ids = set(g.nodes)
    for _, spec in CORRIDORS.items():
        for n in spec["nodes"]:
            assert n in node_ids, f"corridor node {n} not in graph"


# Note: CORRIDORS is defined in scripts/compute_mncri.py. To keep tests
# importable without modifying the script, we re-export via a tiny shim:
