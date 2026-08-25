# Data Dictionary

## findings.json schema

Top-level keys:
- `meta`: { project, scenarios, horizons, buyers }.
- `mncri`: list of records { corridor, scenario, horizon, mn_cri }.
- `hazard_summary`: list of { node, scenario, horizon, hazard_dominant, score }.
- `panel_regression`: list of regression coefficient rows.
- `stress_test`: list of shock simulation rows.
- `adaptation`: list of BCR rows at the central discount rate (5%).
- `headline_metrics`: precomputed aggregates used by `interpret_findings.py`.

### headline_metrics
- `worst_mn_cri`: { corridor, scenario, horizon, value }.
- `delta_rcp85_2050_vs_baseline`: list of { corridor, mn_cri, baseline, delta }.
- `worst_shock`: { shock, loss_usd, duration_days }.
- `highest_bcr_node`: { node, measure, bcr, npv_usd }.
- `historical_hazard_signal`: { estimate, p_value, significant_at_5pct }.

## CSV files in data/processed

### hazard_scores.csv
- `node` (str), `hazard` (riverine_flood | coastal_flood | heat_txx | r95p_precip),
- `scenario` (baseline | rcp45 | rcp85), `horizon` (int),
- `score` (float [0,1]), `raw_value` (float; meters or degC or mm depending on hazard),
- `source_raster` (str).

### mncri_by_corridor.csv
- `corridor` (Karawang_to_Priok | Karawang_to_Patimban),
- `scenario`, `horizon`, `mn_cri` (float [0,1]).

### mncri_decomposition_<corridor>.csv
- `node`, `scenario`, `horizon`, `H_node`, `V_node`, `E_node`, `w_node`, `contribution`, `corridor`.

### panel_regression_results.csv
- `variable`, `estimate`, `std_error`, `t_stat`, `p_value`, `ci_lower`, `ci_upper`.

### stress_test_simulation.csv
- `shock`, `duration_days`, `throughput_baseline_usd_month`, `throughput_post_usd_month`,
- `loss_share`, `estimated_loss_usd`, `disabled_nodes`, `capacity_factor`.

### adaptation_bcr_by_node.csv
- `node`, `measure`, `capex_usd`, `opex_usd_year`, `risk_reduction`, `horizon_years`,
- `discount_rate`, `annual_avoided_loss_usd`, `pv_benefits_usd`, `pv_costs_usd`,
- `npv_usd`, `bcr`.

### buyer_vulnerability_latest.csv
- `buyer_iso3`, `vulnerability_latest`.

## Sidecar metadata schema (per data file)
Required keys: `dataset_name`, `source`, `source_url`, `license`, `access_date`,
`spatial_resolution`, `temporal_coverage`, `preprocessing_steps`, `unit`,
`citation_apa`, `citation_bibtex`, `file_size_mb`, `crs`.
