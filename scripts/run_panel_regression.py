from __future__ import annotations

import sys
from pathlib import Path

import json

import numpy as np
import pandas as pd
import xarray as xr

from auto_export_climate.econ.panel_model import fit_panel
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.logging_setup import get_logger

log = get_logger("panel")


def build_id_hazard_exposure() -> pd.DataFrame:
    """Monthly ID-side hazard exposure proxy from ERA5 total_precipitation.

    Methodology:
    1. Compute monthly mean precipitation over the AOI (Indonesia bbox).
    2. Convert ERA5 'tp' from m/day to mm/month.
    3. For each calendar month (Jan..Dec), compute the climatological
       mean and standard deviation across all years.
    4. Standardized Precipitation Anomaly (SPA) z-score:
           z_t = (precip_t - mu_month) / sigma_month
    5. Hazard exposure = positive deviations beyond +1 sigma
       (i.e., max(z - 1, 0)). This isolates extreme-wet anomalies
       relative to the seasonal climatology, not raw wet seasons.

    Returns
    -------
    DataFrame with columns:
        year_month       : "YYYY-MM"
        precip_mm_month  : raw monthly precipitation (mm)
        precip_z         : standardized seasonal anomaly (z-score)
        hazard_exposure  : max(z - 1, 0), positive-wet anomaly intensity
    """
    p = get_paths()
    files = sorted((p.data_raw / "era5_land").glob("total_precipitation_*.nc"))
    if not files:
        log.warning("no ERA5 precip files found; hazard_exposure will be NaN")
        return pd.DataFrame(columns=["year_month", "hazard_exposure"])

    series = []
    for f in files:
        try:
            ds = xr.open_dataset(f)
        except Exception as e:
            log.warning(f"skip {f.name}: {e}")
            continue

        var = "tp" if "tp" in ds.variables else list(ds.data_vars)[0]
        da = ds[var]

        time_dim = None
        for cand in ("valid_time", "time", "Time", "t"):
            if cand in da.dims:
                time_dim = cand
                break
        if time_dim is None:
            log.warning(f"skip {f.name}: no time dim in {da.dims}")
            ds.close()
            continue

        spatial_dims = [d for d in da.dims if d != time_dim]
        m = da.mean(dim=spatial_dims) if spatial_dims else da
        if m.ndim == 0:
            t_val = np.atleast_1d(ds[time_dim].values)
            m = xr.DataArray([float(m.values)], coords={time_dim: t_val}, dims=[time_dim])

        s = pd.Series(
            np.atleast_1d(m.values).astype(float),
            index=pd.to_datetime(np.atleast_1d(ds[time_dim].values)),
            name="precip_mm_month",
        )
        # ERA5-Land monthly means of total_precipitation are metres per day.
        # Convert to millimetres per month using the actual length of each
        # month. A fixed 30-day factor, used previously, overstates February by
        # about 7 percent and understates the 31-day months by about 3 percent.
        # Because the z-score below is computed within calendar month, a
        # constant per-month factor cancels and the hazard variable is
        # unaffected; the reported precip_mm_month levels were not.
        s = s * 1000.0 * s.index.days_in_month
        series.append(s)
        ds.close()

    if not series:
        log.warning("no ERA5 series produced; hazard_exposure will be empty")
        return pd.DataFrame(columns=["year_month", "hazard_exposure"])

    full = pd.concat(series).sort_index()
    # Deduplicate via timestamp-level groupby (keep datetime index)
    full = full.groupby(full.index).mean()

    log.info(f"ERA5 precip series built: n_months={len(full)}, "
             f"range=[{full.min():.2f}, {full.max():.2f}] mm/month")

    # === Standardized Precipitation Anomaly (SPA) ===
    df = pd.DataFrame({"precip_mm_month": full.values}, index=full.index)
    df["month"] = df.index.month
    clim = df.groupby("month")["precip_mm_month"].agg(["mean", "std"])
    df = df.join(clim, on="month", rsuffix="_clim")
    df["precip_z"] = (df["precip_mm_month"] - df["mean"]) / df["std"].replace(0, np.nan)
    df["precip_z"] = df["precip_z"].fillna(0.0)
    # Hazard exposure = positive-wet anomaly beyond +1 sigma
    df["hazard_exposure"] = (df["precip_z"] - 1.0).clip(lower=0)

    log.info(f"SPA z-score stats: mean={df['precip_z'].mean():.3f}, "
             f"std={df['precip_z'].std():.3f}, "
             f"min={df['precip_z'].min():.3f}, max={df['precip_z'].max():.3f}")
    n_nonzero = (df['hazard_exposure'] > 0).sum()
    log.info(f"hazard_exposure: {n_nonzero}/{len(df)} months exceed +1 sigma "
             f"({100*n_nonzero/len(df):.1f}%)")

    df = df.reset_index().rename(columns={"index": "date"})
    df["year_month"] = df["date"].dt.to_period("M").astype(str)
    out = df[["year_month", "precip_mm_month", "precip_z", "hazard_exposure"]]
    return out


