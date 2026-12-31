"""Regression tests for demand-system estimation (AIDS / SUR) and the
spatial econometrics fixes (real SAC estimation, standardized Getis-Ord G*).
"""

from itertools import permutations
from math import erfc, sqrt

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point, box
from scipy.stats import multivariate_normal

from geo_infer_econ.core.econometrics_engine import (
    SpatialEconometricsEngine,
    SpatialWeightsConfig,
)
from geo_infer_econ.microeconomics.consumer_theory import DemandFunctions


def _demand_frame(n: int = 200, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    p1 = np.exp(rng.normal(1.0, 0.3, n))
    p2 = np.exp(rng.normal(1.0, 0.3, n))
    income = np.exp(rng.normal(5.0, 0.3, n))
    q1 = 2.0 * income / p1 + rng.normal(0.0, 0.1, n)
    q2 = 1.5 * income / p2 + 0.5 * p1 / p2 + rng.normal(size=n)
    return pd.DataFrame(
        {
            "quantity_good_1": q1,
            "quantity_good_2": q2,
            "price_good_1": p1,
            "price_good_2": p2,
            "income": income,
        }
    )


class TestAidsEstimation:
    """AIDS demand-system estimation returns real parameters."""

    def test_aids_returns_nonempty_parameters(self) -> None:
        df = _demand_frame()
        result = DemandFunctions().estimate_demand_system(df, method="aids")
        assert result["method"] == "AIDS"
        assert result["goods"] == ["good_1", "good_2"]
        for good in result["goods"]:
            params = result["parameters"][good]
            assert np.isfinite(params["alpha"])
            assert len(params["gamma"]) == 2
            assert 0.0 < params["mean_budget_share"] < 1.0
            assert np.isfinite(result["elasticities"][good]["expenditure"])
            assert result["diagnostics"][good]["r_squared"] > 0.0

    def test_aids_expenditure_elasticity_near_one_for_hicksian_goods(self) -> None:
        """q = income/p implies unit expenditure elasticity."""
        df = _demand_frame()
        result = DemandFunctions().estimate_demand_system(df, method="aids")
        assert result["elasticities"]["good_1"]["expenditure"] == pytest.approx(
            1.0, abs=0.05
        )

    def test_aids_rejects_zero_total_expenditure(self) -> None:
        df = _demand_frame(20)
        df.loc[df.index[0], ["quantity_good_1", "quantity_good_2"]] = 0.0
        with pytest.raises(ValueError, match="positive"):
            DemandFunctions().estimate_demand_system(df, method="aids")

    def test_aids_insufficient_data(self) -> None:
        df = pd.DataFrame({"income": [1.0, 2.0], "price_good_1": [1.0, 1.0]})
        result = DemandFunctions().estimate_demand_system(df, method="aids")
        assert result["status"] == "insufficient_data"


class TestSurEstimation:
    """Zellner two-step SUR estimation."""

    def test_sur_recovers_coefficients(self) -> None:
        df = _demand_frame()
        result = DemandFunctions().estimate_demand_system(df, method="sur")
        assert result["method"] == "SUR"
        assert set(result["system_results"]) == {"good_1", "good_2"}
        # DGP q1 = 2*income/p1: linear projection on income is positive
        assert 1.0 < result["system_results"]["good_1"]["coefficients"][0] < 3.0
        assert result["system_results"]["good_1"]["r_squared"] > 0.5

    def test_sur_insufficient_goods(self) -> None:
        df = pd.DataFrame(
            {"quantity_good_1": [1.0], "price_good_1": [1.0], "income": [1.0]}
        )
        result = DemandFunctions().estimate_demand_system(df, method="sur")
        assert result["status"] == "insufficient_goods"

    def test_sur_uses_own_price_regressor(self) -> None:
        """Each equation is estimated on its own price (SUR-informative)."""
        df = _demand_frame()
        result = DemandFunctions().estimate_demand_system(df, method="sur")
        # Own-price coefficient is negative for both goods (q ~ income/price)
        assert result["system_results"]["good_1"]["coefficients"][1] < 0
        assert result["system_results"]["good_2"]["coefficients"][1] < 0


def _contiguity_weights(n: int) -> np.ndarray:
    W = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if abs(i - j) == 1:
                W[i, j] = 1.0
    return W / W.sum(axis=1, keepdims=True)


class TestSacModel:
    """SAC estimation combines spatial lag and spatial error processes."""

    def _sac_dgp(self, n: int = 30, seed: int = 42):
        rng = np.random.default_rng(seed)
        W = _contiguity_weights(n)
        X = np.column_stack([np.ones(n), rng.normal(size=n)])
        rho, _lam, beta = 0.5, 0.4, np.array([1.0, 2.0])
        u = np.linalg.solve(np.eye(n) - 0.4 * W, rng.normal(size=n))
        y = np.linalg.solve(np.eye(n) - rho * W, X @ beta) + u
        return X, y, W, rho

    def test_sac_returns_rho_and_lambda(self) -> None:
        X, y, W, _ = self._sac_dgp()
        engine = SpatialEconometricsEngine({})
        engine.fit(X, y, W, model_type="sac")
        assert engine.model_type == "sac"
        assert len(engine.coefficients_) == 4  # rho, beta1, beta2, lambda
        assert 0.0 < engine.coefficients_[0] < 1.0

    def test_sac_diagnostics_include_both_parameters(self) -> None:
        X, y, W, _ = self._sac_dgp()
        engine = SpatialEconometricsEngine({})
        results = engine._fit_sac_model(y, X, W)
        assert abs(results.spatial_diagnostics["spatial_lambda"]) < 1.0
        assert "covariance" in results.convergence_info

    def test_sac_prediction_matches_reduced_form(self) -> None:
        X, y, W, _ = self._sac_dgp()
        engine = SpatialEconometricsEngine({})
        engine.fit(X, y, W, model_type="sac")
        pred = engine.predict(X, W)
        expected = np.linalg.solve(
            np.eye(len(X)) - engine.coefficients_[0] * W, X @ engine.coefficients_[1:-1]
        )
        assert np.allclose(pred, expected)

    @pytest.mark.parametrize("model_type", ["sar", "sem", "sdm", "sac"])
    def test_prediction_and_score_use_fitted_weights(self, model_type: str) -> None:
        X, y, W, _ = self._sac_dgp()
        features = X[:, 1:]  # Exercise automatic intercept insertion.
        engine = SpatialEconometricsEngine().fit(features, y, W, model_type)
        coef = engine.coefficients_
        if model_type == "sem":
            expected = X @ coef[:-1]
        else:
            design = np.column_stack([X, W @ X]) if model_type == "sdm" else X
            beta = coef[1:-1] if model_type == "sac" else coef[1:]
            expected = np.linalg.solve(np.eye(len(y)) - coef[0] * W, design @ beta)
        np.testing.assert_allclose(engine.predict(features, W), expected)
        np.testing.assert_allclose(engine.fitted_values, expected)
        if model_type == "sdm":
            # The row-standardized lag of the intercept contributes no rank.
            assert len(coef) == 1 + 2 * X.shape[1]
            assert engine.results_.aic == pytest.approx(
                2 * 5 - 2 * engine.results_.log_likelihood
            )
            # Neither intercept is separately estimable. Their sum and
            # both slopes are, so prediction still has a unique value.
            assert engine.results_.convergence_info["estimable_coefficients"] == [
                True,
                False,
                True,
                False,
                True,
            ]
            for field in ("standard_errors", "t_statistics", "p_values"):
                values = getattr(engine.results_, field)
                assert np.isnan(values[[0, 1, 3]]).all()
                assert np.isfinite(values[[2, 4]]).all()
        W.fill(0)  # Caller mutation must not invalidate the fitted model.
        np.testing.assert_allclose(engine.predict(features), expected)
        r_squared = 1 - np.sum((y - expected) ** 2) / np.sum((y - y.mean()) ** 2)
        assert engine.score(features, y) == pytest.approx(r_squared)

    def test_predictions_on_new_rows_require_matching_weights(self) -> None:
        X, y, W, _ = self._sac_dgp()
        engine = SpatialEconometricsEngine().fit(X, y, W, "sac")
        with pytest.raises(ValueError, match="weights"):
            engine.predict(X[:5])
        prediction = engine.predict(X[:5], np.zeros((5, 5)))
        np.testing.assert_allclose(prediction, X[:5] @ engine.coefficients_[1:-1])

    def test_sdm_new_graph_uses_new_lag_and_spatial_solve(self) -> None:
        X, y, W, _ = self._sac_dgp()
        engine = SpatialEconometricsEngine().fit(X[:, 1:], y, W, "sdm")
        with pytest.raises(ValueError, match="weights"):
            engine.predict(X[:6])
        new_W = np.roll(np.eye(6), 1, axis=1)
        rho, b0, b1, c0, c1 = engine.coefficients_
        x = X[:6, 1]
        pred = engine.predict(x[:, None], new_W)
        np.testing.assert_allclose(
            pred - rho * (new_W @ pred), b0 + c0 + b1 * x + c1 * (new_W @ x)
        )
        # The lag of the intercept was constant at fit. An isolated site
        # would make the mean depend on the arbitrary split of b0 and c0.
        new_W[0] = 0
        with pytest.raises(ValueError, match="non-estimable"):
            engine.predict(x[:, None], new_W)
        np.testing.assert_allclose(engine.predict(X), engine.fitted_values)

    def test_hotspot_produces_positive_z(self) -> None:
        n = 25
        engine = SpatialEconometricsEngine({})
        residuals = np.concatenate([np.full(5, 3.0), np.full(20, -0.5)])
        z = engine.spatial_diagnostics(residuals, np.eye(n))["getis_ord_g_star_z"]
        assert z > 1.5

    def test_zero_residuals_give_zero_z(self) -> None:
        engine = SpatialEconometricsEngine({})
        z = engine.spatial_diagnostics(np.zeros(10), np.eye(10))["getis_ord_g_star_z"]
        assert z == 0.0

    def test_white_noise_gives_moderate_z(self) -> None:
        rng = np.random.default_rng(1)
        engine = SpatialEconometricsEngine({})
        W = _contiguity_weights(25)
        z = engine.spatial_diagnostics(rng.normal(size=25), W)["getis_ord_g_star_z"]
        assert 0.0 < z < 6.0

    def test_result_contains_documented_keys(self) -> None:
        engine = SpatialEconometricsEngine({})
        result = engine.spatial_diagnostics(
            np.random.default_rng(0).normal(size=20), np.eye(20)
        )
        for key in (
            "morans_i",
            "expected_morans_i",
            "z_morans",
            "p_value_morans",
            "significant_autocorr",
            "geary_c",
            "getis_ord_g_star_z",
        ):
            assert key in result


class TestSpatialCovarianceDocumentation:
    """SAR/SEM results document their simplified covariance."""

    def test_sar_convergence_info_documents_covariance(self) -> None:
        n = 20
        rng = np.random.default_rng(0)
        W = _contiguity_weights(n)
        X = np.column_stack([np.ones(n), rng.normal(size=n)])
        y = (
            np.linalg.solve(np.eye(n) - 0.5 * W, X @ np.array([1.0, 2.0]))
            + rng.normal(size=n) * 0.1
        )
        engine = SpatialEconometricsEngine({})
        results = engine._fit_sar_model(y, X, W)
        assert "covariance" in results.convergence_info
        assert "ignores spatial dependence" in results.convergence_info["covariance"]

    def test_sem_convergence_info_documents_covariance(self) -> None:
        n = 20
        rng = np.random.default_rng(0)
        W = _contiguity_weights(n)
        X = np.column_stack([np.ones(n), rng.normal(size=n)])
        y = X @ np.array([1.0, 2.0]) + rng.normal(size=n) * 0.1
        engine = SpatialEconometricsEngine({})
        results = engine._fit_sem_model(y, X, W)
        assert "covariance" in results.convergence_info
        assert "ignores spatial dependence" in results.convergence_info["covariance"]


@pytest.mark.parametrize("lam", [-0.65, 0.6])
@pytest.mark.parametrize("transpose", [False, True])
@pytest.mark.parametrize("repeat", [1, 3])
def test_sem_exact_mle_on_asymmetric_three_site_blocks(
    lam: float, transpose: bool, repeat: int
) -> None:
    # Each block has determinant det(I - lambda W) = 1 - lambda^2.
    # Opposite innovations cancel against the repeated design. Across blocks
    # their second moment is I/3, so the exact population optimum is attained.
    # Exercise both small and larger dense factorization paths.
    W = np.kron(np.eye(6 * repeat), _contiguity_weights(3))
    if transpose:
        # Column-standardized weights still have spectral radius one,
        # even though the largest absolute row sum is two.
        W = W.T
    n = len(W)
    X = np.column_stack([np.ones(n), np.tile(np.arange(9) - 4, 2 * repeat)])
    beta = np.array([1.5, -0.75])
    innovations = np.tile(np.vstack([np.eye(3), -np.eye(3)]).ravel(), repeat)
    y = X @ beta + np.linalg.solve(np.eye(n) - lam * W, innovations)

    result = SpatialEconometricsEngine().fit(X, y, W, "sem").results_
    assert result.convergence_info["success"]
    assert result.convergence_info["spatial_parameter_bounds"] == (-0.999, 0.999)
    np.testing.assert_allclose(result.coefficients, [*beta, lam], atol=1e-6)
    ll = 6 * repeat * np.log(1 - lam**2) - n / 2 * (np.log(2 * np.pi / 3) + 1)
    assert result.log_likelihood == pytest.approx(ll, abs=1e-9)
    assert result.aic == pytest.approx(2 * 4 - 2 * ll)
    assert result.bic == pytest.approx(np.log(n) * 4 - 2 * ll)


def test_sem_compares_both_modes_of_the_paired_site_profile() -> None:
    W = np.kron(np.eye(3), [[0.0, 1.0], [1.0, 0.0]])
    x = np.array([3, 1, -1, -3, 0, 0])
    y = np.array([23, 21, -19, -17, -4, -4])
    result = SpatialEconometricsEngine().fit(x[:, None], y, W, "sem").results_

    # Pair means and differences scale by 1-lambda and 1+lambda. Writing
    # t = (1-lambda)/(1+lambda), RSS/(4*(1-lambda**2)) reduces to f(t)
    # below. Its stationary points solve this cubic in t**2. f diverges
    # at zero and infinity, so comparing the roots selects the global fit.
    t = np.sqrt(np.roots([192, -1520, 404, -1]))
    f = 12 * t + 1 / t + 400 * t / (4 * t**2 + 1)
    best = t[np.argmin(f)]
    lam = (1 - best) / (1 + best)
    slope = 40 * best**2 / (4 * best**2 + 1)
    assert lam > 0.9  # A single bounded search instead picks lambda < 0.
    np.testing.assert_allclose(result.coefficients, [0, slope, lam], atol=1e-6)
    ll = -3 * (np.log(4 * np.pi * f.min() / 3) + 1)
    assert result.log_likelihood == pytest.approx(ll, abs=1e-9)


def test_sem_reports_distinct_tied_maxima_and_uses_ols() -> None:
    # For q = lambda**2, RSS / (1 - q) = (14 - 4*q + 14*q**2) / (1 - q**2).
    # This has equal minima at lambda = ±(2 - sqrt(3)), with slopes 1
    # and 3 respectively. The intervening likelihood minimum is at zero.
    W = np.kron(np.eye(3), [[0.0, 1.0], [1.0, 0.0]])
    x = np.array([1, 0, -1, 0, 0, 0])[:, None]
    y = np.array([3, 2, -1, -2, -2, 0])
    with pytest.warns(UserWarning, match="SEM using OLS: .*tied profile maxima"):
        fit = SpatialEconometricsEngine().fit(x, y, W, "sem")
    result = fit.results_
    assert not result.convergence_info["success"]
    assert "tied profile maxima" in result.convergence_info["message"]
    assert result.convergence_info["estimable_coefficients"] == [True, True, False]
    assert result.log_likelihood is None
    assert np.isnan(result.aic) and np.isnan(result.bic)
    np.testing.assert_allclose(result.coefficients, [0, 2, 0], atol=1e-12)
    np.testing.assert_allclose(fit.predict(x), 2 * x[:, 0], atol=1e-12)


def test_sem_nearby_bound_and_stationary_point_are_one_maximum() -> None:
    # For pair means ±(1 + lam) and differences 2*(1 - lam), the unique
    # optimum is lam. The bound is indistinguishable in likelihood alone.
    lam = 0.999 - 1e-10
    W = np.kron(np.eye(2), [[0.0, 1.0], [1.0, 0.0]])
    y = np.array([2.0, 2 * lam, -2 * lam, -2.0])
    result = SpatialEconometricsEngine().fit(np.ones((4, 1)), y, W, "sem").results_
    assert result.convergence_info["success"]
    assert result.coefficients[-1] == pytest.approx(lam, abs=2e-10)
    assert np.isfinite(result.log_likelihood)


@pytest.mark.parametrize("reflect", [False, True])
def test_sem_resolves_two_maxima_near_one_boundary(reflect: bool) -> None:
    x = np.array([1001, 999, -999, -1001, 0, 0])
    y = np.array([2779, 2777, -1623, -1621, -1156, -1156])
    if reflect:
        # Changing signs on alternate rows interchanges the pair sums
        # and differences. Stack their negatives to keep the intercept
        # orthogonal, reflecting the entire profile to the lower bound.
        signs = np.tile([1, -1], 3)
        x = np.r_[x * signs, -x * signs]
        y = np.r_[y * signs, -y * signs]
    W = np.kron(np.eye(len(x) // 2), [[0.0, 1.0], [1.0, 0.0]])
    result = SpatialEconometricsEngine().fit(x[:, None], y, W, "sem").results_

    # Let u = 1000(1-lambda)/(1+lambda). For the original six sites,
    # RSS/(4000*(1-lambda**2)) = a*u + 1/u + b*u/(1+u**2).
    # Setting its derivative to zero gives this cubic in u**2. Both
    # minima used to fall in a single local-search bracket.
    a, b = 1.002252, 4.84
    u = np.sqrt(np.roots([a, 2 * a - 1 - b, a - 2 + b, -1]))
    lam = (1000 - u) / (1000 + u)
    assert np.all((0.996 < lam) & (lam < 0.999))
    objective = a * u + 1 / u + b * u / (1 + u**2)
    ll = -len(x) / 2 * (np.log(4000 * np.pi * objective / 3) + 1)
    best = np.argmax(ll)
    slope = 2.2 * u[best] ** 2 / (1 + u[best] ** 2)
    expected = -lam[best] if reflect else lam[best]
    assert lam[best] == pytest.approx(0.998719743918, abs=1e-11)
    assert result.convergence_info["success"]
    np.testing.assert_allclose(result.coefficients, [0, slope, expected], atol=1e-6)
    assert result.coefficients[-1] == pytest.approx(expected, abs=1e-9)
    assert result.log_likelihood == pytest.approx(ll[best], abs=1e-9)
    assert result.aic == pytest.approx(8 - 2 * ll[best], abs=1e-8)
    assert result.bic == pytest.approx(4 * np.log(len(x)) - 2 * ll[best], abs=1e-8)


@pytest.mark.parametrize("model_type", ["sem", "sar", "sdm"])
@pytest.mark.parametrize("weight_scale", [1.0, 2.0])
def test_spatial_profile_agrees_with_dense_gaussian_gls(
    model_type: str, weight_scale: float
) -> None:
    # Independent reference on the original response scale. Profile a
    # multivariate normal with covariance sigma2 A^-1 A^-T by dense GLS.
    rng = np.random.default_rng(217)
    n = 11
    W = 0.7 * np.roll(np.eye(n), 1, axis=1) + 0.3 * np.roll(np.eye(n), 3, axis=1)
    X = np.column_stack([np.ones(n), rng.normal(size=n)])
    y = np.linalg.solve(np.eye(n) - 0.45 * W, X @ [1.1, -0.6] + rng.normal(size=n))
    engine = SpatialEconometricsEngine().fit(X, y, weight_scale * W, model_type)
    result = engine.results_
    # Compare in the original graph's coordinates. Doubling weights must
    # halve the fitted parameter and bounds without changing the density.
    parameter = weight_scale * result.coefficients[-1 if model_type == "sem" else 0]
    assert result.convergence_info["spatial_parameter_bounds"] == pytest.approx(
        (-0.999 / weight_scale, 0.999 / weight_scale)
    )
    np.testing.assert_allclose(engine.weights_, weight_scale * W)
    # Remove the redundant lagged intercept for this independent fit.
    design = np.column_stack([X, W @ X[:, 1]]) if model_type == "sdm" else X

    def reference(theta: float) -> tuple[float, np.ndarray]:
        inverse = np.linalg.inv(np.eye(n) - theta * W)
        cov = inverse @ inverse.T
        regressors = design if model_type == "sem" else inverse @ design
        weighted = np.linalg.solve(cov, regressors)
        beta = np.linalg.solve(regressors.T @ weighted, weighted.T @ y)
        mean = regressors @ beta
        error = y - mean
        variance = error @ np.linalg.solve(cov, error) / n
        return multivariate_normal.logpdf(y, mean, variance * cov), mean

    ll, mean = reference(parameter)
    assert result.convergence_info["success"]
    assert result.log_likelihood == pytest.approx(ll, abs=1e-9)
    np.testing.assert_allclose(engine.predict(X), mean, atol=1e-9)
    # SDM attains the lower constraint for these data. Only compare
    # feasible points, including the one-sided neighborhood at a bound.
    if model_type == "sdm":
        assert parameter == pytest.approx(-0.999, abs=1e-9)
    nearby = np.clip(parameter + np.array([-1e-4, 1e-4]), -0.999, 0.999)
    for candidate in np.r_[np.linspace(-0.999, 0.999, 81), nearby]:
        assert ll >= reference(candidate)[0] - 1e-9


@pytest.mark.parametrize("model_type", ["sem", "sar", "sdm"])
@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_singular_triangle_limit_is_not_a_finite_profile_fit(
    model_type: str, sign: float
) -> None:
    # Wy = 2*sign*y. At t = sign*parameter, the determinant is
    # (1-2t)^2 (1+t)^4 but the variance term contributes (1-2t)^-6.
    W = sign * np.kron(np.eye(2), np.ones((3, 3)) - np.eye(3))
    y = np.array([1, 1, 1, -1, -1, -1])
    X = np.ones((6, 1))
    with pytest.warns(UserWarning, match="No finite profile maximum"):
        model = SpatialEconometricsEngine().fit(X, y, W, model_type)
    result = model.results_
    assert not result.convergence_info["success"]
    assert result.convergence_info["spatial_parameter_bounds"] == (-0.4995, 0.4995)
    assert result.coefficients[-1 if model_type == "sem" else 0] == 0.0
    assert result.log_likelihood is None
    assert np.isnan(result.aic) and np.isnan(result.bic)
    np.testing.assert_allclose(model.predict(X), 0.0, atol=1e-12)


def test_empty_sdm_graph_exposes_only_estimable_ols_inference() -> None:
    x = np.arange(7.0)
    X = np.column_stack([np.ones(7), x])
    y = np.array([1, 3, 6, 8, 7, 11, 12])
    with pytest.warns(UserWarning, match="SDM.*unidentified"):
        engine = SpatialEconometricsEngine().fit(X, y, np.zeros((7, 7)), "sdm")
    result = engine.results_
    assert not result.convergence_info["success"]
    assert result.convergence_info["estimable_coefficients"] == [
        False,
        True,
        True,
        False,
        False,
    ]
    assert result.log_likelihood is None
    assert np.isnan(result.aic) and np.isnan(result.bic)
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    np.testing.assert_allclose(engine.predict(X), X @ beta)
    variance = np.sum((y - X @ beta) ** 2) / (len(y) - 2)
    np.testing.assert_allclose(
        result.standard_errors[1:3], np.sqrt(variance * np.diag(np.linalg.inv(X.T @ X)))
    )
    for estimates in (result.standard_errors, result.t_statistics, result.p_values):
        assert np.isnan(estimates[[0, 3, 4]]).all()
        assert np.isfinite(estimates[[1, 2]]).all()


@pytest.mark.parametrize("kind", ["sar", "sem", "sac"])
def test_scalar_identity_fallback_marks_spatial_parameters_unavailable(
    kind: str,
) -> None:
    X = np.column_stack([np.ones(6), np.arange(6)])
    y = np.array([1, 3, 6, 8, 7, 11])
    with pytest.warns(UserWarning, match="unidentified"):
        fit = SpatialEconometricsEngine().fit(X, y, np.eye(6), kind)
    result = fit.results_
    spatial = {"sar": [0], "sem": [-1], "sac": [0, -1]}[kind]
    assert not result.convergence_info["success"]
    assert result.log_likelihood is None
    np.testing.assert_array_equal(result.coefficients[spatial], 0.0)
    for field in (result.standard_errors, result.t_statistics, result.p_values):
        assert field.shape == result.coefficients.shape
        assert np.isnan(field[spatial]).all()
    np.testing.assert_allclose(fit.predict(X), X @ np.linalg.lstsq(X, y, rcond=None)[0])


def test_sem_duplicate_effects_use_rank_and_reject_nonestimable_means() -> None:
    x = np.arange(9.0) - 4
    X = np.column_stack([np.ones(9), x, 2 * x])
    y = x + np.array([1, -1, 0, 1, 0, 1, -1, 0, 1])
    fit = SpatialEconometricsEngine().fit(X, y, _contiguity_weights(9), "sem")
    result = fit.results_
    assert result.convergence_info["design_rank"] == 2
    assert result.aic == pytest.approx(8 - 2 * result.log_likelihood)
    assert np.isfinite(result.standard_errors[0])
    assert np.isnan(result.standard_errors[1:]).all()
    np.testing.assert_allclose(fit.predict(X), result.fitted_values)
    with pytest.raises(ValueError, match="non-estimable"):
        fit.predict(np.array([[1.0, 0.0, 1.0]]))


@pytest.mark.parametrize("kind", ["sem", "sar"])
def test_exact_fit_cannot_yield_a_finite_gaussian_maximum(kind: str) -> None:
    X = np.column_stack([np.ones(6), np.arange(6)])
    y = X @ np.array([1, 3])
    with pytest.warns(UserWarning, match="No finite profile maximum"):
        fit = SpatialEconometricsEngine().fit(X, y, _contiguity_weights(6), kind)
    assert not fit.results_.convergence_info["success"]
    assert fit.results_.log_likelihood is None
    assert np.isnan(fit.results_.t_statistics).all()
    np.testing.assert_allclose(fit.predict(X), y, atol=1e-12)


def test_sem_unidentified_weights_use_ols_and_allow_new_rows() -> None:
    x = np.arange(7.0)[:, None]
    y = np.array([1, 3, 6, 8, 7, 11, 12])
    with pytest.warns(UserWarning, match="unidentified"):
        engine = SpatialEconometricsEngine().fit(x, y, np.zeros((7, 7)), "sem")
    assert not engine.results_.convergence_info["success"]
    assert engine.coefficients_[-1] == 0
    beta = np.linalg.lstsq(np.column_stack([np.ones(7), x]), y, rcond=None)[0]
    np.testing.assert_allclose(engine.predict(np.array([[1.0]])), [beta.sum()])


def test_rook_requires_shared_edge_queen_accepts_corner() -> None:
    gdf = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1), box(1, 1, 2, 2)])
    engine = SpatialEconometricsEngine()
    rook = engine.construct_spatial_weights(
        gdf, SpatialWeightsConfig("contiguity", {"type": "rook"}, "none")
    )
    queen = engine.construct_spatial_weights(
        gdf, SpatialWeightsConfig("contiguity", {"type": "queen"}, "none")
    )
    np.testing.assert_array_equal(rook, [[0, 1, 0], [1, 0, 1], [0, 1, 0]])
    np.testing.assert_array_equal(queen, np.ones((3, 3)) - np.eye(3))


