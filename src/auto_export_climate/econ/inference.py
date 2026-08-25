"""Inference tools for designs with very few clusters.

The historical-exposure regression in this study has six buyer countries. Cluster
robust standard errors are asymptotic in the *number of clusters*, and at six
they are badly biased downward, which inflates t statistics and understates
p values. The published version of this analysis reported p = 0.016 from a
six-cluster sandwich estimator; that number should not be relied on.

The standard remedy at this cluster count is the wild cluster bootstrap with the
null imposed, using Webb's six-point weights rather than Rademacher weights.
Rademacher weights admit only 2^G distinct draws, which is 64 at G = 6, so the
bootstrap p value is coarse and cannot fall below 1/64. Webb weights give 6^G
draws and a usable p value at this cluster count.

References
  Cameron, A. C., Gelbach, J. B., Miller, D. L. (2008). Bootstrap-based
    improvements for inference with clustered errors. Review of Economics and
    Statistics, 90(3), 414-427.
  Webb, M. D. (2014). Reworking wild bootstrap based inference for clustered
    errors. Queen's Economics Department Working Paper 1315.
  Roodman, D., MacKinnon, J. G., Nielsen, M. O., Webb, M. D. (2019). Fast and
    wild: bootstrap inference in Stata using boottest. The Stata Journal, 19(1),
    4-60.
"""
from __future__ import annotations

import numpy as np

# Webb (2014) six-point weights, each with probability 1/6
WEBB_WEIGHTS = np.array([
    -np.sqrt(1.5), -1.0, -np.sqrt(0.5),
    np.sqrt(0.5), 1.0, np.sqrt(1.5),
])


def _ols(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta


def _cluster_se_single(h: np.ndarray, resid: np.ndarray,
                       cluster_pos: list[np.ndarray]) -> np.ndarray:
    """CR0 standard error of one coefficient, for one or many residual vectors.

    Only the variance of the tested coefficient is needed, so the full k x k
    sandwich is never formed. With a = (X'X)^-1 e_j and h = X a, the CR0
    variance of beta_j reduces to

        var(beta_j) = sum_g ( h_g . u_g )^2

    because e_j' (X'X)^-1 X_g' u_g = (X_g a)' u_g = h_g . u_g. Since h depends
    only on the design matrix, which is fixed across bootstrap replications, it
    is computed once and every replication costs O(n).

    `resid` may be (n,) for a single fit or (n, B) for B bootstrap draws.
    """
    two_d = resid.ndim == 2
    R = resid if two_d else resid[:, None]
    acc = np.zeros(R.shape[1])
    for pos in cluster_pos:
        s = h[pos] @ R[pos]  # (B,)
        acc += s * s
    se = np.sqrt(np.clip(acc, 0.0, None))
    return se if two_d else se[0]


def wild_cluster_bootstrap(
    X: np.ndarray,
    y: np.ndarray,
    clusters: np.ndarray,
    test_index: int,
    n_boot: int = 9999,
    seed: int = 42,
) -> dict:
    """Restricted wild cluster bootstrap p value for H0: beta[test_index] = 0.

    The null is imposed by refitting without the tested column, resampling the
    restricted residuals with cluster-level Webb weights, and recomputing the
    cluster-robust t statistic on each resample. This is the variant Cameron,
    Gelbach and Miller (2008) recommend and the one implemented in `boottest`.

    Parameters
    ----------
    X : design matrix including all fixed-effect dummies and the intercept.
    y : dependent variable.
    clusters : cluster identifier per observation.
    test_index : column of X whose coefficient is tested.
    n_boot : bootstrap replications.
    seed : RNG seed.

    Returns
    -------
    dict with the observed coefficient and t statistic, the bootstrap p value,
    the bootstrap 95 percent confidence interval on the t statistic, and the
    cluster count.
    """
    rng = np.random.default_rng(seed)
    n, k = X.shape

    uniq = np.unique(clusters)
    cluster_pos = [np.flatnonzero(clusters == g) for g in uniq]

    # Design-dependent quantities, constant across replications.
    XtX_inv = np.linalg.pinv(X.T @ X)
    P = XtX_inv @ X.T                      # k x n, maps y to beta
    e_j = np.zeros(k)
    e_j[test_index] = 1.0
    a = XtX_inv @ e_j
    h = X @ a                              # n-vector, see _cluster_se_single

    beta_hat = P @ y
    resid_hat = y - X @ beta_hat
    se_hat = _cluster_se_single(h, resid_hat, cluster_pos)
    t_obs = beta_hat[test_index] / se_hat if se_hat > 0 else np.nan

    # restricted fit: drop the tested regressor, impose beta = 0
    keep = [j for j in range(k) if j != test_index]
    X_r = X[:, keep]
    beta_r = _ols(X_r, y)
    fitted_r = X_r @ beta_r
    resid_r = y - fitted_r

    # One Webb weight per cluster per replication, applied to the restricted
    # residuals. All replications are generated and solved at once.
    W = rng.choice(WEBB_WEIGHTS, size=(len(uniq), n_boot))
    U = np.empty((n, n_boot))
    for pos, w_row in zip(cluster_pos, W):
        U[pos, :] = resid_r[pos, None] * w_row[None, :]
    Y = fitted_r[:, None] + U

    B = P @ Y                              # k x n_boot
    R = Y - X @ B
    se_b = _cluster_se_single(h, R, cluster_pos)
    with np.errstate(divide="ignore", invalid="ignore"):
        t_star = np.where(se_b > 0, B[test_index, :] / se_b, np.nan)

    finite = np.isfinite(t_star)
    t_star = t_star[finite]
    p_boot = float(np.mean(np.abs(t_star) >= abs(t_obs)))

    return {
        "coefficient": float(beta_hat[test_index]),
        "se_cluster_cr0": float(se_hat),
        "t_observed": float(t_obs),
        "p_wild_cluster_bootstrap": p_boot,
        "n_clusters": int(len(uniq)),
        "n_boot_effective": int(finite.sum()),
        "boot_t_q025": float(np.quantile(t_star, 0.025)),
        "boot_t_q975": float(np.quantile(t_star, 0.975)),
        "weights": "Webb (2014) six-point",
        "null_imposed": True,
    }