def build_buyer_vuln(years_to_months: list[str]) -> pd.DataFrame:
    p = get_paths()
    nd = p.data_raw / "ndgain" / "ndgain_buyer_countries.csv"
    if not nd.exists():
        log.warning("ND-GAIN CSV not found; buyer_vuln will be empty")
        return pd.DataFrame(columns=["partner_iso3", "year_month", "buyer_vuln"])

    df = pd.read_csv(nd)
    base = (df[["iso3", "year", "vulnerability"]]
            .rename(columns={"iso3": "partner_iso3"})
            .dropna(subset=["vulnerability"]))

    if base.empty:
        log.warning("ND-GAIN CSV has no vulnerability data")
        return pd.DataFrame(columns=["partner_iso3", "year_month", "buyer_vuln"])

    # Carry-forward/backward: clamp year to available ND-GAIN range
    available_years = set(base["year"].unique())
    min_year = min(available_years)
    max_year = max(available_years)

    rows = []
    for ym in years_to_months:
        y = int(ym.split("-")[0])
        y_lookup = min(max(y, min_year), max_year)
        sub = base[base["year"] == y_lookup].copy()
        if sub.empty:
            continue
        sub["year_month"] = ym
        rows.append(sub[["partner_iso3", "year_month", "vulnerability"]])

    if not rows:
        return pd.DataFrame(columns=["partner_iso3", "year_month", "buyer_vuln"])

    out = pd.concat(rows, ignore_index=True).rename(columns={"vulnerability": "buyer_vuln"})
    log.info(f"buyer_vuln built: rows={len(out)}, partners={out['partner_iso3'].nunique()}, "
             f"ND-GAIN year range available={min_year}-{max_year}")
    return out


