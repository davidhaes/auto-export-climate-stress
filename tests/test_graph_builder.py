from auto_export_climate.network.graph_builder import build_graph


def test_graph_has_required_node_types():
    g = build_graph()
    types = {d["type"] for _, d in g.nodes(data=True)}
    assert {"plant", "corridor", "port", "buyer"}.issubset(types)


def test_buyer_count_matches_config():
    from auto_export_climate.config import BUYER_ISO3
    g = build_graph()
    buyers = [n for n, d in g.nodes(data=True) if d["type"] == "buyer"]
    assert len(buyers) == len(BUYER_ISO3)


def test_edges_reach_buyers_from_plants():
    import networkx as nx
    g = build_graph()
    plants = [n for n, d in g.nodes(data=True) if d["type"] == "plant"]
    buyers = [n for n, d in g.nodes(data=True) if d["type"] == "buyer"]
    for p in plants:
        for b in buyers:
            assert nx.has_path(g, p, b), f"no path from {p} to {b}"
