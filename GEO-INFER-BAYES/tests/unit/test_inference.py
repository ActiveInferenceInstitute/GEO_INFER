"""
Unit tests for the BayesianInference engine in core/inference.py.

Tests verify that the inference engine correctly initialises backends,
routes to the right sampler, and that run() produces sample dictionaries.
"""

import numpy as np
import pytest
from typing import Any


from geo_infer_bayes.models.base import BayesianModel


class _SimpleModel(BayesianModel):
    """Minimal model for testing the inference engine."""

    def _setup_model(self, **kwargs) -> None:
        self.parameters = {
            "mu": {"prior": "normal", "hyperparams": {"mu": 0.0, "sigma": 1.0}},
        }

    def log_likelihood(self, theta: dict[str, Any], data: Any) -> float:
        obs = np.asarray(data)
        mu = theta["mu"]
        return float(-0.5 * np.sum((obs - mu) ** 2))

    def log_prior(self, theta: dict[str, Any]) -> float:
        mu = theta["mu"]
        return float(-0.5 * mu**2)

    def predict(self, X_new, posterior=None, samples=100, return_std=False):
        m = np.zeros(len(X_new))
        if return_std:
            return m, np.ones(len(X_new))
        return m

    def posterior_predictive(self, posterior, X=None, samples=100):
        n = 10 if X is None else len(X)
        return np.random.default_rng(0).standard_normal((samples, n))


class TestBayesianInferenceInit:
    def test_init_with_mcmc(self) -> None:
        from geo_infer_bayes.core.inference import BayesianInference

        model = _SimpleModel(name="test")
        bi = BayesianInference(model, method="mcmc")
        assert bi.method == "mcmc"
        assert bi.backend is not None

    def test_init_with_vi(self) -> None:
        from geo_infer_bayes.core.inference import BayesianInference

        model = _SimpleModel(name="test")
        bi = BayesianInference(model, method="vi")
        assert bi.method == "vi"

    def test_init_with_hmc(self) -> None:
        from geo_infer_bayes.core.inference import BayesianInference

        model = _SimpleModel(name="test")
        bi = BayesianInference(model, method="hmc")
        assert bi.method == "hmc"

    def test_init_with_smc(self) -> None:
        from geo_infer_bayes.core.inference import BayesianInference

        model = _SimpleModel(name="test")
        bi = BayesianInference(model, method="smc")
        assert bi.method == "smc"

    def test_init_with_abc(self) -> None:
        from geo_infer_bayes.core.inference import BayesianInference

        model = _SimpleModel(name="test")
        bi = BayesianInference(model, method="abc")
        assert bi.method == "abc"

    def test_invalid_method_raises(self) -> None:
        from geo_infer_bayes.core.inference import BayesianInference

        model = _SimpleModel(name="test")
        with pytest.raises(ValueError, match="Unsupported inference method"):
            BayesianInference(model, method="invalid")


class TestBayesianInferenceRun:
    def test_mcmc_run_produces_samples(self) -> None:
        from geo_infer_bayes.core.inference import BayesianInference

        model = _SimpleModel(name="test")
        bi = BayesianInference(
            model, method="mcmc", sampler_config={"n_chains": 1, "random_seed": 42}
        )
        data = np.array([1.0, 1.5, 2.0])
        posterior = bi.run(data, n_samples=50, n_warmup=20, progress_bar=False)
        assert hasattr(posterior, "samples")
        assert "mu" in posterior.samples

    def test_smc_run_produces_samples(self) -> None:
        from geo_infer_bayes.core.inference import BayesianInference

        model = _SimpleModel(name="test")
        bi = BayesianInference(
            model, method="smc", sampler_config={"n_particles": 50, "random_seed": 42}
        )
        data = np.array([1.0, 2.0, 3.0])
        posterior = bi.run(data, n_steps=10, progress_bar=False)
        assert hasattr(posterior, "samples")


class _IIDGaussian(_SimpleModel):
    """Scalar location model with a unit prior and unit observation noise."""

    def combine_prepared_data(self, previous, incoming):
        return np.concatenate((previous, incoming))

    def bind_training_data(self, data):
        self.bound = np.asarray(data).copy()