def test_knn_preserves_directed_links_and_excludes_coincident_self() -> None:
    gdf = gpd.GeoDataFrame(geometry=[Point(x, 0) for x in (0, 0, 1, 3, 10)])
    W = SpatialEconometricsEngine().construct_spatial_weights(
        gdf, SpatialWeightsConfig("knn", {"k": 2})
    )
    expected = np.zeros_like(W)
    for i, neighbors in enumerate(([1, 2], [0, 2], [0, 1], [0, 2], [2, 3])):
        expected[i, neighbors] = 0.5
    np.testing.assert_array_equal(W, expected)


@pytest.mark.parametrize("start, stop", [(0, 65536), (-(2**31), 2**31 - 1)])
def test_gwr_integer_distances_preserve_the_kernel_and_uncertainty(
    start: int, stop: int
) -> None:
    # The square overflows int32 in the first case, the subtraction in
    # the second. At one bandwidth the other site has weight exp(-1).
    sites = np.array([[start, 0], [stop, 0]], dtype=np.int32)
    result = SpatialEconometricsEngine().geographically_weighted_regression(
        np.array([0.0, 2.0]), np.ones((2, 1)), sites, bandwidth=stop - start
    )
    w = np.exp(-1.0)
    mean = 2 * w / (1 + w)
    # The leverage-corrected residual variance is 2 at either site.
    se = np.sqrt(2 * (1 + w**2)) / (1 + w)
    np.testing.assert_allclose(result["local_coefficients"][:, 0], [mean, 2 - mean])
    np.testing.assert_allclose(result["local_standard_errors"][:, 0], [se, se])
    np.testing.assert_array_equal(result["coordinates"], sites)


