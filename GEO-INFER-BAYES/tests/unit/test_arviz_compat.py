"""ArviZ 0.x / 1.x compatibility layer contracts.

The lock resolves arviz 0.23 (InferenceData) on Python 3.11 and arviz 1.x
(xarray DataTree) on Python 3.12 and later. These tests run against whichever
is installed and check that GEO-INFER-BAYES builds, reads, smooths and plots
posteriors the same way under both: explicit ``(chain, draw, ...)`` layouts,
normalized PSIS weights, the short-chain PSIS convention (raw weights with
``k = inf``), and one plot per call.
"""

import arviz
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
import xarray as xr
from scipy.special import logsumexp

from geo_infer_bayes.core.posterior import PosteriorAnalysis
from geo_infer_bayes.models.spatial_gp import SpatialGP
from geo_infer_bayes.utils import arviz_compat
from geo_infer_bayes.utils.arviz_compat import (
    from_posterior_dataset,
    from_posterior_draws,
    is_arviz_data,
    psis_log_weights,
)


def test_major_version_selects_the_native_container() -> None:
    major = int(arviz.__version__.split(".", 1)[0])
    assert arviz_compat.ARVIZ_MAJOR == major
    assert arviz_compat.USES_DATATREE is (major >= 1)
    data = from_posterior_draws({"mu": np.zeros((2, 5))})
    if major >= 1:
        assert isinstance(data, xr.DataTree)
    assert is_arviz_data(data)
    assert not is_arviz_data({"mu": np.zeros((2, 5))})


def test_draws_keep_chain_draw_and_event_axes() -> None:
    rng = np.random.default_rng(0)
    beta = rng.normal(size=(3, 40, 2))
    data = from_posterior_draws(
        {"beta": beta, "sigma": rng.gamma(2.0, size=(3, 40))},
        observed_data={"y": np.arange(6.0), "X": np.ones((6, 2))},
    )
    sizes = dict(data.posterior["beta"].sizes)
    assert (sizes["chain"], sizes["draw"]) == (3, 40)
    np.testing.assert_array_equal(data.posterior["beta"].values, beta)
    np.testing.assert_array_equal(data.observed_data["y"].values, np.arange(6.0))


def test_observed_dataset_is_kept_with_its_coordinates() -> None:
    observed = xr.Dataset(
        {"y": ("site", np.array([1.0, 2.0, 4.0]))},
        coords={"site": ["a", "b", "c"]},
    )
    data = from_posterior_draws({"mu": np.zeros((1, 8))}, observed_data=observed)
    assert list(data.observed_data["site"].values) == ["a", "b", "c"]
    np.testing.assert_array_equal(data.observed_data["y"].values, [1.0, 2.0, 4.0])


def test_pooled_draws_without_a_chain_axis_are_rejected() -> None:
    with pytest.raises(ValueError, match=r"\(chain, draw, \.\.\.\)"):
        from_posterior_draws({"mu": np.zeros(10)})


def test_posterior_dataset_requires_sample_dims() -> None:
    dataset = xr.Dataset({"mu": (("chain", "draw"), np.ones((2, 4)))})
    assert from_posterior_dataset(dataset).posterior["mu"].shape == (2, 4)
    with pytest.raises(ValueError, match="draw"):
        from_posterior_dataset(xr.Dataset({"mu": ("chain", np.ones(2))}))


def test_summary_has_shared_columns_and_the_installed_interval_columns() -> None:
    rng = np.random.default_rng(6)
    draws = rng.normal(loc=2.0, size=(2, 200))
    table = arviz_compat.summary(
        from_posterior_draws({"mu": draws, "tau": rng.gamma(2.0, size=(2, 200))}),
        var_names=["mu"],
    )
    assert list(table.index) == ["mu"]
    shared = ["mean", "sd", "ess_bulk", "ess_tail", "r_hat", "mcse_mean", "mcse_sd"]
    assert set(shared) <= set(table.columns)
    interval = (
        ["eti89_lb", "eti89_ub"]
        if arviz_compat.USES_DATATREE
        else ["hdi_3%", "hdi_97%"]
    )
    assert set(interval) <= set(table.columns)
    assert float(table.loc["mu", "mean"]) == pytest.approx(draws.mean(), abs=0.01)


def test_psis_weights_are_normalized_per_observation() -> None:
    rng = np.random.default_rng(42)
    log_likelihood = rng.normal(-1.0, 0.5, size=(500, 6))
    log_weights, pareto_k = psis_log_weights(log_likelihood)
    assert log_weights.shape == (6, 500)
    assert pareto_k.shape == (6,)
    np.testing.assert_allclose(logsumexp(log_weights, axis=1), 0.0, atol=1e-12)
    assert np.all(np.isfinite(pareto_k))
    assert np.all(pareto_k < 0.7)


