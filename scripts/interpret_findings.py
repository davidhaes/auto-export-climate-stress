from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

log = get_logger("interpret")

TOKEN_RE = re.compile(r"\{\{([a-zA-Z0-9_\.]+)\}\}")


def resolve_token(d: dict, dotted: str) -> Any:
    cur: Any = d
    for part in dotted.split("."):
        if isinstance(cur, list):
            try:
                idx = int(part)
                cur = cur[idx]
                continue
            except ValueError:
                return None
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def fmt(v: Any) -> str:
    if v is None:
        return "[N/A]"
    if isinstance(v, float):
        return f"{v:.3f}"
    if isinstance(v, (int, str)):
        return str(v)
    if isinstance(v, dict):
        return ", ".join(f"{k}={fmt(val)}" for k, val in v.items())
    return str(v)


def substitute(text: str, findings: dict, missing: list[str]) -> str:
    def _repl(m: re.Match) -> str:
        token = m.group(1)
        val = resolve_token(findings, token)
        if val is None:
            missing.append(token)
            return "[N/A]"
        return fmt(val)
    return TOKEN_RE.sub(_repl, text)


def build_narrative(f: dict) -> str:
    h = f.get("headline_metrics", {})
    worst = h.get("worst_mn_cri", {})
    shock = h.get("worst_shock", {})
    bcr = h.get("highest_bcr_node", {})
    sig = h.get("historical_hazard_signal", {})
    delta = h.get("delta_rcp85_2050_vs_baseline", [])

    lines = []
    lines.append("# Findings Narrative\n")
    lines.append("## Headline\n")
    if worst:
        lines.append(
            f"- The corridor with the highest projected Multi-Node Climate Risk Index is "
            f"**{worst.get('corridor', 'unknown')}** under **{worst.get('scenario', '?')}** "
            f"at horizon **{worst.get('horizon', '?')}**, with MN-CRI = "
            f"**{fmt(worst.get('value'))}**."
        )
    if shock:
        lines.append(
            f"- The single most damaging modeled shock is **{shock.get('shock')}** "
            f"with an estimated monthly-equivalent loss of **USD {shock.get('loss_usd', 0):,.0f}** "
            f"over {shock.get('duration_days')} days of disruption."
        )
    if bcr:
        lines.append(
            f"- The highest *deterministic* benefit-cost ratio at 5 percent discount is "
            f"at node **{bcr.get('node')}** ({bcr.get('measure')}), BCR = "
            f"**{fmt(bcr.get('bcr'))}**, NPV = **USD {bcr.get('npv_usd', 0):,.0f}**. "
            f"The manuscript reports Monte Carlo medians instead, which rank "
            f"differently; see `data/processed/adaptation_bcr_monte_carlo.csv`."
        )
    if sig:
        sig_text = "statistically significant" if sig.get("significant_at_5pct") else "not significant"
        lines.append(
            f"- Historical hazard exposure on monthly export volume is {sig_text} "
            f"(cumulative coefficient = "
            f"{fmt(sig.get('estimate_log_points', sig.get('estimate')))} log points, "
            f"p = {fmt(sig.get('p_value'))}). "
            f"A null result, not evidence of no effect: with six clusters the "
            f"minimum detectable effect is about 55 percent."
        )

    lines.append("\n## Scenario Spread\n")
    if delta:
        for row in delta:
            lines.append(
                f"- {row.get('corridor')}: MN-CRI rises from "
                f"{fmt(row.get('baseline'))} (baseline) to "
                f"{fmt(row.get('mn_cri'))} (RCP 8.5 2050), "
                f"Δ = **{fmt(row.get('delta'))}**."
            )
    else:
        lines.append("- Scenario delta not available.")

    lines.append("\n## What This Implies\n")
    lines.append(
        "- Concentration of risk at maritime nodes is consistent with the broader "
        "Asia coastal exposure literature; this study quantifies it for the specific "
        "corridors that carry Indonesian automotive exports.\n"
        "- The adaptation BCR ranking provides a defensible ordering for OJK-style "
        "climate stress testing of bank loan books exposed to automotive supply chain.\n"
        "- The historical regression is intended as a sanity check on the forward-looking "
        "scenario layer rather than a stand-alone causal claim."
    )

    lines.append("\n## Caveats\n")
    lines.append(
        "- WRI Aqueduct provides 2030 and 2050 anchors; 2040 is linearly interpolated.\n"
        "- CMIP6 indices use a 5-GCM ensemble mean, single-realization uncertainty is not propagated.\n"
        "- Trade quantities from UN Comtrade are partner-reported value; physical volumes may differ.\n"
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    p = get_paths()
    findings_path = p.insights / "findings.json"
    if not findings_path.exists():
        log.error("findings.json missing, run export_findings.py first")
        return 1
    findings = json.loads(findings_path.read_text(encoding="utf-8"))

    narrative = build_narrative(findings)
    narrative_path = p.insights / "findings_narrative.md"
    narrative_path.write_text(narrative, encoding="utf-8")
    log.info(f"narrative written -> {narrative_path.name}")

    # template substitution across reports + methodology
    targets = list(p.reports.glob("*.md")) + [p.docs / "methodology.md"]
    missing_global: list[str] = []
    for tgt in targets:
        if not tgt.exists():
            continue
        text = tgt.read_text(encoding="utf-8")
        if "{{" not in text:
            continue
        local_missing: list[str] = []
        new_text = substitute(text, findings, local_missing)
        if local_missing:
            log.warning(f"{tgt.name}: missing tokens {sorted(set(local_missing))}")
            missing_global.extend(local_missing)
        tgt.write_text(new_text, encoding="utf-8")
        log.info(f"resolved tokens in {tgt.name}")

    if missing_global:
        log.warning(f"{len(set(missing_global))} unique tokens were not resolved; "
                    "they have been replaced with [N/A] in their files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