@pytest.mark.parametrize(
    "origin, dtype", [(2**53, np.int64), (-(2**63), np.int64), (2**64 - 4, np.uint64)]
)
def test_gwr_translates_large_integer_origins_exactly(origin: int, dtype: type) -> None:
    fit = SpatialEconometricsEngine().geographically_weighted_regression
    sites = np.array([[origin + i] for i in range(4)], dtype=dtype)
    y = np.array([0.0, 1.0, 0.0, 1.0])
    X = np.ones((4, 1))
    reference = np.arange(4, dtype=float)[:, None]
    for bandwidth in (1.0, None):
        expected = fit(y, X, reference, bandwidth=bandwidth)
        actual = fit(y, X, sites, bandwidth=bandwidth)
        assert actual["bandwidth"] == pytest.approx(expected["bandwidth"])
        for key in ("local_coefficients", "local_standard_errors"):
            np.testing.assert_allclose(actual[key], expected[key])
        np.testing.assert_array_equal(actual["coordinates"], sites)


def test_gwr_refuses_inexact_integer_coordinate_span() -> None:
    sites = np.array([[-(2**63)], [2**63 - 1]], dtype=np.int64)
    with pytest.raises(ValueError, match="integer coordinate span"):
        SpatialEconometricsEngine().geographically_weighted_regression(
            np.array([0.0, 2.0]), np.ones((2, 1)), sites, bandwidth=1.0
        )