@pytest.mark.parametrize("direction", [-1, 1])
def test_sequential_mcmc_targets_both_batches(direction: int) -> None:
    from geo_infer_bayes.core.inference import BayesianInference

    model = _IIDGaussian(name="conjugate")
    engine = BayesianInference(
        model, method="mcmc", sampler_config={"n_chains": 2, "random_seed": 17}
    )
    first = np.full(16, 2.0 * direction)
    second = -first
    old = engine.run(first, n_samples=1000, n_warmup=500, progress_bar=False)
    updated = engine.update(second, old, n_samples=2000, progress_bar=False)
    joint = np.concatenate((first, second))
    np.testing.assert_array_equal(updated.data, joint)
    np.testing.assert_array_equal(updated.model.bound, joint)
    np.testing.assert_array_equal(old.model.bound, first)
    expected = joint.sum() / (1 + joint.size)
    np.testing.assert_allclose(updated.samples["mu"].mean(), expected, atol=0.025)
    np.testing.assert_allclose(updated.samples["mu"].var(), 1 / 33, atol=0.006)
    final = engine.update(np.array([1.0]), updated, n_samples=20, progress_bar=False)
    np.testing.assert_array_equal(final.data, np.r_[joint, 1.0])
    np.testing.assert_array_equal(updated.model.bound, joint)


@pytest.mark.parametrize("method", ["mcmc", "hmc"])
def test_chain_updates_require_owned_target_but_can_warm_start(method: str) -> None:
    from geo_infer_bayes.core.inference import BayesianInference

    engine = BayesianInference(
        _SimpleModel(name="plain"),
        method=method,
        sampler_config={"n_chains": 1, "random_seed": 0},
    )
    extra = {"use_nuts": False} if method == "hmc" else {}
    old = engine.run(
        np.array([-2.0]), n_samples=10, n_warmup=2, progress_bar=False, **extra
    )
    with pytest.raises(NotImplementedError, match="combine_prepared_data"):
        engine.update(np.array([2.0]), old, n_samples=10, progress_bar=False, **extra)
    new = engine.warm_start(
        np.array([2.0]), old, n_samples=10, progress_bar=False, **extra
    )
    np.testing.assert_array_equal(new.data, [2.0])
    np.testing.assert_array_equal(old.data, [-2.0])


def test_spatial_gp_update_preserves_the_original_predictive_state() -> None:
    from geo_infer_bayes.core.inference import BayesianInference
    from geo_infer_bayes.models.spatial_gp import SpatialGP

    engine = BayesianInference(
        SpatialGP(kernel="rbf"),
        method="mcmc",
        sampler_config={"n_chains": 1, "random_seed": 1},
    )
    x = np.linspace(-1.0, 1.0, 6)[:, None]
    y = x[:, 0] ** 2
    first = engine.run(
        {"X": x[:3], "y": y[:3]}, n_samples=12, n_warmup=4, progress_bar=False
    )
    pred = first.model.predict(x)
    with pytest.raises(ValueError, match="aligned"):
        engine.update({"X": x[3:], "y": y[4:]}, first, n_samples=12, progress_bar=False)
    after = engine.update(
        {"X": x[3:], "y": y[3:]}, first, n_samples=12, progress_bar=False
    )
    np.testing.assert_array_equal(first.model.X_train, x[:3])
    np.testing.assert_array_equal(after.model.X_train, x)
    np.testing.assert_array_equal(after.data["y"], y)
    np.testing.assert_array_equal(first.model.predict(x), pred)


def test_hmc_update_conditions_on_new_and_prior_observations() -> None:
    from geo_infer_bayes.core.inference import BayesianInference

    engine = BayesianInference(
        _IIDGaussian(name="conjugate"),
        method="hmc",
        sampler_config={
            "n_chains": 2,
            "random_seed": 17,
            "n_steps": 4,
            "step_size": 0.07,
            "adapt_step_size": False,
        },
    )
    first = np.full(16, -2.0)
    old = engine.run(
        first,
        n_samples=100,
        n_warmup=50,
        progress_bar=False,
        use_nuts=False,
        init_strategy="custom",
        custom_init=[{"mu": -0.25}, {"mu": 0.25}],
    )
    updated = engine.update(
        -first, old, n_samples=400, progress_bar=False, use_nuts=False
    )
    np.testing.assert_array_equal(updated.data, np.r_[first, -first])
    np.testing.assert_allclose(updated.samples["mu"].mean(), 0.0, atol=0.025)
    np.testing.assert_allclose(updated.samples["mu"].var(), 1 / 33, atol=0.007)
    with pytest.raises(ValueError, match="current model"):
        engine.update(first, old, n_samples=2, progress_bar=False)


def test_spatial_updates_reject_unmatched_fields_and_dimensions() -> None:
    from geo_infer_bayes.models.spatial_gp import SpatialGP

    gp = SpatialGP(kernel="rbf")
    batch = {"X": np.eye(2), "y": np.arange(2.0)}
    with pytest.raises(ValueError, match="feature dimensions"):
        gp.combine_prepared_data(batch, {"X": np.ones((2, 1)), "y": np.ones(2)})
    with pytest.raises(ValueError, match="exactly X and y"):
        gp.combine_prepared_data(batch, {**batch, "time": np.ones(2)})
