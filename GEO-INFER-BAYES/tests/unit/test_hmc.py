"""Regression tests for the Hamiltonian and NUTS samplers."""

from typing import Any

import numpy as np
import pytest

from geo_infer_bayes.core.hmc import HMC
from geo_infer_bayes.models.base import BayesianModel


class _GaussianHMCModel(BayesianModel):
    def _setup_model(self, **kwargs) -> None:
        self.parameters = {
            "mu": {"prior": "normal", "hyperparams": {"mu": 0.0, "sigma": 5.0}}
        }

    def log_likelihood(self, theta: dict[str, Any], data: Any) -> float:
        return float(-0.5 * np.sum((np.asarray(data) - theta["mu"]) ** 2))

    def log_prior(self, theta: dict[str, Any]) -> float:
        return float(-0.5 * (theta["mu"] / 5.0) ** 2)

    def predict(self, X_new, posterior=None, samples=100, return_std=False):
        values = np.zeros(len(X_new))
        return (values, np.ones(len(X_new))) if return_std else values

    def posterior_predictive(self, posterior, X=None, samples=100):
        return np.zeros((samples, 1))


class _VectorGaussianHMCModel(BayesianModel):
    """Vector-valued Gaussian model for HMC/NUTS layout regression tests."""

    def _setup_model(self, **kwargs) -> None:
        self.parameters = {
            "weights": {
                "prior": "normal",
                "hyperparams": {"mu": np.zeros(2), "sigma": np.ones(2)},
            }
        }

    def log_likelihood(self, theta: dict[str, Any], data: Any) -> float:
        weights = np.asarray(theta["weights"], dtype=float)
        observations = np.asarray(data, dtype=float)
        return float(-0.5 * np.sum((observations - weights) ** 2))

    def log_prior(self, theta: dict[str, Any]) -> float:
        weights = np.asarray(theta["weights"], dtype=float)
        return float(-0.5 * np.sum((weights / 5.0) ** 2))

    def predict(self, X_new, posterior=None, samples=100, return_std=False):
        values = np.zeros(len(X_new))
        return (values, np.ones(len(X_new))) if return_std else values

    def posterior_predictive(self, posterior, X=None, samples=100):
        return np.zeros((samples, 1))


def test_nuts_stopping_does_not_veto_earlier_draws() -> None:
    """A depth-five trajectory turns often on this narrow Gaussian."""
    sampler = HMC(
        _GaussianHMCModel(name="turn"),
        n_chains=2,
        random_seed=17,
        step_size=0.07,
        adapt_step_size=False,
        max_tree_depth=5,
    )
    samples = sampler.run(
        np.full(16, -2.0),
        n_samples=300,
        n_warmup=100,
        init_strategy="custom",
        custom_init=[{"mu": -0.25}, {"mu": 0.25}],
        use_nuts=True,
        progress_bar=False,
    )["mu"].reshape(2, 300)
    assert all(len(np.unique(chain)) > 50 for chain in samples)
    np.testing.assert_allclose(samples.mean(axis=1), -32 / 16.04, atol=0.1)
    np.testing.assert_allclose(samples.var(axis=1), 1 / 16.04, atol=0.025)
    assert np.all(sampler.sampling_u_turns > 0)
    assert np.all(sampler.sampling_divergences == 0)
    assert np.all(sampler.sampling_acceptance_rates > 0.95)
    np.testing.assert_allclose(
        sampler.sampling_move_rates,
        np.mean(np.diff(samples, axis=1) != 0, axis=1),
        atol=1 / samples.shape[1],
    )


def test_nuts_divergent_first_leaf_preserves_the_initial_state() -> None:
    sampler = HMC(
        _GaussianHMCModel(name="divergent"),
        n_chains=1,
        random_seed=11,
        step_size=100,
        adapt_step_size=False,
    )
    draws = sampler.run(
        np.array([0.0]),
        n_samples=4,
        n_warmup=0,
        init_strategy="custom",
        custom_init=[{"mu": 2.0}],
        progress_bar=False,
    )
    np.testing.assert_array_equal(draws["mu"], np.full(4, 2.0))
    assert sampler.sampling_move_rates[0] == 0
    assert sampler.sampling_divergences[0] == 4
    assert sampler.sampling_u_turns[0] == 0
    assert sampler.sampling_acceptance_rates[0] == 0


def test_nuts_outer_selection_uses_the_existing_tree_count() -> None:
    """A valid one-leaf extension replaces the singleton with probability one."""
    sampler = HMC(
        _GaussianHMCModel(name="one_leaf"),
        n_chains=1,
        random_seed=18,
        step_size=0.02,
        adapt_step_size=False,
        max_tree_depth=1,
    )
    result = sampler.run(
        np.array([0.0]),
        n_samples=40,
        n_warmup=0,
        init_strategy="custom",
        custom_init=[{"mu": 0.0}],
        progress_bar=False,
    )
    assert len(np.unique(result["mu"])) == 40
    assert sampler.sampling_move_rates[0] == 1