def test_gwr_integer_coordinates_in_bandwidth_selection() -> None:
    # For alternating responses the leave-one-out error decreases across
    # the ten bandwidths. Wrapped distances tie all scores at the first.
    sites = np.array([[0], [65536], [131072], [196608]], dtype=np.int32)
    result = SpatialEconometricsEngine().geographically_weighted_regression(
        np.array([0.0, 1.0, 0.0, 1.0]), np.ones((4, 1)), sites
    )
    assert result["bandwidth"] == pytest.approx(196608.0)


def test_gwr_uniform_weights_reproduce_ols_standard_errors() -> None:
    x = np.arange(7.0)
    X = np.column_stack([np.ones(len(x)), x])
    y = 2 + 0.5 * x + np.array([1, -1, 0, 1, -1, 0, 0])
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    sigma2 = np.sum((y - X @ beta) ** 2) / (len(x) - 2)
    expected = np.sqrt(sigma2 * np.diag(np.linalg.inv(X.T @ X)))
    result = SpatialEconometricsEngine().geographically_weighted_regression(
        y, X, np.zeros_like(X), bandwidth=1.0
    )
    np.testing.assert_allclose(
        result["local_standard_errors"], np.tile(expected, (len(x), 1))
    )


def test_gwr_zero_column_leaves_the_intercept_estimable() -> None:
    y = np.array([1.0, 3.0, -2.0, 6.0, 2.0])
    X = np.column_stack([np.ones(5), np.zeros(5)])
    fit = SpatialEconometricsEngine().geographically_weighted_regression(
        y, X, np.zeros_like(X)
    )
    np.testing.assert_allclose(fit["local_coefficients"][:, 0], y.mean())
    np.testing.assert_allclose(
        fit["local_standard_errors"][:, 0], y.std(ddof=1) / np.sqrt(len(y))
    )
    assert np.isnan(fit["local_coefficients"][:, 1]).all()
    assert np.isnan(fit["local_standard_errors"][:, 1]).all()
    np.testing.assert_allclose(fit["local_residuals"], y - y.mean(), atol=1e-12)


