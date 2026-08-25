from __future__ import annotations

import sys

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger
from auto_export_climate.network.graph_builder import build_graph, save_graph

log = get_logger("graph")


def main() -> int:
    p = get_paths()
    out = p.data_processed / "corridor_graph.json"
    g = build_graph()
    save_graph(g, out)
    log.info(f"graph saved: nodes={g.number_of_nodes()} edges={g.number_of_edges()} -> {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
