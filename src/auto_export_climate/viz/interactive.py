from __future__ import annotations

import json
from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
from folium.plugins import Fullscreen, MeasureControl
from plotly import graph_objects as go


def base_map(center: tuple[float, float], zoom: int = 9) -> folium.Map:
    m = folium.Map(location=list(center), zoom_start=zoom,
                   tiles="CartoDB positron", control_scale=True)
    Fullscreen(position="topright").add_to(m)
    MeasureControl(primary_length_unit="kilometers").add_to(m)
    return m


def add_aoi_layer(m: folium.Map, gdf: gpd.GeoDataFrame, name: str,
                  color: str, opacity: float = 0.6) -> folium.FeatureGroup:
    fg = folium.FeatureGroup(name=name, show=True)
    folium.GeoJson(
        data=json.loads(gdf.to_json()),
        style_function=lambda _: {
            "color": "#333333", "weight": 1,
            "fillColor": color, "fillOpacity": opacity,
        },
        tooltip=folium.GeoJsonTooltip(fields=[c for c in gdf.columns if c != "geometry"][:4]),
    ).add_to(fg)
    fg.add_to(m)
    return fg


def add_node_markers(m: folium.Map, df: pd.DataFrame, name: str,
                     score_col: str = "score") -> None:
    fg = folium.FeatureGroup(name=name, show=False)
    for _, r in df.iterrows():
        lat, lon = r.get("lat"), r.get("lon")
        if lat is None or lon is None:
            continue
        score = float(r.get(score_col, 0.0))
        radius = 6 + 14 * score
        color = "#B2182B" if score > 0.5 else "#1B7837"
        folium.CircleMarker(
            location=[lat, lon], radius=radius, color=color,
            weight=1, fill=True, fillOpacity=0.7,
            tooltip=f"{r.get('label', '')}<br>{score_col}={score:.2f}",
        ).add_to(fg)
    fg.add_to(m)


def plotly_div(df: pd.DataFrame, kind: str) -> str:
    if kind == "fan" and not df.empty:
        fig = go.Figure()
        for scn in df["scenario"].unique():
            sub = df[df["scenario"] == scn].sort_values("year")
            fig.add_trace(go.Scatter(x=sub["year"], y=sub["value_at_risk_pct"],
                                     mode="lines+markers", name=scn))
        fig.update_layout(template="plotly_white",
                          xaxis_title="Year", yaxis_title="Export-at-risk (%)",
                          height=350, margin=dict(l=40, r=20, t=30, b=40))
        return fig.to_html(include_plotlyjs="cdn", full_html=False, div_id="fan_chart")
    if kind == "bcr" and not df.empty:
        pv = df.pivot_table(index="node", columns="discount_rate", values="bcr")
        fig = go.Figure(data=go.Heatmap(
            z=pv.values, x=[f"{c*100:.0f}%" for c in pv.columns], y=list(pv.index),
            colorscale="RdBu_r", zmin=0, zmax=max(2.0, float(pv.values.max())),
            colorbar_title="BCR",
        ))
        fig.update_layout(template="plotly_white", height=350,
                          margin=dict(l=80, r=20, t=30, b=40))
        return fig.to_html(include_plotlyjs=False, full_html=False, div_id="bcr_chart")
    return ""


def assemble_html(map_html: str, fan_div: str, bcr_div: str, out_path: Path) -> None:
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/>
<title>Auto-Export Climate Stress — Explorer</title>
<style>
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; margin: 0; padding: 0; }}
  header {{ background: #102A43; color: #fff; padding: 14px 22px; }}
  header h1 {{ margin: 0; font-size: 18px; }}
  header p {{ margin: 4px 0 0 0; font-size: 12px; opacity: 0.85; }}
  .row {{ display: grid; grid-template-columns: 1.4fr 1fr; gap: 12px; padding: 12px; }}
  .panel {{ background: #fff; border: 1px solid #DDE3EA; border-radius: 6px; padding: 10px; }}
  .panel h3 {{ margin: 4px 0 8px 0; font-size: 14px; color: #102A43; }}
  .map-wrap {{ height: 620px; }}
  .map-wrap iframe, .map-wrap div {{ height: 100% !important; }}
  footer {{ font-size: 11px; color: #555; padding: 10px 22px; }}
</style>
</head><body>
<header>
  <h1>Climate Stress Test — Indonesian Automotive Export Supply Chain</h1>
  <p>Multi-node hazard explorer with IPCC RCP scenarios. Toggle layers in the map control.</p>
</header>
<div class="row">
  <div class="panel map-wrap">
    <h3>Corridor Map</h3>
    {map_html}
  </div>
  <div class="panel">
    <h3>Export-at-risk trajectory</h3>
    {fan_div}
    <h3 style="margin-top:14px">Adaptation BCR by node</h3>
    {bcr_div}
  </div>
</div>
<footer>Sources: WRI Aqueduct v2 · NEX-GDDP-CMIP6 · ERA5-Land · UN Comtrade · ND-GAIN.</footer>
</body></html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
