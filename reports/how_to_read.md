# How to read the numbers

<!-- GENERATED FILE. Edit scripts/build_docs.py, not this file. Every number below is read from data/processed/ at build time. -->

Every metric the pipeline produces: what it means, how it is bounded, and where its anchors come from.

## Hazard score, per node and hazard type

Dimensionless on [0, 1]. Piecewise linear from the raw hazard value, `N(x) = max{0, min[1, (x - L) / (H - L)]}`, with the windows below.

| Hazard | Low (score 0) | High (score 1) | Anchor |
|---|---|---|---|
| `flood_depth_m` | 0.0 m | 6.0 m | JRC industry depth-damage curve (Huizinga et al., 2017) |
| `coastal_depth_m` | 0.0 m | 6.0 m | JRC industry depth-damage curve (Huizinga et al., 2017) |
| `heat_txx_c` | 36.81 degrees C | 38.82 degrees C | AOI p50 and p99 of the same index, ETCCDI percentile convention (Zhang et al., 2011) |
| `r95p_mm` | 307.81 mm | 509.90 mm | AOI p50 and p99 of the same index, ETCCDI percentile convention (Zhang et al., 2011) |

A node score of 0 means no measurable hazard at that footprint. A score of 1 means the value sits at or above the upper anchor, so differences above it are not resolved.

Node hazard is the worst-of maximum across hazard types, following the compound risk convention of IPCC AR6 WGII Chapter 16.

## Multi-Node Climate Risk Index

Dimensionless, bounded on [0, 1] because the node weights sum to one and both hazard and vulnerability are bounded on [0, 1].

`MN-CRI(c,s,t) = sum over nodes i in corridor c of w_i * H_i,s,t * V_i`

- `w_i` node weight within the corridor, summing to one
- `H_i,s,t` worst-of node hazard under scenario s at horizon t
- `V_i` vulnerability factor for the node class

There is no exposure term. Exposure enters through the loss model, not through the index.

## Benefit-cost ratio

Dimensionless. Above one means discounted benefits exceed discounted costs over the appraisal period. Reported as a Monte Carlo distribution, not a point estimate, so read the median together with `P(BCR > 1)`; a median above one with a probability near a half is a coin flip, not a case for investment.

## Loss estimates

USD, at the value scale of the trade data. Supply-side losses are throughput lost against the unconstrained max-flow solution; demand-side losses are buyer-share weighted. Both scale linearly with closure duration, which is an assumption, not an estimate.

## What the panel regression does and does not say

The coefficient is a null result, not evidence of no effect. Read it with the minimum detectable effect reported alongside it: with eleven years of monthly data and six clusters, only effects larger than roughly 55 percent could have been detected.