def main() -> int:
    p_paths = get_paths()
    trade_csv = p_paths.data_raw / "trade" / "exports_id_to_buyers_monthly.csv"
    if not trade_csv.exists():
        log.error("trade CSV missing, run fetch_trade_data.py first")
        return 1
    tr = pd.read_csv(trade_csv)
    if tr.empty:
        log.error("trade CSV empty")
        return 1
    tr["year_month"] = tr["year_month"].astype(str)
    # convert YYYYMM to YYYY-MM
    tr["year_month"] = tr["year_month"].str.replace(
        r"^(\d{4})(\d{2})$", r"\1-\2", regex=True
    )
    panel = (tr.groupby(["partner_iso3", "year_month"], as_index=False)["value_usd"].sum())
    panel["log_value"] = np.log1p(panel["value_usd"])

    hazard = build_id_hazard_exposure()
    if not hazard.empty:
        hazard["year_month"] = hazard["year_month"].astype(str)
    panel = panel.merge(hazard, on="year_month", how="left")

    yms = sorted(panel["year_month"].unique())
    bv = build_buyer_vuln(yms)
    panel = panel.merge(bv, on=["partner_iso3", "year_month"], how="left")

    # === Diagnostics before cleaning ===
    log.info(f"panel before cleaning: n={len(panel)}, "
             f"partners={sorted(panel['partner_iso3'].unique())}")
    log.info(f"panel year_month range: {panel['year_month'].min()} to {panel['year_month'].max()}")

    if hazard.empty:
        log.warning("hazard_exposure is empty; filling with 0")
    if bv.empty:
        log.warning("buyer_vuln is empty; will use per-country hardcoded ND-GAIN fallback")

    panel["hazard_exposure"] = panel["hazard_exposure"].fillna(0.0).astype(float)

    # Fill buyer_vuln: prefer median; if all NaN, use per-country hardcoded fallback
    bv_median = panel["buyer_vuln"].median()
    if pd.isna(bv_median):
        log.warning("buyer_vuln is all NaN -> using per-country hardcoded ND-GAIN fallback")
        fallback = {
            "PHL": 0.444, "VNM": 0.404, "SAU": 0.485,
            "MEX": 0.355, "THA": 0.366, "AUS": 0.233,
        }
        panel["buyer_vuln"] = panel["partner_iso3"].map(fallback).astype(float)
    else:
        panel["buyer_vuln"] = panel["buyer_vuln"].fillna(bv_median).astype(float)

    # PanelOLS requires datetime time index, not string
    panel["year_month"] = pd.to_datetime(panel["year_month"], format="%Y-%m")

    panel = panel.dropna(subset=["log_value", "hazard_exposure", "buyer_vuln"])

    log.info(f"panel after cleaning: n={len(panel)}, "
             f"entities={panel['partner_iso3'].nunique()}, "
             f"periods={panel['year_month'].nunique()}, "
             f"hazard_nonzero={(panel['hazard_exposure'] > 0).sum()}, "
             f"buyer_vuln_unique={panel['buyer_vuln'].nunique()}")

    if panel.empty:
        log.error("panel is empty after cleaning; cannot fit regression")
        return 1

    summary = fit_panel(panel)

    # flat table of every coefficient across the three specifications
    coef_rows = []
    for spec_key, spec in summary.items():
        for c in spec["coefficients"]:
            coef_rows.append({"specification": spec_key, **c})
        cum = spec.get("cumulative_response")
        if cum:
            coef_rows.append({"specification": spec_key, **cum,
                              "std_error": cum["std_error"],
                              "t_stat": cum["estimate"] / cum["std_error"]
                              if cum["std_error"] else float("nan"),
                              "ci_lower": float("nan"), "ci_upper": float("nan")})
    out = pd.DataFrame(coef_rows)
    out.to_csv(p_paths.data_processed / "panel_regression_results.csv",
               index=False, encoding="utf-8")

    (p_paths.data_processed / "panel_regression_full.json").write_text(
        json.dumps(summary, indent=2, default=float), encoding="utf-8"
    )

    a = summary["A_aggregate_timeseries"]
    b = summary["B_twoway_fe_interaction"]
    c = summary["C_oneway_fe_legacy"]
    lines = [
        "Historical-exposure regressions: three specifications",
        "",
        "A. Aggregate monthly time series (primary for the hazard effect)",
        f"   {a['description']}",
        f"   n_obs={a['n_obs']} (months)  R2={a['rsquared']:.4f}  "
        f"HAC maxlags={a['hac_maxlags']}",
    ]
    for co in a["coefficients"]:
        lines.append(
            f"   {co['variable']}: b={co['estimate']:.4f} "
            f"se={co['std_error']:.4f} p={co['p_value']:.4f}"
        )
    cum = a["cumulative_response"]
    lines += [
        f"   cumulative (0+1 month): b={cum['estimate']:.4f} "
        f"se={cum['std_error']:.4f} p={cum['p_value']:.4f}",
        "",
        "B. Two-way FE, exposure x buyer vulnerability (primary for the buyer claim)",
        f"   {b['description']}",
        f"   n_obs={b['n_obs']}  entities={b['n_entities']}  periods={b['n_periods']}",
    ]
    for co in b["coefficients"]:
        lines.append(
            f"   {co['variable']}: b={co['estimate']:.4f} "
            f"p_wild_bootstrap={co['p_value']:.4f} "
            f"(G={b['inference']['n_clusters']}, "
            f"{b['inference']['n_boot_effective']} reps, Webb weights)"
        )
    lines += [
        "",
        "C. Published one-way FE specification, for comparison only",
        f"   n_obs={c['n_obs']}  entities={c['n_entities']}  R2={c['rsquared']:.4f}",
    ]
    for co in c["coefficients"]:
        lines.append(
            f"   {co['variable']}: b={co['estimate']:.4f} "
            f"p_wild_bootstrap={co['p_value']:.4f}"
        )
    lines += ["   CAVEAT: " + c["caveat"], ""]

    Path(p_paths.data_processed / "panel_regression_summary.txt").write_text(
        "\n".join(lines), encoding="utf-8"
    )
    for line in lines:
        log.info(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
