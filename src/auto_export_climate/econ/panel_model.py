"""Historical-exposure regressions linking climate exposure to export value.

Design note, and why the published specification was replaced
-------------------------------------------------------------
The manuscript writes the model as a two-way fixed-effects panel,

    log(value_it + 1) = b1 * exposure_t + b2 * vuln_it + a_i + a_t + e_it

and the previous implementation ran it with `time_effects=False`, with the
inline comment "disabled: hazard_exposure is common across entities". That
comment identifies the problem exactly. `exposure_t` is a single Indonesia-wide
monthly series, identical across all six partners, so it is perfectly collinear
with the time effects `a_t`. The equation as written in the paper is not
estimable, and the equation that was estimated is not the one in the paper.

Three further problems followed from that:

  * Dropping the time effects to make the regressor estimable also removes the
    only control for global shocks. Over 2015-2025 those include COVID-19, the
    semiconductor shortage, the container freight cycle and the commodity price
    cycle, all of which move automotive export value and none of which is
    orthogonal to Indonesian rainfall anomalies over an eleven-year window. The
    resulting coefficient cannot carry a causal reading.

  * The panel dimension buys nothing for the hazard coefficient. With treatment
    constant across entities, the effective sample is 132 months, not 792
    partner-months. Reporting n = 792 overstates the information content by a
    factor of six.

  * Inference used a six-cluster sandwich estimator. Cluster-robust standard
    errors are asymptotic in the number of clusters and are severely biased at
    six.

  * `buyer_vuln` is ND-GAIN, available only for 2015-2019 in the extract used
    here and carried forward thereafter, so it is constant within country for 84
    of 132 months and near-collinear with the entity effects.

What is estimated instead
-------------------------
Three specifications, reported together, each matched to what the data can
actually identify.

  A. Aggregate time series (primary for the hazard effect).
     log(total exports_t) on hazard exposure, with year effects and
     month-of-year effects, HAC (Newey-West) standard errors. Year effects
     absorb COVID-19, the chip shortage and the freight cycle at annual
     resolution; month-of-year effects absorb the shipping and monsoon
     seasonal cycle. The hazard variable varies within year, so it remains
     identified. n = 132, which is the honest sample size for this question.

  B. Panel heterogeneity (primary for the buyer-vulnerability claim).
     Two-way fixed effects with the interaction exposure_t * vuln_i as the
     regressor. Because the interaction varies across both i and t, the model
     the manuscript writes down becomes estimable: `a_t` absorbs the exposure
     main effect and every other global shock, `a_i` absorbs the vulnerability
     level, and the interaction is identified off differential response. This
     is the specification that can support the paper's claim that buyer climate
     vulnerability matters. Inference by wild cluster bootstrap with Webb
     weights, not by the six-cluster sandwich.

  C. The published one-way specification, retained unchanged for comparison so
     that readers of the earlier version can see what moved, reported with its
     p value recomputed by wild cluster bootstrap and flagged as not
     identifying a causal effect.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .inference import wild_cluster_bootstrap

log = logging.getLogger("panel_model")


# ---------------------------------------------------------------- helpers

def _newey_west_lags(n_periods: int) -> int:
    """Automatic bandwidth, floor(4 * (T/100)^(2/9)), the common default."""
    return int(np.floor(4 * (n_periods / 100.0) ** (2.0 / 9.0)))


def _dummies(series: pd.Series, prefix: str, drop_first: bool = True) -> pd.DataFrame:
    return pd.get_dummies(series, prefix=prefix, drop_first=drop_first, dtype=float)


def _coef_record(name: str, beta: float, se: float, pvalue: float,
                 ci: tuple[float, float] | None = None) -> dict:
    return {
        "variable": name,
        "estimate": float(beta),
        "std_error": float(se),
        "t_stat": float(beta / se) if se > 0 else float("nan"),
        "p_value": float(pvalue),
        "ci_lower": float(ci[0]) if ci else float("nan"),
        "ci_upper": float(ci[1]) if ci else float("nan"),
    }


# ---------------------------------------------------- A: aggregate series

def fit_aggregate_timeseries(panel: pd.DataFrame, dep_value: str = "value_usd",
                             regressor: str = "hazard_exposure",
                             lags: tuple[int, ...] = (0, 1)) -> dict:
    """Specification A. Aggregate monthly exports on hazard exposure.

    Year and month-of-year effects; HAC standard errors. Contemporaneous and
    one-month-lagged exposure are entered together, and their sum is reported
    as the cumulative two-month response.
    """
    agg = (panel.groupby("year_month", as_index=False)
                .agg(**{dep_value: (dep_value, "sum"),
                        regressor: (regressor, "first")})
                .sort_values("year_month"))
    agg["log_value"] = np.log(agg[dep_value])
    ym = pd.to_datetime(agg["year_month"])
    agg["year"] = ym.dt.year
    agg["month"] = ym.dt.month

    cols = {}
    for L in lags:
        cols[f"{regressor}_lag{L}" if L else regressor] = agg[regressor].shift(L)
    lagged = pd.DataFrame(cols, index=agg.index)

    X = pd.concat([
        lagged,
        _dummies(agg["year"], "year"),
        _dummies(agg["month"], "month"),
    ], axis=1)
    X = sm.add_constant(X, has_constant="add")

    keep = lagged.notna().all(axis=1)
    X, y = X[keep], agg.loc[keep, "log_value"]

    maxlags = _newey_west_lags(len(y))
    res = sm.OLS(y.to_numpy(float), X.to_numpy(float)).fit(
        cov_type="HAC", cov_kwds={"maxlags": maxlags, "use_correction": True}
    )

    names = list(X.columns)
    haz_cols = [c for c in names if c.startswith(regressor)]
    idx = [names.index(c) for c in haz_cols]

    coefs = []
    for c, i in zip(haz_cols, idx):
        ci = res.conf_int()[i]
        coefs.append(_coef_record(c, res.params[i], res.bse[i], res.pvalues[i],
                                  (ci[0], ci[1])))

    # cumulative response = sum of the lag coefficients, with delta-method SE
    R = np.zeros(len(names))
    R[idx] = 1.0
    cum = float(R @ res.params)
    cum_se = float(np.sqrt(R @ res.cov_params() @ R))
    cum_p = float(2 * (1 - sm.stats.stattools.stats.norm.cdf(abs(cum / cum_se)))) \
        if cum_se > 0 else float("nan")

    # Minimum detectable effect at 5% size and 80% power, for the cumulative
    # response. A null result is only informative about effects larger than
    # this, and with 19 of 132 months carrying a non-zero exposure value the
    # design has limited power. Reporting the MDE alongside the null is what
    # distinguishes "no effect" from "no statistical power to see one".
    mde = 2.802 * cum_se  # (z_{0.975} + z_{0.80}) = 1.960 + 0.842
    n_exposed = int((agg.loc[keep, regressor] > 0).sum())

    return {
        "specification": "A_aggregate_timeseries",
        "description": (
            "log(total monthly exports) on hazard exposure with year and "
            "month-of-year fixed effects; Newey-West HAC standard errors"
        ),
        "n_obs": int(len(y)),
        "n_periods": int(len(y)),
        "n_months_with_exposure": n_exposed,
        "hac_maxlags": maxlags,
        "rsquared": float(res.rsquared),
        "rsquared_adj": float(res.rsquared_adj),
        "coefficients": coefs,
        "cumulative_response": {
            "variable": f"sum of {', '.join(haz_cols)}",
            "estimate": cum,
            "std_error": cum_se,
            "p_value": cum_p,
        },
        "power": {
            "mde_log_points_at_80pct_power": float(mde),
            "mde_percent_change": float(100 * (np.exp(mde) - 1)),
            "note": (
                f"Only {n_exposed} of {len(y)} months carry a non-zero exposure "
                f"value, so the design can detect only large effects. A null "
                f"result here is not evidence that the effect is zero, only "
                f"that it is smaller than the stated minimum detectable effect."
            ),
        },
    }


# ------------------------------------------- B: two-way FE with interaction

def fit_panel_interaction(panel: pd.DataFrame, dep: str = "log_value",
                          exposure: str = "hazard_exposure",
                          vuln: str = "buyer_vuln",
                          n_boot: int = 9999, seed: int = 42) -> dict:
    """Specification B. Two-way fixed effects on exposure x buyer vulnerability.

    Entity and time dummies are entered explicitly rather than absorbed, so the
    same design matrix can be handed to the wild cluster bootstrap.
    """
    df = panel.dropna(subset=[dep, exposure, vuln]).copy()

    # centre both components so the interaction is interpretable at the means
    df["_exp_c"] = df[exposure] - df[exposure].mean()
    df["_vul_c"] = df[vuln] - df[vuln].mean()
    df["exposure_x_vuln"] = df["_exp_c"] * df["_vul_c"]

    X = pd.concat([
        df[["exposure_x_vuln"]],
        _dummies(df["partner_iso3"], "entity"),
        _dummies(df["year_month"].astype(str), "period"),
    ], axis=1)
    X = sm.add_constant(X, has_constant="add")

    names = list(X.columns)
    Xa = X.to_numpy(float)
    ya = df[dep].to_numpy(float)
    clusters = df["partner_iso3"].to_numpy()

    boot = wild_cluster_bootstrap(
        Xa, ya, clusters, test_index=names.index("exposure_x_vuln"),
        n_boot=n_boot, seed=seed,
    )

    res = sm.OLS(ya, Xa).fit()
    return {
        "specification": "B_twoway_fe_interaction",
        "description": (
            "log(value+1) on (hazard exposure x buyer vulnerability), both "
            "centred, with partner and year-month fixed effects; wild cluster "
            "bootstrap inference"
        ),
        "n_obs": int(len(df)),
        "n_entities": int(df["partner_iso3"].nunique()),
        "n_periods": int(df["year_month"].nunique()),
        "rsquared": float(res.rsquared),
        "identification_note": (
            "The exposure main effect is absorbed by the time effects and the "
            "vulnerability level by the entity effects. Only the differential "
            "response is identified, which is what the interaction estimates."
        ),
        "coefficients": [
            _coef_record("exposure_x_vuln", boot["coefficient"],
                         boot["se_cluster_cr0"],
                         boot["p_wild_cluster_bootstrap"])
        ],
        "inference": boot,
    }


# ------------------------------------- C: published one-way FE, for comparison

def fit_oneway_fe_legacy(panel: pd.DataFrame, dep: str = "log_value",
                         regressors: tuple[str, ...] = ("hazard_exposure", "buyer_vuln"),
                         n_boot: int = 9999, seed: int = 42) -> dict:
    """Specification C. The published one-way (entity only) fixed-effects model.

    Retained unchanged so the earlier result can be traced, but reported with a
    wild cluster bootstrap p value in place of the six-cluster sandwich p value,
    and flagged as not identifying a causal effect: without time effects the
    exposure coefficient absorbs every global shock over 2015-2025.
    """
    df = panel.dropna(subset=[dep, *regressors]).copy()
    kept = [r for r in regressors if df[r].nunique(dropna=True) > 1]
    dropped = [r for r in regressors if r not in kept]
    for r in dropped:
        log.warning(f"dropping regressor '{r}': no variation")
    if not kept:
        raise ValueError("no regressor with variation left after pruning constants")

    X = pd.concat([df[kept], _dummies(df["partner_iso3"], "entity")], axis=1)
    X = sm.add_constant(X, has_constant="add")
    names = list(X.columns)
    Xa = X.to_numpy(float)
    ya = df[dep].to_numpy(float)
    clusters = df["partner_iso3"].to_numpy()

    res = sm.OLS(ya, Xa).fit()
    coefs, inference = [], {}
    for r in kept:
        boot = wild_cluster_bootstrap(
            Xa, ya, clusters, test_index=names.index(r), n_boot=n_boot, seed=seed
        )
        inference[r] = boot
        coefs.append(_coef_record(r, boot["coefficient"], boot["se_cluster_cr0"],
                                  boot["p_wild_cluster_bootstrap"]))

    return {
        "specification": "C_oneway_fe_legacy",
        "description": (
            "Published specification: entity fixed effects only, no time "
            "effects. Reported for comparison with the earlier version."
        ),
        "caveat": (
            "Not causally identified. With no time effects, the hazard "
            "coefficient is confounded with COVID-19, the semiconductor "
            "shortage, the freight cycle and every other global shock over "
            "2015-2025. The effective sample for the hazard variable is 132 "
            "months, not 792 partner-months, because treatment does not vary "
            "across entities. buyer_vuln is near-collinear with the entity "
            "effects because the ND-GAIN extract ends in 2019 and is carried "
            "forward."
        ),
        "n_obs": int(len(df)),
        "n_entities": int(df["partner_iso3"].nunique()),
        "rsquared": float(res.rsquared),
        "dropped_regressors": dropped,
        "coefficients": coefs,
        "inference": inference,
    }


def fit_panel(panel: pd.DataFrame, dep: str = "log_value",
              regressors: tuple[str, ...] = ("hazard_exposure", "buyer_vuln"),
              n_boot: int = 9999, seed: int = 42) -> dict:
    """Run all three specifications and return them together."""
    return {
        "A_aggregate_timeseries": fit_aggregate_timeseries(panel),
        "B_twoway_fe_interaction": fit_panel_interaction(
            panel, dep=dep, n_boot=n_boot, seed=seed
        ),
        "C_oneway_fe_legacy": fit_oneway_fe_legacy(
            panel, dep=dep, regressors=regressors, n_boot=n_boot, seed=seed
        ),
    }
