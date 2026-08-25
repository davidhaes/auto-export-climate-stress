from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScenarioSpec:
    rcp: str           # internal label, eg rcp45
    aqueduct_code: str # eg rcp4p5
    ssp_code: str      # eg ssp245
    pretty: str        # human label


SCENARIOS: dict[str, ScenarioSpec] = {
    "rcp45": ScenarioSpec("rcp45", "rcp4p5", "ssp245", "RCP 4.5 / SSP2-4.5"),
    "rcp85": ScenarioSpec("rcp85", "rcp8p5", "ssp585", "RCP 8.5 / SSP5-8.5"),
}


def resolve(rcp: str) -> ScenarioSpec:
    if rcp not in SCENARIOS:
        raise KeyError(f"unknown scenario `{rcp}`, expected one of {list(SCENARIOS)}")
    return SCENARIOS[rcp]
