# Processing log

`data/processed/` is written entirely by the pipeline and is not tracked in
version control. This file records what lands here and which stage produces it,
so the tree can be recognised without running anything.

| File | Written by | Contents |
|---|---|---|
| `hazard_scores.csv` | `assess_hazards.py` | Raw and normalised score per node, hazard, scenario and horizon |
| `mncri_by_corridor.csv` | `compute_mncri.py` | The index per corridor, scenario and horizon |
| `mncri_decomposition_*.csv` | `compute_mncri.py` | Per-node contribution to each corridor index |
| `corridor_graph.json` | `build_corridor_graph.py` | Nodes, edges and capacities for the max-flow model |
| `stress_test_simulation.csv` | `simulate_stress.py` | Loss per shock scenario with Monte Carlo percentiles |
| `adaptation_bcr_monte_carlo.csv` | `evaluate_adaptation.py` | Benefit-cost distributions per node and discount rate |
| `panel_regression_*.csv` | `run_panel_regression.py` | Coefficients, cluster-robust and wild-bootstrap inference |
| `threshold_sensitivity.csv` | `threshold_sensitivity.py` | Index and node ranking across alternative TXx windows |
| `empirical_return_periods.csv` | `validate_with_emdat.py` | Observed return periods by EM-DAT severity tier |

Rebuild everything:

```bash
python scripts/run_pipeline.py
```

Provenance of the inputs is in `data/raw/MANIFEST.md`.