def test_gwr_rank_is_local_and_nonzero_aliased_effects_are_unavailable() -> None:
    # The first neighborhood has x == 1 and therefore only the sum of
    # intercept and slope is identified. The second has full rank.
    x = np.array([1, 1, 1, -1, 0, 1])
    y = np.array([1, 4, 7, 1, 3, 2])
    X = np.column_stack([np.ones(6), x])
    coords = np.column_stack([np.repeat([0.0, 100.0], 3), np.zeros(6)])
    fit = SpatialEconometricsEngine().geographically_weighted_regression(
        y, X, coords, bandwidth=1.0
    )
    for field in ("local_coefficients", "local_standard_errors"):
        assert np.isnan(fit[field][:3]).all()
        assert np.isfinite(fit[field][3:]).all()
    np.testing.assert_allclose(fit["local_residuals"][:3], [-3, 0, 3], atol=1e-12)


def test_gwr_saturated_fit_has_no_residual_variance_estimate() -> None:
    X = np.eye(2)
    fit = SpatialEconometricsEngine().geographically_weighted_regression(
        np.array([1.0, 3.0]), X, np.zeros_like(X), bandwidth=1.0
    )
    assert np.isfinite(fit["local_coefficients"]).all()
    assert np.isnan(fit["local_standard_errors"]).all()