def test_short_chains_keep_raw_weights_and_report_infinite_k() -> None:
    """With fewer than five tail draws nothing is smoothed and k is inf."""
    rng = np.random.default_rng(7)
    log_likelihood = rng.normal(-1.0, 0.2, size=(20, 4))
    log_weights, pareto_k = psis_log_weights(log_likelihood)
    raw = -log_likelihood.T
    np.testing.assert_allclose(
        log_weights, raw - logsumexp(raw, axis=1, keepdims=True), rtol=1e-12
    )
    assert np.all(np.isinf(pareto_k))


def test_twenty_five_draws_reach_the_tail_fit_without_a_nan_shape() -> None:
    """25 draws give five tail draws: ArviZ runs, and k is never NaN."""
    rng = np.random.default_rng(8)
    log_weights, pareto_k = psis_log_weights(rng.normal(-1.0, 0.2, size=(25, 3)))
    np.testing.assert_allclose(logsumexp(log_weights, axis=1), 0.0, atol=1e-12)
    assert not np.any(np.isnan(pareto_k))


def test_psis_rejects_a_non_matrix_log_likelihood() -> None:
    with pytest.raises(ValueError, match="n_samples, n_observations"):
        psis_log_weights(np.zeros(10))


@pytest.mark.parametrize(
    "plot",
    [arviz_compat.plot_trace, arviz_compat.plot_posterior, arviz_compat.plot_forest],
)
def test_each_plot_draws_one_figure(plot) -> None:
    rng = np.random.default_rng(1)
    data = from_posterior_draws(
        {"mu": rng.normal(size=(2, 60)), "tau": rng.gamma(2.0, size=(2, 60))}
    )
    plt.close("all")
    plot(data, var_names=["mu"])
    assert len(plt.get_fignums()) == 1
    plt.close("all")


def test_trace_plot_pairs_a_density_panel_with_each_trace_panel() -> None:
    """Both ArviZ majors draw one density and one trace axis per parameter."""
    rng = np.random.default_rng(5)
    data = from_posterior_draws(
        {"mu": rng.normal(size=(2, 60)), "tau": rng.gamma(2.0, size=(2, 60))}
    )
    plt.close("all")
    arviz_compat.plot_trace(data)
    assert len(plt.gcf().axes) == 4
    plt.close("all")


def test_posterior_analysis_reads_a_pooled_vector_parameter_as_one_chain() -> None:
    """A pooled (n_draws, k) array is one chain of n_draws, never n_draws chains."""
    rng = np.random.default_rng(2)
    beta = rng.normal(size=(120, 3))
    posterior = PosteriorAnalysis(SpatialGP(kernel="rbf"), {"beta": beta}, None, "mcmc")
    sizes = dict(posterior.arviz_data.posterior["beta"].sizes)
    assert (sizes["chain"], sizes["draw"]) == (1, 120)
    summary = posterior.summary()
    assert list(summary.index) == ["beta[0]", "beta[1]", "beta[2]"]
    np.testing.assert_allclose(
        summary["mean"].to_numpy(dtype=float), beta.mean(axis=0), atol=0.05
    )


def test_posterior_analysis_splits_declared_chains_for_vector_parameters() -> None:
    draws = np.arange(4 * 10 * 2, dtype=float).reshape(40, 2)
    posterior = PosteriorAnalysis(
        SpatialGP(kernel="rbf"), {"beta": draws}, None, "mcmc", n_chains=4
    )
    values = posterior.arviz_data.posterior["beta"].values
    assert values.shape == (4, 10, 2)
    np.testing.assert_array_equal(values[3], draws[30:])


def test_posterior_analysis_accepts_a_native_container_and_dataset_data() -> None:
    rng = np.random.default_rng(3)
    native = from_posterior_draws({"mu": rng.normal(size=(2, 30))})
    observed = xr.Dataset({"y": ("obs", np.array([0.5, 1.5]))})
    posterior = PosteriorAnalysis(SpatialGP(kernel="rbf"), native, observed, "mcmc")
    assert posterior.arviz_data is native
    built = PosteriorAnalysis(
        SpatialGP(kernel="rbf"), {"mu": rng.normal(size=30)}, observed, "mcmc"
    )
    np.testing.assert_array_equal(
        built.arviz_data.observed_data["y"].values, [0.5, 1.5]
    )


@pytest.mark.parametrize("method", ["plot_trace", "plot_posterior", "plot_forest"])
def test_posterior_analysis_plots_through_installed_arviz(method: str) -> None:
    rng = np.random.default_rng(4)
    posterior = PosteriorAnalysis(
        SpatialGP(kernel="rbf"),
        {"lengthscale": rng.gamma(2.0, size=80), "noise": rng.gamma(1.0, size=80)},
        None,
        "mcmc",
        n_chains=2,
    )
    plt.close("all")
    getattr(posterior, method)(["lengthscale"])
    assert len(plt.get_fignums()) == 1
    plt.close("all")
