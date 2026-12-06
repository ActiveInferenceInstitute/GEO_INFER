"""PSIS-LOO contract tests (STATS-02).

The model-comparison LOO path must use Pareto-smoothed importance sampling
(PSIS-LOO, Vehtari et al. 2017) when arviz is available, and must report the
method and Pareto-k diagnostics rather than silently presenting naive LOO as
PSIS-LOO.

arviz is imported at module level deliberately: the strict test contract
requires optional-dependency absence to be a loud ImportError, not a skip.

The reference is ``arviz.loo`` itself, called through the installed ArviZ
major's own API: an ``xarray.DataTree`` under arviz 1.x (Python 3.12 and
later) and ``InferenceData`` under arviz 0.23 (Python 3.11).
"""

import arviz  # top-level import: loud failure if absent
import numpy as np
import pytest
import xarray as xr

from geo_infer_bayes.core.model_comparison import ModelComparison

ARVIZ_1 = int(arviz.__version__.split(".", 1)[0]) >= 1


@pytest.fixture
def comparison():
    return ModelComparison()


@pytest.fixture
def ll_data():
    """Well-behaved posterior log-likelihood: 500 samples x 8 observations."""
    rng = np.random.default_rng(42)
    matrix = rng.normal(-1.0, 0.5, size=(500, 8))
    return {"log_likelihood_matrix": matrix}


def test_loo_uses_psis_method(comparison, ll_data):
    """LOO reports method='psis-loo' with a finite Pareto-k."""
    result = comparison._loo_comparison(None, ll_data)
    assert result["method"] == "psis-loo"
    assert "pareto_k_max" in result
    assert np.isfinite(result["pareto_k_max"])


def test_loo_elpd_finite_and_reasonable(comparison, ll_data):
    """ELPD is finite and on the same scale as the raw log-likelihoods."""
    result = comparison._loo_comparison(None, ll_data)
    assert np.isfinite(result["elpd_loo"])
    assert np.isfinite(result["se"])
    assert np.isfinite(result["p_loo"])
    # Log-likelihoods ~ N(-1, 0.5) → elpd per obs ~ -1; total over 8 obs < 0.
    assert result["elpd_loo"] < 0.0


def test_loo_close_to_naive_on_well_behaved_posterior(comparison, ll_data):
    """PSIS-LOO stays within a few elpd units of naive LOO on this posterior.

    PSIS smoothing legitimately shifts the estimate (heavy-tailed pointwise
    likelihoods); the exact agreement is pinned against arviz.loo in
    ``test_loo_matches_arviz_reference``. This test only guards against gross
    errors (e.g. sign/scale mistakes), with an absolute bound of 3.0 elpd
    units on a ~-7 to -9 elpd total.
    """
    result = comparison._loo_comparison(None, ll_data)
    ll = ll_data["log_likelihood_matrix"]
    max_ll = np.max(ll, axis=0)
    naive_i = np.log(np.mean(np.exp(ll - max_ll), axis=0)) + max_ll
    naive_loo = float(np.sum(naive_i))
    assert abs(result["elpd_loo"] - naive_loo) < 3.0


def _arviz_loo_reference(ll: np.ndarray) -> dict[str, float]:
    """Run ``arviz.loo`` on a one-chain ``(n_samples, n_obs)`` matrix."""
    n_samples, n_obs = ll.shape
    obs_coords = xr.Coordinates({"observation": np.arange(n_obs)})
    da_ll = xr.DataArray(
        ll[None, :, :],
        dims=("chain", "draw", "observation"),
        coords=obs_coords,
        name="y",
    )
    da_p = xr.DataArray(np.zeros((1, n_samples)), dims=("chain", "draw"), name="dummy")
    posterior = xr.Dataset({"dummy": da_p})
    log_likelihood = xr.Dataset({"y": da_ll})
    if ARVIZ_1:
        tree = xr.DataTree.from_dict(
            {"posterior": posterior, "log_likelihood": log_likelihood}
        )
        ref = arviz.loo(tree, pointwise=True)
        return {
            "elpd_loo": float(ref.elpd),
            "p_loo": float(ref.p),
            "se": float(ref.se),
            "pareto_k_max": float(np.max(ref.pareto_k)),
        }
    idata = arviz.InferenceData(posterior=posterior, log_likelihood=log_likelihood)
    ref = arviz.loo(idata, pointwise=True)
    # arviz 0.x reported se = sqrt(n * Var(elpd_i)) with the population
    # variance (ddof=0); arviz 1.x, R loo and Vehtari et al. (2017, eq. 23)
    # use the sample variance, a factor sqrt(n / (n - 1)) larger.
    return {
        "elpd_loo": float(ref["elpd_loo"]),
        "p_loo": float(ref["p_loo"]),
        "se": float(ref["se"]) * float(np.sqrt(n_obs / (n_obs - 1))),
        "pareto_k_max": float(np.max(ref["pareto_k"])),
    }


def test_loo_matches_arviz_reference(comparison, ll_data):
    """PSIS-LOO equals arviz.loo on the same matrix (verified formula)."""
    ref = _arviz_loo_reference(ll_data["log_likelihood_matrix"])

    result = comparison._loo_comparison(None, ll_data)
    assert result["elpd_loo"] == pytest.approx(ref["elpd_loo"], rel=1e-6)
    assert result["p_loo"] == pytest.approx(ref["p_loo"], rel=1e-6)
    assert result["se"] == pytest.approx(ref["se"], rel=1e-6)
    assert result["pareto_k_max"] == pytest.approx(ref["pareto_k_max"], rel=1e-6)


def test_loo_se_uses_the_sample_variance_of_pointwise_elpd(comparison, ll_data):
    """se = sqrt(n * V(elpd_i)) with V the sample variance (Vehtari et al. 2017)."""
    from scipy.special import logsumexp

    from geo_infer_bayes.utils.arviz_compat import psis_log_weights

    ll = ll_data["log_likelihood_matrix"]
    log_weights, _ = psis_log_weights(ll)
    elpd_i = logsumexp(log_weights + ll.T, axis=1)
    expected = np.sqrt(ll.shape[1] * np.var(elpd_i, ddof=1))

    result = comparison._loo_comparison(None, ll_data)
    assert result["se"] == pytest.approx(expected, rel=1e-12)
    assert result["elpd_loo"] == pytest.approx(float(np.sum(elpd_i)), rel=1e-12)


def test_loo_se_is_zero_for_a_single_observation(comparison):
    """One observation has no spread to estimate; se is 0, not NaN."""
    rng = np.random.default_rng(3)
    data = {"log_likelihood_matrix": rng.normal(-1.0, 0.5, size=(400, 1))}
    result = comparison._loo_comparison(None, data)
    assert result["se"] == 0.0
    assert np.isfinite(result["elpd_loo"])