def test_gwr_standard_errors_follow_local_noise_scale() -> None:
    x = np.arange(7.0)
    X = np.column_stack([np.ones(len(x)), x])
    coordinates = np.column_stack([x, np.zeros(len(x))])
    fit = SpatialEconometricsEngine().geographically_weighted_regression
    signal = 2 + 0.5 * x
    noisy = signal + np.array([1, -1, 0, 1, -1, 0, 0])
    exact = fit(signal, X, coordinates, bandwidth=2.0)
    base = fit(noisy, X, coordinates, bandwidth=2.0)
    scaled = fit(-3 * noisy, X, coordinates, bandwidth=2.0)
    np.testing.assert_allclose(exact["local_standard_errors"], 0, atol=1e-12)
    assert np.all(base["local_standard_errors"] > 0)
    np.testing.assert_allclose(
        scaled["local_standard_errors"], 3 * base["local_standard_errors"]
    )


def test_gwr_local_intercept_is_weighted_mean_with_its_standard_error() -> None:
    x = np.arange(6.0)
    y = np.array([1.0, 2.0, 4.0, -1.0, 2.0, 3.0])
    fit = SpatialEconometricsEngine().geographically_weighted_regression(
        y, np.ones((6, 1)), np.column_stack([x, np.zeros(6)]), bandwidth=2.5
    )
    for i in range(len(x)):
        weights = np.exp(-(((x - x[i]) / 2.5) ** 2))
        weights /= weights.sum()
        mean = weights @ y
        sigma2 = (weights @ (y - mean) ** 2) / (1 - weights @ weights)
        assert fit["local_coefficients"][i, 0] == pytest.approx(mean)
        assert fit["local_standard_errors"][i, 0] == pytest.approx(
            np.sqrt(sigma2 * (weights @ weights))
        )


