"""Cost-benefit analysis with explicit parameter uncertainty.

All cost and effectiveness parameters are expressed as central estimate
plus literature-based range. Monte Carlo sampling from the ranges
propagates parameter uncertainty into BCR distributions.

Cost ranges:
  Port elevation/protection: USD 50-250M depending on port size, intervention
    scope, and treated area share. Based on:
    Hallegatte, Rentschler, Rozenberg (2019) Lifelines, World Bank, port
      adaptation cost ranges in Annex on infrastructure resilience.
    Aerts et al. (2014) Science Table 1 coastal megacity protection costs.

  Industrial estate drainage/floodgate: USD 10-50M per major estate.
    Aerts et al. (2018) Nature Climate Change industrial adaptation cost
    ranges scaled to estate area (typical 50-300 ha).

  Corridor route redundancy: USD 3-15M per alternative route capacity unit.
    Verschuur et al. (2023) Nature Communications port-hinterland
    adaptation cost estimates.

Effectiveness ranges:
  Port adaptation: 0.30-0.60 risk reduction. Aerts et al. (2014) Science
    Table 1 coastal protection effectiveness; Jongman (2018) Nature
    Communications flood adaptation effectiveness range.

  Plant adaptation: 0.20-0.45 risk reduction. Aerts et al. (2018) and
    Jongman (2018) industrial flood protection effectiveness range.

  Corridor redundancy: 0.10-0.35 risk reduction. Verschuur et al. (2023)
    route diversification effectiveness range.

Operating cost (OPEX):
  Annual OPEX is set as 1-4% of CAPEX, the typical range for major
  infrastructure per Hallegatte et al. (2019) Lifelines maintenance
  cost discussion.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AdaptationOption:
    node: str
    measure: str
    capex_usd: float
    capex_usd_range: tuple[float, float]
    opex_usd_year: float
    opex_pct_capex_range: tuple[float, float]
    risk_reduction: float
    risk_reduction_range: tuple[float, float]
    source_capex: str
    source_effectiveness: str
    notes: str = ""


# Tanjung Priok: large urban port, partial elevation of critical container
# and automotive terminals. Central capex 145M, plausible range 80-250M.
PORT_PRIOK = AdaptationOption(
    node="port_tanjung_priok",
    measure="elevation_and_surge_protection",
    capex_usd=145_000_000,
    capex_usd_range=(80_000_000, 250_000_000),
    opex_usd_year=2_500_000,
    opex_pct_capex_range=(0.01, 0.04),
    risk_reduction=0.45,
    risk_reduction_range=(0.30, 0.60),
    source_capex="Hallegatte et al. 2019 Lifelines; Aerts et al. 2014 Science Table 1",
    source_effectiveness="Aerts et al. 2014; Jongman 2018",
    notes="Partial elevation and surge protection at critical container/automotive terminals",
)

# Patimban: newer smaller port. Central 75M, range 30-150M.
PORT_PATIMBAN = AdaptationOption(
    node="port_patimban",
    measure="elevation_and_surge_protection",
    capex_usd=75_000_000,
    capex_usd_range=(30_000_000, 150_000_000),
    opex_usd_year=1_200_000,
    opex_pct_capex_range=(0.01, 0.04),
    risk_reduction=0.50,
    risk_reduction_range=(0.30, 0.60),
    source_capex="Hallegatte et al. 2019 scaled to port size",
    source_effectiveness="Aerts et al. 2014",
    notes="Greenfield port, smaller scale, newer construction allows lower-cost adaptation",
)

# Plant adaptation cost varies with industrial estate size and existing
# infrastructure quality. Public information on the two estates:
#   - KIIC (Karawang International Industrial City): ~1,400 ha gross area,
#     established 1990, hosts Toyota Astra Motor, Daihatsu, Astra Honda.
#     Reference: Kawasan Industri Indonesia statistical book; KIIC public
#     profile at https://www.kiic.co.id
#   - MM2100 Industrial Town: ~805 ha gross area, established 1990, hosts
#     Suzuki, Isuzu, Hino, Mitsubishi Fuso.
#     Reference: MM2100 public profile at https://www.mm2100.co.id
#
# Adaptation cost scaling: USD 50-150/m^2 per Aerts et al. (2018) applied
# to a treated area of 10-30% of gross estate area (drainage and floodgate
# infrastructure does not require treating the full estate, only critical
# production zones and drainage corridors).
#
# KIIC: 1,400 ha gross x 10-30% treated = 140-420 ha = 1.4-4.2 Mm^2
#       x USD 50-150/m^2 -> capex range USD 7-63M
# MM2100: 805 ha gross x 10-30% treated = 80-240 ha = 0.8-2.4 Mm^2
#       x USD 50-150/m^2 -> capex range USD 4-36M

PLANT_KIIC = AdaptationOption(
    node="plant_kiic",
    measure="drainage_and_floodgate_upgrade",
    capex_usd=28_000_000,
    capex_usd_range=(7_000_000, 63_000_000),
    opex_usd_year=500_000,
    opex_pct_capex_range=(0.01, 0.04),
    risk_reduction=0.30,
    risk_reduction_range=(0.20, 0.45),
    source_capex="Aerts et al. 2018 unit cost x KIIC public area data",
    source_effectiveness="Jongman 2018; Aerts et al. 2018",
    notes="KIIC 1,400 ha estate, larger of the two corridors plants",
)

PLANT_MM2100 = AdaptationOption(
    node="plant_mm2100",
    measure="drainage_and_floodgate_upgrade",
    capex_usd=16_000_000,
    capex_usd_range=(4_000_000, 36_000_000),
    opex_usd_year=300_000,
    opex_pct_capex_range=(0.01, 0.04),
    risk_reduction=0.30,
    risk_reduction_range=(0.20, 0.45),
    source_capex="Aerts et al. 2018 unit cost x MM2100 public area data",
    source_effectiveness="Jongman 2018; Aerts et al. 2018",
    notes="MM2100 805 ha estate, mid-size industrial estate",
)


# Corridor redundancy: alternative route or rail capacity
CORRIDOR_PRIOK = AdaptationOption(
    node="corridor_priok",
    measure="alternative_route_capacity",
    capex_usd=6_000_000,
    capex_usd_range=(3_000_000, 15_000_000),
    opex_usd_year=150_000,
    opex_pct_capex_range=(0.01, 0.04),
    risk_reduction=0.20,
    risk_reduction_range=(0.10, 0.35),
    source_capex="Verschuur et al. 2023 Nature Communications",
    source_effectiveness="Verschuur et al. 2023",
    notes="Alternative rail/road link to bypass critical chokepoints",
)

CORRIDOR_PATIMBAN = AdaptationOption(
    node="corridor_patimban",
    measure="alternative_route_capacity",
    capex_usd=5_000_000,
    capex_usd_range=(3_000_000, 15_000_000),
    opex_usd_year=150_000,
    opex_pct_capex_range=(0.01, 0.04),
    risk_reduction=0.20,
    risk_reduction_range=(0.10, 0.35),
    source_capex="Verschuur et al. 2023",
    source_effectiveness="Verschuur et al. 2023",
    notes="Alternative route capacity for Patimban corridor",
)


DEFAULT_OPTIONS = [
    PORT_PRIOK, PORT_PATIMBAN,
    PLANT_KIIC, PLANT_MM2100,
    CORRIDOR_PRIOK, CORRIDOR_PATIMBAN,
]


def npv(stream: list[float], discount_rate: float) -> float:
    return sum(v / ((1 + discount_rate) ** t) for t, v in enumerate(stream))


def expected_annual_loss(points: list[tuple[float, float]],
                         include_tail: bool = True) -> dict:
    """Expected annual loss by integrating a loss-exceedance curve.

    Parameters
    ----------
    points
        (loss_usd, return_period_years) pairs for one peril at one node. Each
        pair means "an event causing at least this loss occurs on average once
        per return_period years".
    include_tail
        Add the rectangular term `L_max * lambda_min`, representing events at
        least as severe as the largest modelled one. Without it the estimate
        ignores the tail entirely.

    Why this replaces summation
    ---------------------------
    The first release computed expected annual loss as `sum(loss_i / RP_i)`
    over every scenario mapped to a node. For Tanjung Priok that summed a
    7-day closure at RP 10, a 14-day closure at RP 20 and a 30-day closure at
    RP 50. Those are not mutually exclusive events; they are three points on
    one severity distribution for the same peril, and by the usual convention a
    return period of 10 years for the 7-day event means events of *at least*
    that severity occur at 0.1 per year, a rate that already contains the 14-day
    and 30-day events. Summing therefore counts the severe events two and three
    times over.

    The correct quantity is the integral of loss with respect to exceedance
    rate, which is what this function computes, trapezoidally between the
    modelled points plus the tail term.

    Losses smaller than the least severe modelled event are not represented at
    all, so the result is a lower bound on that side. That is reported rather
    than silently filled in.
    """
    pts = sorted(((float(l), 1.0 / float(rp)) for l, rp in points if rp > 0),
                 key=lambda t: t[0])
    if not pts:
        return {"eal_usd": 0.0, "n_points": 0, "method": "no points"}

    eal = 0.0
    for (l_lo, lam_lo), (l_hi, lam_hi) in zip(pts, pts[1:]):
        # lam decreases as loss increases
        eal += 0.5 * (l_lo + l_hi) * (lam_lo - lam_hi)

    tail = pts[-1][0] * pts[-1][1] if include_tail else 0.0
    return {
        "eal_usd": float(eal + tail),
        "eal_interpolated_usd": float(eal),
        "eal_tail_usd": float(tail),
        "n_points": len(pts),
        "smallest_modelled_loss_usd": float(pts[0][0]),
        "highest_exceedance_rate_per_year": float(pts[0][1]),
        "method": (
            "trapezoidal integration of the loss-exceedance curve plus a "
            "rectangular tail; losses below the smallest modelled event are "
            "not represented, so this is a lower bound on that side"
        ),
    }


def hazard_growth_path(node_scores_by_year: dict[int, float],
                       start_year: int, horizon_years: int,
                       reference_year: int) -> list[float]:
    """Multiplier per project year for a hazard score that changes over time.

    The benefit stream in the published analysis was flat across the 25-year
    horizon, while the rest of the paper argues that hazard intensifies to 2050.
    Holding avoided loss constant is internally inconsistent and biases every
    benefit-cost ratio downward.

    `node_scores_by_year` holds the modelled hazard score at the scenario
    anchor years. Values between anchors are linearly interpolated, values
    outside are held flat at the nearest anchor, and the whole path is
    normalised to the score at `reference_year` so that year one of the project
    reproduces the static estimate.
    """
    anchors = sorted(node_scores_by_year.items())
    if not anchors:
        return [1.0] * horizon_years

    years = [y for y, _ in anchors]
    scores = [s for _, s in anchors]

    def score_at(y: int) -> float:
        if y <= years[0]:
            return scores[0]
        if y >= years[-1]:
            return scores[-1]
        for (y0, s0), (y1, s1) in zip(anchors, anchors[1:]):
            if y0 <= y <= y1:
                w = (y - y0) / (y1 - y0) if y1 != y0 else 0.0
                return s0 * (1 - w) + s1 * w
        return scores[-1]

    ref = score_at(reference_year)
    if ref <= 0:
        return [1.0] * horizon_years
    return [score_at(start_year + t) / ref for t in range(horizon_years)]


def bcr(option: AdaptationOption, annual_avoided_loss_usd: float,
        horizon_years: int = 25, discount_rate: float = 0.05,
        growth_path: list[float] | None = None) -> dict:
    """Deterministic benefit-cost ratio.

    `growth_path` scales the avoided loss by year. Passing None reproduces the
    static-risk assumption used in the first release, in which the benefit is
    the same in 2050 as in 2026 despite the projected hazard trajectory.
    """
    path = growth_path or [1.0] * horizon_years
    benefits = [annual_avoided_loss_usd * option.risk_reduction * path[t]
                for t in range(horizon_years)]
    costs = [option.capex_usd] + [option.opex_usd_year
                                  for _ in range(horizon_years - 1)]
    pv_b = npv(benefits, discount_rate)
    pv_c = npv(costs, discount_rate)
    return {
        "benefit_growth": "rising with modelled hazard" if growth_path else "static",
        "node": option.node,
        "measure": option.measure,
        "capex_usd": option.capex_usd,
        "capex_usd_low": option.capex_usd_range[0],
        "capex_usd_high": option.capex_usd_range[1],
        "opex_usd_year": option.opex_usd_year,
        "risk_reduction": option.risk_reduction,
        "risk_reduction_low": option.risk_reduction_range[0],
        "risk_reduction_high": option.risk_reduction_range[1],
        "horizon_years": horizon_years,
        "discount_rate": discount_rate,
        "annual_avoided_loss_usd": annual_avoided_loss_usd,
        "pv_benefits_usd": pv_b,
        "pv_costs_usd": pv_c,
        "npv_usd": pv_b - pv_c,
        "bcr": pv_b / pv_c if pv_c > 0 else float("nan"),
        "source_capex": option.source_capex,
        "source_effectiveness": option.source_effectiveness,
    }


def bcr_monte_carlo(option: AdaptationOption, annual_avoided_loss_usd: float,
                    horizon_years: int = 25, discount_rate: float = 0.05,
                    n_iterations: int = 1000,
                    random_seed: int = 42,
                    return_period_scale_range: tuple[float, float] | None = None,
                    multiplier_range: tuple[float, float] | None = None,
                    growth_path: list[float] | None = None) -> dict:
    """Monte Carlo BCR with all four uncertain inputs propagated.

    The first release sampled only capex, opex percentage and risk reduction,
    while the manuscript claimed that return-period and cascading-multiplier
    uncertainty were propagated too. They were not: `RETURN_PERIOD_RANGES` was
    defined and never referenced, and the stress-test percentiles were computed
    and then ignored, the cost-benefit module reading only the central loss.
    Both are now sampled.

    `return_period_scale_range` and `multiplier_range` are multiplicative
    factors applied to the central avoided loss. Avoided loss is inversely
    proportional to the return period, so a return period drawn at twice the
    central value halves the benefit.

    Seeding: the caller must pass a distinct `random_seed` per option and
    discount rate. Reusing one seed, as the first release did, makes every
    option share an identical sequence of parameter percentiles, so
    cross-option comparisons run along a single common random path instead of
    being independent.
    """
    import numpy as np
    rng = np.random.default_rng(random_seed)
    path = np.asarray(growth_path if growth_path else [1.0] * horizon_years)
    disc = (1.0 + discount_rate) ** np.arange(horizon_years)

    capex_samples = rng.uniform(*option.capex_usd_range, size=n_iterations)
    opex_pct_samples = rng.uniform(*option.opex_pct_capex_range, size=n_iterations)
    rr_samples = rng.uniform(*option.risk_reduction_range, size=n_iterations)

    if return_period_scale_range:
        rp_scale = rng.uniform(*return_period_scale_range, size=n_iterations)
    else:
        rp_scale = np.ones(n_iterations)
    if multiplier_range:
        mult_scale = rng.uniform(*multiplier_range, size=n_iterations)
    else:
        mult_scale = np.ones(n_iterations)

    # avoided loss scales inversely with the return period drawn
    loss_samples = annual_avoided_loss_usd * mult_scale / rp_scale

    benefit_factor = float(np.sum(path / disc))
    opex_factor = float(np.sum(1.0 / disc[1:]))

    pv_b = loss_samples * rr_samples * benefit_factor
    pv_c = capex_samples * (1.0 + opex_pct_samples * opex_factor)

    with np.errstate(divide="ignore", invalid="ignore"):
        bcrs = np.where(pv_c > 0, pv_b / pv_c, np.nan)
    bcrs_clean = bcrs[np.isfinite(bcrs)]

    return {
        "node": option.node,
        "measure": option.measure,
        "discount_rate": discount_rate,
        "n_iterations": n_iterations,
        "random_seed": random_seed,
        "benefit_growth": "rising with modelled hazard" if growth_path else "static",
        "parameters_sampled": [
            "capex", "opex_pct_of_capex", "risk_reduction",
            *(["return_period"] if return_period_scale_range else []),
            *(["cascading_multiplier"] if multiplier_range else []),
        ],
        "bcr_mean": float(bcrs_clean.mean()),
        "bcr_median": float(np.median(bcrs_clean)),
        "bcr_p05": float(np.percentile(bcrs_clean, 5)),
        "bcr_p25": float(np.percentile(bcrs_clean, 25)),
        "bcr_p75": float(np.percentile(bcrs_clean, 75)),
        "bcr_p95": float(np.percentile(bcrs_clean, 95)),
        "prob_bcr_above_1": float((bcrs_clean > 1.0).mean()),
        "prob_bcr_above_1_5": float((bcrs_clean > 1.5).mean()),
    }
