from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

log = get_logger("pipeline")


@dataclass
class Stage:
    name: str
    script: str


STAGES: list[Stage] = [
    Stage("preflight", "scripts/preflight_check.py"),
    Stage("aoi", "scripts/prepare_aoi.py"),
    Stage("plant_footprints", "scripts/prepare_plant_footprints.py"),
    Stage("fetch_aqueduct", "scripts/fetch_aqueduct.py"),
    Stage("fetch_era5", "scripts/fetch_era5.py"),
    Stage("fetch_cmip6", "scripts/fetch_cmip6.py"),
    Stage("fetch_coastal", "scripts/fetch_coastal_risk.py"),
    Stage("fetch_trade", "scripts/fetch_trade_data.py"),
    Stage("fetch_ndgain", "scripts/fetch_ndgain.py"),
    Stage("parse_emdat", "scripts/parse_emdat.py"),
    Stage("graph", "scripts/build_corridor_graph.py"),
    Stage("hazards", "scripts/assess_hazards.py"),
    Stage("hazard_qc", "scripts/validate_hazard_quality.py"),
    Stage("mncri", "scripts/compute_mncri.py"),
    Stage("threshold_sensitivity", "scripts/threshold_sensitivity.py"),
    Stage("panel", "scripts/run_panel_regression.py"),
    Stage("stress", "scripts/simulate_stress.py"),
    Stage("adapt", "scripts/evaluate_adaptation.py"),
    Stage("validate_emdat", "scripts/validate_with_emdat.py"),
    Stage("findings", "scripts/export_findings.py"),
    Stage("tables", "scripts/build_manuscript_tables.py"),
    Stage("table10", "scripts/generate_table10_sensitivity.py"),
    Stage("maps", "scripts/render_maps.py"),
    Stage("charts", "scripts/render_charts.py"),
    Stage("figure1", "scripts/render_figure1_studyarea.py"),
    Stage("figure_network", "scripts/render_figure2_corridor_graph.py"),
    Stage("figure2", "scripts/render_figure2_hazard_composite.py"),
    Stage("figure3", "scripts/render_figure3_mncri_temporal.py"),
    Stage("figure4", "scripts/render_figure4_stress_distributions.py"),
    Stage("figure5", "scripts/render_figure5_bcr_distributions.py"),
    Stage("figure6", "scripts/render_figure6_emdat_timeline.py"),
    Stage("figure7", "scripts/render_figure7_node_contribution.py"),
    Stage("figure8", "scripts/render_figure8_bcr_sensitivity.py"),
    Stage("interactive", "scripts/build_interactive.py"),
    Stage("interpret", "scripts/interpret_findings.py"),
    Stage("docs", "scripts/build_docs.py"),
    Stage("citation_audit", "scripts/audit_citations.py"),
    Stage("figure_audit", "scripts/audit_figures.py"),
    Stage("parameter_register", "scripts/build_parameter_register.py"),
    Stage("deposit_manifest", "scripts/build_deposit_manifest.py"),
    Stage("manuscript", "scripts/build_manuscript_docx.py"),
    Stage("table_audit", "scripts/audit_tables.py"),
    Stage("endnote", "scripts/build_endnote_library.py"),
    Stage("verify_references", "scripts/verify_references.py"),
]



def run_stage(stage: Stage, root) -> int:
    log.info(f"=== stage: {stage.name} ===")
    cmd = [sys.executable, str(root / stage.script)]
    proc = subprocess.run(cmd, cwd=str(root))
    if proc.returncode != 0:
        log.error(f"stage `{stage.name}` failed with code {proc.returncode}")
    else:
        log.info(f"stage `{stage.name}` ok")
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="End-to-end pipeline runner")
    parser.add_argument("--continue-on-error", action="store_true",
                        help="run remaining stages even if one fails")
    parser.add_argument("--from", dest="start_at", default=None,
                        help="start from named stage (skip earlier ones)")
    parser.add_argument("--only", default=None,
                        help="comma-separated stage names to run exclusively")
    args = parser.parse_args()

    p = get_paths()
    p.ensure()

    selected = STAGES
    if args.only:
        names = {n.strip() for n in args.only.split(",")}
        selected = [s for s in STAGES if s.name in names]
    elif args.start_at:
        idx = next((i for i, s in enumerate(STAGES) if s.name == args.start_at), 0)
        selected = STAGES[idx:]

    failures: list[str] = []
    for stage in selected:
        rc = run_stage(stage, p.root)
        if rc != 0:
            failures.append(stage.name)
            if not args.continue_on_error:
                log.error("stopping pipeline (use --continue-on-error to override)")
                return rc
    if failures:
        log.error(f"pipeline finished with failures: {failures}")
        return 1
    log.info("pipeline complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