def test_spatial_diagnostics_match_exact_permutation_moments() -> None:
    residuals = np.array([7.0, 3.0, 11.0, 6.0, 14.0])
    W = np.array(
        [
            [0, 0.75, 0.25, 0, 0],
            [0, 0, 0, 1, 0],
            [0, 1, 0, 0, 0],
            [1, 0, 0, 0, 0],
            [0, 0, 1, 0, 0],
        ],
        dtype=float,
    )
    n = len(W)
    z = residuals - residuals.mean()
    ss = z @ z
    edges = list(zip(*np.nonzero(W)))
    # Enumerate the randomization distribution independently of Cliff & Ord.
    null = np.array(
        [
            n * sum(W[i, j] * p[i] * p[j] for i, j in edges) / (W.sum() * ss)
            for p in permutations(z)
        ]
    )
    z_score = (null[0] - null.mean()) / null.std()
    weighted_diffs = sum(W[i, j] * (z[i] - z[j]) ** 2 for i, j in edges)
    geary = (n - 1) * weighted_diffs / (2 * W.sum() * ss)
    engine = SpatialEconometricsEngine()
    result = engine.spatial_diagnostics(residuals, W)
    assert result["morans_i"] == pytest.approx(null[0])
    assert result["expected_morans_i"] == pytest.approx(null.mean())
    assert result["z_morans"] == pytest.approx(z_score)
    assert result["p_value_morans"] == pytest.approx(erfc(abs(z_score) / sqrt(2)))
    assert result["geary_c"] == pytest.approx(geary)
    order = np.array([1, 4, 0, 3, 2])
    reordered = engine.spatial_diagnostics(
        residuals[order] + 100, W[np.ix_(order, order)]
    )
    assert reordered == pytest.approx(result)