@pytest.mark.parametrize("n_steps", [1, 5])
@pytest.mark.parametrize("vector", [False, True], ids=["scalar", "vector"])
def test_fixed_hmc_matches_quadratic_flow_and_retraces(
    n_steps: int, vector: bool
) -> None:
    """The proposal includes the momentum flip, so two accepted moves undo each other."""
    model = _VectorGaussianHMCModel if vector else _GaussianHMCModel
    sampler = HMC(model(name="quadratic"), n_chains=1, random_seed=11)
    key = "weights" if vector else "mu"
    position = np.array([1.0, -0.75]) if vector else 1.0
    momentum = np.array([0.5, 0.25]) if vector else np.array([0.5])
    data = np.zeros(momentum.size)
    theta = {key: np.copy(position) if vector else position}
    logp, grad = sampler._compute_log_posterior_grad(theta, data)
    h = 0.2

    # One zero observation per coordinate and a N(0, 25) prior give
    # grad(log p) = -k*x. Power the analytic leapfrog map independently.
    k = 1.0 + 1.0 / 25.0
    diagonal = 1.0 - h**2 * k / 2.0
    step = np.array([[diagonal, h], [-h * k * (1.0 - h**2 * k / 4.0), diagonal]])
    initial = np.vstack((position, momentum))
    expected = np.linalg.matrix_power(step, n_steps) @ initial

    proposed, p, value, gradient, accepted = sampler._hmc_step(
        theta, momentum, logp, grad, h, n_steps, data
    )
    assert accepted
    assert np.shape(proposed[key]) == np.shape(position)
    np.testing.assert_array_equal(theta[key], position)
    np.testing.assert_array_equal(momentum, initial[1])
    # The sampler estimates the gradient by central differences.
    np.testing.assert_allclose(proposed[key], expected[0], rtol=0, atol=1e-9)
    np.testing.assert_allclose(p, -expected[1], rtol=0, atol=1e-9)
    np.testing.assert_allclose(gradient, -k * expected[0], rtol=0, atol=1e-9)
    assert value == pytest.approx(-0.5 * k * np.sum(expected[0] ** 2), abs=1e-9)

    restored, p_back, _, _, accepted_back = sampler._hmc_step(
        proposed, p, value, gradient, h, n_steps, data
    )
    assert accepted_back
    np.testing.assert_allclose(restored[key], position, rtol=0, atol=1e-9)
    np.testing.assert_allclose(p_back, momentum, rtol=0, atol=1e-9)


def test_fixed_hmc_rejection_preserves_initial_state() -> None:
    sampler = HMC(_GaussianHMCModel(name="rejection"), n_chains=1, random_seed=11)
    theta = {"mu": 1.0}
    data = np.zeros(1)
    momentum = np.array([0.5])
    logp, grad = sampler._compute_log_posterior_grad(theta, data)
    # A deliberately oversized step raises the Hamiltonian above this draw.
    result, p, value, gradient, accepted = sampler._hmc_step(
        theta, momentum, logp, grad, 3.0, 1, data
    )
    assert not accepted
    assert result == {"mu": 1.0}
    np.testing.assert_array_equal(p, [0.5])
    assert value == logp
    np.testing.assert_allclose(gradient, [-1.04], rtol=0, atol=1e-9)


def test_nuts_uses_dynamic_trajectory_and_returns_finite_samples() -> None:
    sampler = HMC(
        _GaussianHMCModel(name="test"),
        n_chains=1,
        step_size=0.05,
        max_tree_depth=4,
        random_seed=11,
    )
    samples = sampler.run(
        np.array([2.0, 2.5, 3.0]),
        n_samples=20,
        n_warmup=10,
        use_nuts=True,
        progress_bar=False,
    )

    assert samples["mu"].shape == (20,)
    assert np.all(np.isfinite(samples["mu"]))


def test_hmc_seed_does_not_mutate_global_rng() -> None:
    np.random.seed(123)
    before = np.random.random()
    HMC(_GaussianHMCModel(name="test"), random_seed=7)
    after = np.random.random()

    np.random.seed(123)
    np.testing.assert_allclose([before, after], np.random.random(2))


def test_nuts_restores_vector_parameter_shapes() -> None:
    sampler = HMC(
        _VectorGaussianHMCModel(name="vector"),
        n_chains=1,
        step_size=0.03,
        max_tree_depth=3,
        random_seed=12,
    )
    samples = sampler.run(
        np.array([1.0, -1.0]),
        n_samples=8,
        n_warmup=4,
        init_strategy="custom",
        custom_init=[{"weights": np.zeros(2)}],
        use_nuts=True,
        progress_bar=False,
    )

    assert samples["weights"].shape == (8, 2)
    assert np.all(np.isfinite(samples["weights"]))


def test_step_size_adaptation_converges_to_target_acceptance() -> None:
    """Windowed dual-averaging adaptation drives post-warmup acceptance
    toward ``target_accept`` on a 2D Gaussian, even from a badly oversized
    initial step size."""
    data = np.array([1.0, -1.0])
    sampler = HMC(
        _VectorGaussianHMCModel(name="adapt"),
        n_chains=2,
        step_size=1.0,
        target_accept=0.8,
        max_tree_depth=5,
        random_seed=21,
    )
    samples = sampler.run(
        data,
        n_samples=200,
        n_warmup=300,
        use_nuts=True,
        progress_bar=False,
    )

    assert samples["weights"].shape == (400, 2)
    assert np.all(np.isfinite(samples["weights"]))
    assert sampler.sampling_acceptance_rates is not None
    assert np.all(np.abs(sampler.sampling_acceptance_rates - 0.8) <= 0.15), (
        f"sampling acceptance {sampler.sampling_acceptance_rates} off target"
    )