@pytest.mark.parametrize("W", [np.eye(5), np.zeros((5, 5))])
def test_no_neighbors_cannot_signal_spatial_dependence(W: np.ndarray) -> None:
    result = SpatialEconometricsEngine().spatial_diagnostics(np.arange(5.0), W)
    assert result["geary_c"] == result["morans_i"] == 0
    assert result["z_morans"] == 0
    assert result["p_value_morans"] == 1
    assert not result["significant_autocorr"]


def test_constant_residuals_cannot_signal_spatial_dependence() -> None:
    result = SpatialEconometricsEngine().spatial_diagnostics(
        np.full(6, 0.1), _contiguity_weights(6)
    )
    assert result["geary_c"] == result["morans_i"] == 0
    assert result["z_morans"] == result["getis_ord_g_star_z"] == 0
    assert result["p_value_morans"] == 1
    assert not result["significant_autocorr"]


def test_connected_equal_values_signal_positive_autocorrelation() -> None:
    W = np.kron(np.eye(2), np.ones((3, 3)) - np.eye(3))
    residuals = np.repeat([-1.0, 1.0], 3)
    result = SpatialEconometricsEngine().spatial_diagnostics(residuals, W)
    assert result["morans_i"] == pytest.approx(1)
    assert result["geary_c"] == 0
    assert result["z_morans"] == pytest.approx(3)
    assert result["significant_autocorr"]
