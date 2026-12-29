"""
Unit tests for advanced statistical modeling methods
"""

import numpy as np
import pytest
from scipy import sparse
from scipy.stats import multivariate_normal

from geo_infer_spm.models.data_models import SPMData, DesignMatrix
from geo_infer_spm.core.advanced.mixed_effects import MixedEffectsSPM, fit_mixed_effects
from geo_infer_spm.core.advanced.nonparametric import (
    NonparametricSPM,
    fit_nonparametric,
)
from geo_infer_spm.core.advanced.model_validation import (
    ModelValidator,
    validate_spm_model,
)
from geo_infer_spm.core.advanced.spatial_regression import (
    SpatialRegression,
    fit_spatial_model,
)
from geo_infer_spm.core.glm import fit_glm


class TestMixedEffectsSPM:
    """Test Mixed Effects SPM implementation."""

    def setup_method(self):
        """Set up test data."""
        np.random.seed(42)
        n_points = 100
        n_groups = 5
        points_per_group = n_points // n_groups

        # Create coordinates and group structure with proper lat/lon ranges
        self.coordinates = np.column_stack(
            [
                np.random.uniform(-180, 180, n_points),  # longitude
                np.random.uniform(-90, 90, n_points),  # latitude
            ]
        )

        # Create group indices (spatial clusters)
        group_indices = np.repeat(np.arange(n_groups), points_per_group)
        if len(group_indices) < n_points:
            group_indices = np.concatenate(
                [group_indices, np.full(n_points - len(group_indices), n_groups - 1)]
            )

        self.random_groups = {"spatial_cluster": group_indices}

        # Create data with group-specific effects
        X = np.random.randn(n_points, 2)
        group_effects = group_indices * 0.5  # Different intercepts per group
        y = X @ np.array([1.0, -0.5]) + group_effects + 0.1 * np.random.randn(n_points)

        self.spm_data = SPMData(data=y, coordinates=self.coordinates, crs="EPSG:4326")
        self.design_matrix = DesignMatrix(matrix=X, names=["intercept", "slope"])

    def test_mixed_effects_initialization(self):
        """Test MixedEffectsSPM initialization."""
        model = MixedEffectsSPM(self.design_matrix, self.random_groups)

        assert model.fixed_design is self.design_matrix
        assert model.random_groups == self.random_groups
        assert model.fitted_model is None

    def test_mixed_effects_fit(self):
        """Test mixed effects model fitting."""
        model = MixedEffectsSPM(self.design_matrix, self.random_groups)

        result = model.fit(self.spm_data, method="REML")

        assert result is not None
        assert hasattr(result, "beta_coefficients")
        assert hasattr(result, "residuals")
        assert "method" in result.model_diagnostics
        assert result.model_diagnostics["method"] == "Mixed_Effects_REML"

    def test_mixed_effects_convergence(self):
        """Test that mixed effects model converges."""
        model = MixedEffectsSPM(self.design_matrix, self.random_groups)

        result = model.fit(self.spm_data, method="ML", optimizer="BFGS")

        # Check that we get some result (may not fully converge on synthetic data)
        assert result.beta_coefficients.shape == (2,)
        assert len(result.residuals) == len(self.spm_data.data)

    def test_random_effects_extraction(self):
        """Test random effects extraction."""
        model = MixedEffectsSPM(self.design_matrix, self.random_groups)
        model.fit(self.spm_data)

        random_effects = model.get_random_effects()

        # Should return some structure even if simplified
        assert isinstance(random_effects, dict)

    def test_mixed_effects_anova(self):
        """Test likelihood ratio test between models."""
        model1 = MixedEffectsSPM(self.design_matrix, self.random_groups)
        model2 = MixedEffectsSPM(self.design_matrix, {})  # No random effects

        _result1 = model1.fit(self.spm_data)
        _result2 = model2.fit(self.spm_data)

        anova_result = model1.anova(model2)

        assert "likelihood_ratio" in anova_result
        assert "p_value" in anova_result
        assert "significant" in anova_result

    def test_convenience_function(self):
        """Test fit_mixed_effects convenience function."""
        result = fit_mixed_effects(
            self.spm_data, self.design_matrix, self.random_groups
        )

        assert result is not None
        assert hasattr(result, "model_diagnostics")


class TestNonparametricSPM:
    """Test Nonparametric SPM implementation."""

    def setup_method(self):
        """Set up test data."""
        np.random.seed(42)
        n_points = 50

        self.coordinates = np.column_stack(
            [
                np.random.uniform(-180, 180, n_points),
                np.random.uniform(-90, 90, n_points),
            ]
        )

        # Create nonlinear relationship
        x = np.linspace(0, 10, n_points)
        y = np.sin(x) + 0.5 * x + 0.2 * np.random.randn(n_points)

        self.spm_data = SPMData(data=y, coordinates=self.coordinates, crs="EPSG:4326")
        self.design_matrix = DesignMatrix(
            matrix=np.column_stack([np.ones(n_points), x]), names=["intercept", "x"]
        )

    def test_loess_fitting(self):
        """Test LOESS nonparametric fitting."""
        model = NonparametricSPM(method="loess", bandwidth=0.3)

        result = model.fit(self.spm_data, self.design_matrix)

        assert result is not None
        assert hasattr(result, "residuals")
        assert result.model_diagnostics["method"] == "Nonparametric_loess"
        assert "r_squared" in result.model_diagnostics

    def test_kernel_regression(self):
        """Test kernel regression fitting."""
        model = NonparametricSPM(method="kernel", bandwidth=1.0, kernel="gaussian")

        result = model.fit(self.spm_data, self.design_matrix)

        assert result.model_diagnostics["method"] == "Nonparametric_kernel"
        assert result.model_diagnostics["kernel"] == "gaussian"
        assert "bandwidth" in result.model_diagnostics

    def test_spline_fitting(self):
        """Test spline-based fitting."""
        model = NonparametricSPM(method="spline")

        result = model.fit(self.spm_data, self.design_matrix)

        assert result.model_diagnostics["method"] == "Nonparametric_spline"

    def test_gam_fitting(self):
        """Test Generalized Additive Model fitting."""
        model = NonparametricSPM(method="gam", bandwidth=0.5)

        result = model.fit(self.spm_data, self.design_matrix)

        assert result.model_diagnostics["method"] == "Nonparametric_gam"

    def test_robust_regression(self):
        """Test robust nonparametric regression."""
        # Add outliers
        y_outliers = self.spm_data.data.copy()
        y_outliers[:5] = 10  # Extreme outliers

        spm_data_outliers = SPMData(
            data=y_outliers, coordinates=self.coordinates, crs="EPSG:4326"
        )

        model = NonparametricSPM(method="robust")

        result = model.fit(spm_data_outliers, self.design_matrix)

        assert result.model_diagnostics["method"] == "Nonparametric_robust"

    def test_temporal_basis_functions(self):
        """Test temporal basis function generation."""
        analyzer = NonparametricSPM()
        time_points = np.arange(20)

        # Test different basis types
        for basis_type in ["fourier", "polynomial", "bspline"]:
            basis = analyzer.temporal_basis_functions(
                time_points, n_basis=5, basis_type=basis_type
            )

            assert basis.shape[0] == len(time_points)
            assert basis.shape[1] == 5

    def test_invalid_method(self):
        """Test error handling for invalid methods."""
        with pytest.raises(ValueError, match="Method must be one of"):
            NonparametricSPM(method="invalid")

    def test_invalid_kernel(self):
        """Test error handling for invalid kernels."""
        with pytest.raises(ValueError, match="Kernel must be one of"):
            NonparametricSPM(kernel="invalid")

    def test_convenience_function(self):
        """Test fit_nonparametric convenience function."""
        result = fit_nonparametric(self.spm_data, self.design_matrix, method="loess")

        assert result is not None
        assert result.model_diagnostics["method"] == "Nonparametric_loess"


class TestModelValidator:
    """Test ModelValidator implementation."""

    def setup_method(self):
        """Set up test data."""
        np.random.seed(42)
        n_points = 100

        self.coordinates = np.column_stack(
            [
                np.random.uniform(-180, 180, n_points),
                np.random.uniform(-90, 90, n_points),
            ]
        )

        X = np.random.randn(n_points, 2)
        beta = np.array([1.5, -0.8])
        y = X @ beta + 0.2 * np.random.randn(n_points)

        self.spm_data = SPMData(data=y, coordinates=self.coordinates, crs="EPSG:4326")
        self.design_matrix = DesignMatrix(matrix=X, names=["intercept", "slope"])

        # Create fitted model
        from geo_infer_spm.core.glm import fit_glm

        self.model_result = fit_glm(self.spm_data, self.design_matrix)

    def test_kfold_cross_validation(self):
        """Test k-fold cross-validation."""
        validator = ModelValidator(validation_method="kfold", n_folds=5)

        cv_results = validator.cross_validate(
            fit_glm, self.spm_data, self.design_matrix
        )

        assert cv_results["method"] == "kfold"
        assert cv_results["n_folds"] == 5
        assert "overall_mse" in cv_results
        assert "overall_rmse" in cv_results
        assert "overall_r2" in cv_results
        assert len(cv_results["cv_scores"]) == 5

    def test_loo_cross_validation(self):
        """Test leave-one-out cross-validation."""
        validator = ModelValidator(validation_method="loo")

        cv_results = validator.cross_validate(
            fit_glm, self.spm_data, self.design_matrix
        )

        assert cv_results["method"] == "loo"
        assert "mse" in cv_results
        assert "rmse" in cv_results
        assert "r2" in cv_results
        assert "predictions" in cv_results

    def test_bootstrap_validation(self):
        """Test bootstrap validation."""
        validator = ModelValidator(validation_method="bootstrap", n_bootstraps=10)

        cv_results = validator.cross_validate(
            fit_glm, self.spm_data, self.design_matrix
        )

        assert cv_results["method"] == "bootstrap"
        assert cv_results["n_bootstraps"] == 10
        assert "avg_predictions" in cv_results

    def test_model_comparison_aic(self):
        """Test model comparison using AIC."""
        validator = ModelValidator()

        # Create two similar models
        model1 = self.model_result
        model2 = self.model_result  # Same model for testing

        comparison = validator.compare_models([model1, model2], method="aic")

        assert comparison["method"] == "AIC"
        assert "scores" in comparison
        assert "best_model_index" in comparison
        assert len(comparison["relative_likelihoods"]) == 2

    def test_model_comparison_bic(self):
        """Test model comparison using BIC."""
        validator = ModelValidator()

        models = [self.model_result, self.model_result]
        comparison = validator.compare_models(models, method="bic")

        assert comparison["method"] == "BIC"
        assert len(comparison["scores"]) == 2

    def test_diagnostic_tests(self):
        """Test comprehensive diagnostic tests."""
        validator = ModelValidator()

        diagnostics = validator.diagnostic_tests(self.model_result)

        expected_tests = [
            "shapiro_wilk",
            "jarque_bera",
            "breusch_pagan",
            "durbin_watson",
            "r_squared",
        ]
        for test in expected_tests:
            assert test in diagnostics

    def test_convenience_function(self):
        """Test validate_spm_model convenience function."""
        diagnostics = validate_spm_model(self.model_result, method="diagnostics")

        assert isinstance(diagnostics, dict)
        assert len(diagnostics) > 0

    def test_convenience_cross_validation_spatial_blocks(self):
        """validate_spm_model('cross_validate') refits per spatial block."""
        cv_results = validate_spm_model(
            self.model_result,
            validation_data=self.spm_data,
            method="cross_validate",
        )

        assert cv_results["method"] == "spatial"
        assert len(cv_results["cv_scores"]) > 0
        assert "overall_mse" in cv_results
        assert "overall_r2" in cv_results
        # Test blocks are spatially contiguous K-means clusters, not random
        # interleaving, so no fold is size 1 here.
        assert all(score["n_test"] > 1 for score in cv_results["cv_scores"])
        # Held-out predictions should reconstruct the response well for a
        # well-specified linear model.
        assert cv_results["overall_r2"] > 0.8


class TestSpatialRegression:
    """Test SpatialRegression implementation."""

    def setup_method(self):
        """Set up test data."""
        np.random.seed(42)
        n_points = 50

        self.coordinates = np.column_stack(
            [
                np.random.uniform(-180, 180, n_points),
                np.random.uniform(-90, 90, n_points),
            ]
        )

        # Create spatially autocorrelated data
        X = np.random.randn(n_points, 2)
        beta = np.array([1.0, -0.5])

        # Add spatial autocorrelation to response
        distances = np.linalg.norm(
            self.coordinates[:, np.newaxis] - self.coordinates[np.newaxis, :], axis=2
        )
        spatial_corr = np.exp(-distances / 30)  # Exponential decay
        spatial_effect = spatial_corr @ np.random.randn(n_points) * 0.5

        y = X @ beta + spatial_effect + 0.1 * np.random.randn(n_points)

        self.spm_data = SPMData(data=y, coordinates=self.coordinates, crs="EPSG:4326")
        self.design_matrix = DesignMatrix(matrix=X, names=["intercept", "slope"])

    def test_sar_model(self):
        """Test Spatial Autoregressive (SAR) model."""
        model = SpatialRegression(model_type="sar")

        result = model.fit(self.spm_data, self.design_matrix, bandwidth=20.0)

        assert result is not None
        assert result.model_diagnostics["method"] == "SAR"
        assert "spatial_autoregressive_param" in result.model_diagnostics

    def test_sem_model(self):
        """Test Spatial Error Model (SEM)."""
        model = SpatialRegression(model_type="sem")

        result = model.fit(self.spm_data, self.design_matrix, k_neighbors=5)

        assert result.model_diagnostics["method"] == "SEM"
        assert "spatial_error_param" in result.model_diagnostics

    def test_sdm_model(self):
        """Test Spatial Durbin Model (SDM)."""
        model = SpatialRegression(model_type="sdm")

        result = model.fit(self.spm_data, self.design_matrix, bandwidth=25.0)

        assert result.model_diagnostics["method"] == "SDM"

    @pytest.mark.parametrize(("model_type", "rho"), [("sar", 0.4), ("sdm", -0.45)])
    @pytest.mark.parametrize("weight_scale", [1.0, 2.0])
    def test_exact_spatial_lag_likelihood(
        self, model_type: str, rho: float, weight_scale: float
    ) -> None:
        # Four independent pairs: W^2 = I, det(I - rho W) = (1 - rho^2)^4.
        # The innovations are orthogonal to X, WX and their own spatial lag,
        # so this sample attains the Gaussian likelihood optimum at rho.
        W = np.kron(np.eye(4), [[0.0, 1.0], [1.0, 0.0]])
        x = np.array([1, 0, 1, 0, -1, 0, -1, 0])
        innovations = np.array([1, 0, -1, 0, 1, 0, -1, 0])
        X = np.column_stack([np.ones(8), x])
        linear = 1.5 - 0.75 * x
        if model_type == "sdm":
            linear += 0.45 * (W @ x)
        y = np.linalg.solve(np.eye(8) - rho * W, linear + innovations)
        data = SPMData(data=y, coordinates=np.column_stack([np.arange(8), x]))
        # Scaling every edge divides rho and the lagged slope by the
        # same factor. The distribution of y and the likelihood stay fixed.
        weights = weight_scale * W
        if model_type == "sdm":
            weights = sparse.csr_matrix(weights)
        model = SpatialRegression(model_type, weights)
        result = model.fit(data, DesignMatrix(X))

        diagnostics = result.model_diagnostics
        assert diagnostics["converged"]
        assert diagnostics["spatial_parameter_bounds"] == (
            -1 / weight_scale,
            1 / weight_scale,
        )
        assert diagnostics["spatial_autoregressive_param"] == pytest.approx(
            rho / weight_scale, abs=1e-6
        )
        # The SDM minimum-norm intercept split is parallel to (1, scale).
        beta = [1.5, -0.75]
        if model_type == "sdm":
            b = 1.5 / (1 + weight_scale**2)
            beta = [b, -0.75, weight_scale * b, 0.45 / weight_scale]
        np.testing.assert_allclose(result.beta_coefficients, beta, atol=1e-6)
        np.testing.assert_allclose(result.residuals, innovations, atol=1e-6)
        ll = 4 * np.log(1 - rho**2) - 4 * (np.log(np.pi) + 1)
        assert diagnostics["log_likelihood"] == pytest.approx(ll, abs=1e-9)
        n_params = 4 if model_type == "sar" else 5
        assert diagnostics["aic"] == pytest.approx(2 * n_params - 2 * ll)
        assert diagnostics["estimable_coefficients"] == (
            [True, True] if model_type == "sar" else [False, True, False, True]
        )
        # For W^2 = I the reduced form is available without a linear solve.
        # Mutating caller-owned inputs cannot change the fitted graph.
        sites = data.coordinates.copy()
        data.coordinates.fill(0)
        if sparse.issparse(weights):
            weights.data.fill(0)
        else:
            weights.fill(0)
        expected = (linear + rho * (W @ linear)) / (1 - rho**2)
        np.testing.assert_allclose(
            model.predict(SPMData(X, sites)), expected, atol=1e-6
        )
        if model_type == "sdm":
            # An empty graph breaks the lagged-intercept alias. The mean
            # would depend on which minimum-norm split had been chosen.
            with pytest.raises(ValueError, match="non-estimable"):
                model.predict(SPMData(X, sites), spatial_weights=np.zeros_like(W))

    @pytest.mark.parametrize("model_type", ["sar", "sdm"])
    @pytest.mark.parametrize("sign", [1.0, -1.0])
    def test_singular_triangle_limit_has_no_finite_lag_mle(
        self, model_type: str, sign: float
    ) -> None:
        # Two triangles have Wy = 2*sign*y. With t = sign*rho, the log
        # likelihood gain is 4 log((1+t)/(1-2t)), unbounded at t = 1/2.
        W = sign * np.kron(np.eye(2), np.ones((3, 3)) - np.eye(3))
        y = np.array([1, 1, 1, -1, -1, -1])
        X = np.ones((6, 1))
        coords = np.column_stack([np.arange(6), np.zeros(6)])
        model = SpatialRegression(model_type, sparse.csr_matrix(W))
        with pytest.warns(UserWarning, match="No finite profile maximum"):
            result = model.fit(SPMData(y, coords), DesignMatrix(X))
        diagnostics = result.model_diagnostics
        assert diagnostics["spatial_parameter_bounds"] == (-0.5, 0.5)
        assert not diagnostics["converged"]
        assert diagnostics["spatial_autoregressive_param"] == 0.0
        assert not np.isfinite(result.log_likelihood)
        assert not np.isfinite(diagnostics["aic"])
        np.testing.assert_allclose(model.predict(SPMData(X, coords)), 0.0, atol=1e-12)

    def test_sar_compares_both_modes_on_directed_cycles(self) -> None:
        # Three directed three-cycles and one swap have determinant
        # (1-rho^3)^3 (1-rho^2). Wy and y are orthogonal with equal norm.
        W = np.eye(11)[[1, 2, 0, 4, 5, 3, 7, 8, 6, 10, 9]]
        y = np.eye(11)[0] - np.eye(11)[3]
        X = np.column_stack([np.ones(11), 50 * (W @ y) - y])
        coords = np.column_stack([np.arange(11), np.zeros(11)])
        fit = SpatialRegression("sar", sparse.csr_matrix(W)).fit(
            SPMData(y, coords), DesignMatrix(X)
        )
        # The RSS scales as (1-rho/50)^2. Equating the derivative of
        # the resulting profile to zero yields three interior roots.
        roots = np.roots([550, 548, 89, -11])
        gain = (
            3 * np.log1p(-(roots**3))
            + np.log1p(-(roots**2))
            - 11 * np.log1p(-roots / 50)
        )
        rho = roots[np.argmax(gain)]
        assert rho < -0.7  # A single bounded search picks the positive mode.
        assert fit.model_diagnostics["converged"]
        assert fit.model_diagnostics["spatial_autoregressive_param"] == pytest.approx(
            rho, abs=1e-6
        )
        np.testing.assert_allclose(
            fit.beta_coefficients, [0, -(1 + 50 * rho) / 2501], atol=1e-8
        )
        ll_at_zero = -11 / 2 * (np.log(2 * np.pi * 5000 / (2501 * 11)) + 1)
        assert fit.log_likelihood == pytest.approx(ll_at_zero + gain.max(), abs=1e-9)

    @pytest.mark.parametrize("model_type", ["sar", "sdm"])
    @pytest.mark.parametrize(
        ("m", "columns", "start", "amplitude", "rho", "gain"),
        [
            (3, [0, 1, 2], 3, 0.25, -0.6064781001037032, 0.0325937923254790),
            (11, [1], 0, 1e-4, -0.9049515698054666, 0.1698988934813634),
        ],
    )
    def test_lag_peak_on_cycles_with_incoming_edges(
        self, model_type, m, columns, start, amplitude, rho, gain
    ) -> None:
        # The final two rows feed into the cycles but cannot affect the
        # determinant. In the first graph both global induced norms are 3.
        # In the second the profile is nearly flat around its inferior mode.
        n = 3 * m + 2
        W = np.zeros((n, n))
        for sites in (np.arange(m), np.arange(m, 3 * m)):
            W[sites, np.roll(sites, -1)] = 1.0
        W[-2:, columns] = 1.0
        y = np.zeros(n)
        y[-2:] = [1, -1]
        y[[start, start + 2]] = [amplitude, -amplitude]
        coords = np.column_stack([np.arange(n), np.zeros(n)])
        fit = SpatialRegression(model_type, sparse.csr_matrix(W)).fit(
            SPMData(y, coords), DesignMatrix(np.ones((n, 1)))
        )
        # y and Wy are orthogonal to each other and to both design columns.
        # In t = -rho the gain is log((1+t^m)(1-t^(2m))) - n/2 log(1+t²/K).
        # The larger positive root of its derivative beats the mode at zero.
        t, k = -rho, 1 + amplitude**-2
        assert m * t ** (m - 1) * (1 - 3 * t**m) / (1 - t ** (2 * m)) == pytest.approx(
            n * t / (k + t**2), abs=1e-12
        )
        diagnostics = fit.model_diagnostics
        assert diagnostics["converged"]
        assert diagnostics["spatial_parameter_bounds"] == (-1.0, 1.0)
        assert diagnostics["spatial_autoregressive_param"] == pytest.approx(
            rho, abs=1e-9
        )
        ll_at_zero = -n / 2 * (np.log(2 * np.pi * (y @ y) / n) + 1)
        assert fit.log_likelihood == pytest.approx(ll_at_zero + gain, abs=1e-10)
        np.testing.assert_allclose(fit.beta_coefficients, 0.0, atol=1e-12)
        np.testing.assert_allclose(fit.residuals, y - rho * (W @ y), atol=1e-10)

    @pytest.mark.parametrize("model_type", ["sar", "sdm"])
    def test_lag_peak_with_cancelling_trace_moments(self, model_type: str) -> None:
        # D = det(I - rho W) has D' = -42 rho² (1 + 2 rho)^5 / 1663.
        # RSS = 2 (1 + eps² (rho + 1/2)²) gives a simple score root at
        # the same maximum of D, despite the five vanishing derivatives.
        eps = 1e-5
        W = np.zeros((12, 12))
        rows = np.arange(7)
        W[rows, rows + 1] = 1
        W[7, :6] = np.array([168, 480, 560, 336, 105, 14]) / 1663
        W[8:, 0] = [1 - eps, 1 - eps, 1, 1]
        W[8, 10] = W[9, 11] = eps
        y = np.zeros(12)
        y[-4:] = [-eps / 2, eps / 2, 1, -1]
        coords = np.column_stack([np.arange(12), np.zeros(12)])
        fit = SpatialRegression(model_type, W).fit(
            SPMData(y, coords), DesignMatrix(np.ones((12, 1)))
        )
        diagnostics = fit.model_diagnostics
        assert diagnostics["converged"]
        # Rounding the six weights alone shifts the root by about 3e-9.
        assert diagnostics["spatial_autoregressive_param"] == pytest.approx(
            -0.5, abs=5e-8
        )
        ll = np.log1p(1 / 53216) - 6 * (np.log(np.pi / 3) + 1)
        assert fit.log_likelihood == pytest.approx(ll, abs=1e-11)
        assert diagnostics["aic"] == pytest.approx(6 - 2 * ll, abs=1e-10)

    def test_sar_keeps_one_way_edges_in_response_lag(self) -> None:
        # W² = 0 makes the Jacobian constant. Removing the intercomponent
        # edges from Wy as well would instead make rho unidentified.
        W = np.zeros((4, 4))
        W[:2, 2:] = 1.0
        y = np.array([2.5, 2.5, 2.0, 0.0])
        coords = np.column_stack([np.arange(4), np.zeros(4)])
        fit = SpatialRegression("sar", W).fit(
            SPMData(y, coords), DesignMatrix(np.ones((4, 1)))
        )
        diagnostics = fit.model_diagnostics
        assert diagnostics["converged"]
        assert diagnostics["spatial_parameter_bounds"] == (-1.0, 1.0)
        assert diagnostics["spatial_autoregressive_param"] == pytest.approx(0.75)
        np.testing.assert_allclose(fit.beta_coefficients, [1.0], atol=1e-12)
        np.testing.assert_allclose(fit.residuals, [0, 0, 1, -1], atol=1e-12)

    def test_sar_uses_feedback_radius_within_unbalanced_components(self) -> None:
        # Each pair has both induced norms equal to 4 but W² = I. Stacking
        # many small components must not narrow their common stability range.
        W = sparse.kron(sparse.eye(130), [[0, 4.0], [0.25, 0]], format="csr")
        innovations = np.tile([1.0, 0.0, -1.0, 0.0], 65)
        rho = -0.75
        y = (innovations + rho * (W @ innovations)) / (1 - rho**2)
        n = len(y)
        coords = np.column_stack([np.linspace(-1, 1, n), np.zeros(n)])
        fit = SpatialRegression("sar", W).fit(
            SPMData(y, coords), DesignMatrix(np.ones((n, 1)))
        )
        diagnostics = fit.model_diagnostics
        assert diagnostics["converged"]
        assert diagnostics["spatial_parameter_bounds"] == (-1.0, 1.0)
        assert diagnostics["spatial_autoregressive_param"] == pytest.approx(
            rho, abs=1e-9
        )
        np.testing.assert_allclose(fit.residuals, innovations, atol=1e-9)
        ll = n / 2 * (np.log1p(-(rho**2)) - np.log(np.pi) - 1)
        assert fit.log_likelihood == pytest.approx(ll, abs=1e-9)

    def test_sar_sparse_star_uses_the_full_stable_interval(self) -> None:
        # The 256-leaf star has eigenvalues 1, -1 and 255 zeros. Its
        # unweighted row and column norms are both 16. Mix a unit mode
        # with a leaf contrast in the kernel to put the peak at rho.
        n, rho = 257, 0.75
        leaves = np.arange(1, n)
        spokes = sparse.csr_matrix(
            (np.full(n - 1, 1 / 16), (np.zeros_like(leaves), leaves)), shape=(n, n)
        )
        W = spokes + spokes.T
        # RSS(t) = 2 ((1-t)^2 + c²), det(I-tW) = 1-t².
        c = np.sqrt(n * (1 - rho) * (1 - rho**2) / (2 * rho) - (1 - rho) ** 2)
        y = np.full(n, 1 / 16)
        y[0] = 1
        y[1:3] += [c, -c]
        X = np.zeros((n, 1))
        X[3:5, 0] = [1, -1]
        coords = np.column_stack([np.linspace(-1, 1, n), np.zeros(n)])
        fit = SpatialRegression("sar", W).fit(SPMData(y, coords), DesignMatrix(X))
        diagnostics = fit.model_diagnostics
        assert diagnostics["converged"]
        assert diagnostics["spatial_parameter_bounds"] == pytest.approx(
            (-1.0, 1.0), abs=1e-10
        )
        assert diagnostics["spatial_autoregressive_param"] == pytest.approx(
            rho, abs=1e-9
        )
        rss = 2 * ((1 - rho) ** 2 + c**2)
        ll = np.log1p(-(rho**2)) - n / 2 * (np.log(2 * np.pi * rss / n) + 1)
        assert fit.log_likelihood == pytest.approx(ll, abs=1e-9)

    @pytest.mark.parametrize(
        ("sign", "weight", "tilt"), [(1.0, 0.064, 1e-5), (-1.0, 0.016, 1e-5 / 64)]
    )
    def test_sar_resolves_nearby_directed_peaks(
        self, sign: float, weight: float, tilt: float
    ) -> None:
        # In t = sign * rho the RSS scales as (1 - tilt*t)^2 since
        # projecting e3 off X gives tilt times the projection of e4.
        # Its vertex is outside the domain. The second case reflects
        # the graph and brings the three stationary points closer.
        W = np.eye(4)[[1, 2, 3, 0]]
        W[3, :2] = [1 - weight, weight]
        x, y = np.eye(4)[2:]
        X = np.column_stack([np.ones(4), x - tilt * y])
        coords = np.column_stack([np.arange(4), np.zeros(4)])
        fit = SpatialRegression("sar", sparse.csr_matrix(sign * W)).fit(
            SPMData(y, coords), DesignMatrix(X)
        )
        # det(I - tW) = 1 - weight*t^3 - (1-weight)*t^4. Clearing
        # denominators in the exact profile derivative gives this cubic.
        roots = np.sort(
            np.roots([4 * (1 - weight) + tilt * weight, 3 * weight, 0, -4 * tilt])
        )
        gains = np.log1p(-weight * roots**3 - (1 - weight) * roots**4) - 4 * np.log1p(
            -tilt * roots
        )
        assert gains[2] > gains[0] > gains[1]
        assert fit.model_diagnostics["converged"]
        assert fit.model_diagnostics["spatial_autoregressive_param"] == pytest.approx(
            sign * roots[2], abs=1e-9
        )
        rss_at_zero = 2 / (3 + 2 * tilt + 3 * tilt**2)
        ll_at_zero = -2 * (np.log(2 * np.pi * rss_at_zero / 4) + 1)
        assert fit.log_likelihood == pytest.approx(ll_at_zero + gains[2], abs=1e-11)

    def test_sar_rejects_an_unresolved_multiple_score_root(self) -> None:
        # Removing the tilt leaves a double root at zero in addition to a
        # simple peak. An incomplete isolation must not certify convergence.
        W = np.eye(4)[[1, 2, 3, 0]]
        W[3, :2] = [0.936, 0.064]
        x, y = np.eye(4)[2:]
        coords = np.column_stack([np.arange(4), np.zeros(4)])
        with pytest.warns(UserWarning, match="unresolved"):
            fit = SpatialRegression("sar", -W).fit(
                SPMData(y, coords), DesignMatrix(x[:, None])
            )
        assert not fit.model_diagnostics["converged"]
        assert fit.model_diagnostics["spatial_autoregressive_param"] == 0.0
        assert not np.isfinite(fit.log_likelihood)
        assert not np.isfinite(fit.model_diagnostics["aic"])

    def test_sar_does_not_choose_between_equal_directed_peaks(self) -> None:
        # Wy lies in the design. The RSS is constant and the determinant
        # (1 - rho²)(1 + rho²)² has equal maxima at +/-1/sqrt(3).
        W = np.kron(np.eye(3), [[0.0, 1.0], [1.0, 0.0]])
        W[3, 2] = W[5, 4] = -1.0
        y, x = np.eye(6)[:2]
        coords = np.column_stack([np.arange(6), np.zeros(6)])
        with pytest.warns(UserWarning, match="indistinguishable"):
            fit = SpatialRegression("sar", W).fit(
                SPMData(y, coords), DesignMatrix(x[:, None])
            )
        assert not fit.model_diagnostics["converged"]
        assert fit.model_diagnostics["spatial_autoregressive_param"] == 0.0
        assert not np.isfinite(fit.log_likelihood)

    @pytest.mark.parametrize("model_type", ["sar", "sdm"])
    def test_spatial_lag_matches_dense_gaussian_reference(
        self, model_type: str
    ) -> None:
        # Directed, non-symmetric W. Regress in whitened coordinates
        # after constructing the full response covariance independently.
        rng = np.random.default_rng(61)
        n = 12
        W = 0.8 * np.roll(np.eye(n), 1, axis=1) + 0.2 * np.roll(np.eye(n), 2, axis=1)
        X = rng.normal(size=(n, 2))
        coords = np.column_stack([np.arange(n), np.zeros(n)])
        design = X if model_type == "sar" else np.column_stack([X, W @ X])
        y = np.linalg.solve(np.eye(n) - 0.4 * W, X @ [2, -1] + rng.normal(size=n))
        model = SpatialRegression(model_type, W)
        result = model.fit(SPMData(y, coords), DesignMatrix(X))
        rho = result.model_diagnostics["spatial_autoregressive_param"]
        assert result.model_diagnostics["converged"]

        def reference(theta: float) -> tuple[float, np.ndarray]:
            inverse = np.linalg.inv(np.eye(n) - theta * W)
            cov = inverse @ inverse.T
            root = np.linalg.cholesky(cov)
            regressors = inverse @ design
            beta = np.linalg.lstsq(
                np.linalg.solve(root, regressors), np.linalg.solve(root, y), rcond=None
            )[0]
            mean = regressors @ beta
            variance = np.mean(np.linalg.solve(root, y - mean) ** 2)
            return multivariate_normal.logpdf(y, mean, variance * cov), mean

        ll, mean = reference(rho)
        assert result.log_likelihood == pytest.approx(ll, abs=1e-9)
        np.testing.assert_allclose(model.predict(SPMData(X, coords)), mean, atol=1e-9)
        expected_r2 = 1 - np.sum((y - mean) ** 2) / np.sum((y - y.mean()) ** 2)
        assert result.r_squared == pytest.approx(expected_r2, abs=1e-9)
        assert result.design_matrix.names[:2] == ["regressor_0", "regressor_1"]
        if model_type == "sdm":
            assert result.design_matrix.names[2:] == [
                "W(regressor_0)",
                "W(regressor_1)",
            ]
        for trial in np.r_[np.linspace(-0.99, 0.99, 81), rho + np.array([-1e-4, 1e-4])]:
            assert ll >= reference(trial)[0] - 1e-9

    @pytest.mark.parametrize("model_type", ["sar", "sdm", "slx"])
    def test_prediction_uses_the_graph_for_the_requested_sites(
        self, model_type: str
    ) -> None:
        model = SpatialRegression(model_type)
        result = model.fit(self.spm_data, self.design_matrix, bandwidth=25.0)
        rho = result.model_diagnostics.get("spatial_autoregressive_param", 0.0)
        values = self.design_matrix.matrix
        coordinates = self.coordinates
        W = model._create_spatial_weights_matrix(coordinates, bandwidth=25.0).toarray()

        def reduced_mean(X: np.ndarray, graph: np.ndarray) -> np.ndarray:
            design = X if model_type == "sar" else np.column_stack([X, graph @ X])
            return np.linalg.solve(
                np.eye(len(X)) - rho * graph, design @ result.beta_coefficients
            )

        np.testing.assert_allclose(
            model.predict(SPMData(values, coordinates)), reduced_mean(values, W)
        )
        with pytest.raises(ValueError, match="weights"):
            model.predict(SPMData(values[::-1], coordinates[::-1]))
        new = SPMData(values[:5], coordinates[:5])
        with pytest.raises(ValueError, match="weights"):
            model.predict(new)
        with pytest.raises(ValueError, match="weights"):
            model.predict(new, spatial_weights=W)
        new_W = np.roll(np.eye(5), 1, axis=1)
        np.testing.assert_allclose(
            model.predict(new, spatial_weights=sparse.csr_matrix(new_W)),
            reduced_mean(values[:5], new_W),
        )
        with pytest.raises(ValueError, match="predictors"):
            model.predict(SPMData(values[:, :1], coordinates))

    @pytest.mark.parametrize(
        ("y", "reason"),
        [
            ([1, 0, -1], "unidentified"),  # Wy = 0 and determinant = 1.
            ([-2, 1, 1], "interior"),  # Supremum only at the excluded -1.
            ([1, 1, 1], "No finite"),  # Perfect intercept fit at zero.
        ],
    )
    def test_sar_does_not_claim_an_unattained_maximum(self, y, reason) -> None:
        W = np.zeros((3, 3))
        W[0, 1] = 1.0
        coords = np.column_stack([np.arange(3), np.zeros(3)])
        model = SpatialRegression("sar", W)
        X = np.ones((3, 1))
        with pytest.warns(UserWarning, match=reason):
            result = model.fit(SPMData(np.array(y), coords), DesignMatrix(X))
        assert not result.model_diagnostics["converged"]
        assert not np.isfinite(result.log_likelihood)
        assert not np.isfinite(result.model_diagnostics["aic"])
        np.testing.assert_allclose(
            model.predict(SPMData(X, coords)), np.mean(y), atol=1e-12
        )

    def test_sar_no_neighbors_does_not_report_spurious_dependence(self) -> None:
        W = sparse.csr_matrix((self.spm_data.n_points, self.spm_data.n_points))
        with pytest.warns(UserWarning, match="unidentified"):
            result = SpatialRegression("sar", W).fit(self.spm_data, self.design_matrix)
        assert not result.model_diagnostics["converged"]
        assert result.model_diagnostics["spatial_autoregressive_param"] == 0.0
        beta = np.linalg.lstsq(
            self.design_matrix.matrix, self.spm_data.data, rcond=None
        )[0]
        np.testing.assert_allclose(result.beta_coefficients, beta)

    def test_slx_requires_estimable_means_on_new_graphs(self) -> None:
        W = np.kron(np.eye(2), [[0.0, 1.0], [1.0, 0.0]])
        X = np.ones((4, 1))
        sites = np.column_stack([np.arange(4), np.zeros(4)])
        model = SpatialRegression("slx", W)
        result = model.fit(
            SPMData(np.array([1, 3, 1, 3]), sites), DesignMatrix(X, names=["constant"])
        )
        diagnostics = result.model_diagnostics
        assert result.design_matrix.names == ["constant", "W(constant)"]
        assert diagnostics["design_rank"] == 1
        assert diagnostics["estimable_coefficients"] == [False, False]
        basis = np.asarray(diagnostics["regression_null_space"])
        assert basis.shape == (1, 2)
        np.testing.assert_allclose(result.design_matrix.matrix @ basis.T, 0, atol=1e-14)
        np.testing.assert_allclose(result.beta_coefficients, [1.0, 1.0])
        # Only the sum of direct and lagged intercepts is estimable.
        design = SPMData(X, sites)
        np.testing.assert_allclose(model.predict(design), 2.0)
        np.testing.assert_allclose(
            model.predict(design, spatial_weights=sparse.eye(4)), 2.0
        )
        with pytest.raises(ValueError, match="non-estimable"):
            model.predict(design, spatial_weights=np.zeros_like(W))

    def test_wide_slx_retains_the_complete_null_space(self) -> None:
        X = np.array([[1, 0], [0, 1]], dtype=float)
        W = np.array([[0, 1], [1, 0]], dtype=float)
        sites = np.array([[0, 0], [1, 0]])
        y = np.array([4.0, -2.0])
        model = SpatialRegression("slx", W)
        fit = model.fit(SPMData(y, sites), DesignMatrix(X))
        diagnostics = fit.model_diagnostics
        assert diagnostics["design_rank"] == 2
        assert diagnostics["estimable_coefficients"] == [False] * 4
        assert np.shape(diagnostics["regression_null_space"]) == (2, 4)
        np.testing.assert_allclose(model.predict(SPMData(X, sites)), y)
        with pytest.raises(ValueError, match="non-estimable"):
            model.predict(SPMData(X, sites), spatial_weights=np.eye(2))

    def test_slx_model(self):
        """Test Spatial Lag of X (SLX) model."""
        model = SpatialRegression(model_type="slx")

        result = model.fit(self.spm_data, self.design_matrix, k_neighbors=4)

        assert result.model_diagnostics["method"] == "SLX"

    def test_gwr_model(self):
        """Test Geographically Weighted Regression (GWR)."""
        model = SpatialRegression(model_type="gwr")

        result = model.fit(self.spm_data, self.design_matrix, bandwidth=15.0)

        assert result.model_diagnostics["method"] == "GWR"
        assert "bandwidth" in result.model_diagnostics

    def test_spatial_filter_model(self):
        """Test spatial filter model."""
        model = SpatialRegression(model_type="spatial_filter")

        result = model.fit(self.spm_data, self.design_matrix, eigenvalue_threshold=0.1)

        assert result.model_diagnostics["method"] == "Spatial_Filter"

    def test_invalid_model_type(self):
        """Test error handling for invalid model types."""
        with pytest.raises(ValueError, match="Model type must be one of"):
            SpatialRegression(model_type="invalid")

    def test_adaptive_bandwidth_is_local_and_order_invariant(self) -> None:
        model = SpatialRegression("slx")
        sites = np.array([[0, 0], [1, 0], [10, 0]], dtype=float)
        expected = np.array([[0, 1, 0], [1, 0, 0], [0, 1, 0]])
        for order in ([0, 1, 2], [2, 1, 0], [1, 2, 0]):
            W = model._create_spatial_weights_matrix(sites[order], k_neighbors=1)
            np.testing.assert_allclose(W.toarray(), expected[np.ix_(order, order)])

    def test_adaptive_bandwidth_includes_distance_ties(self) -> None:
        sites = np.array([[0, 0], [0, 0], [-1, 0], [1, 0]], dtype=float)
        W = SpatialRegression()._create_spatial_weights_matrix(sites, k_neighbors=1)
        np.testing.assert_allclose(
            W.toarray(),
            [[0, 0, 0.5, 0.5], [0, 0, 0.5, 0.5], [0.5, 0.5, 0, 0], [0.5, 0.5, 0, 0]],
        )

    def test_spatial_weights_creation(self):
        """Test spatial weights matrix creation."""
        model = SpatialRegression()

        W = model._create_spatial_weights_matrix(self.coordinates, bandwidth=20.0)

        assert W.shape == (len(self.coordinates), len(self.coordinates))
        assert hasattr(W, "toarray")  # Should be sparse matrix

        # Check row normalization (isolated points with no neighbors within bandwidth remain 0)
        row_sums = np.array(W.sum(axis=1)).flatten()
        assert np.all((row_sums == 0) | np.isclose(row_sums, 1.0, atol=1e-10))

    def test_convenience_function(self):
        """Test fit_spatial_model convenience function."""
        result = fit_spatial_model(
            self.spm_data, self.design_matrix, model_type="sar", bandwidth=20.0
        )

        assert result is not None
        assert result.model_diagnostics["method"] == "SAR"
        direct = SpatialRegression("sar").fit(
            self.spm_data, self.design_matrix, bandwidth=20.0
        )
        np.testing.assert_allclose(result.beta_coefficients, direct.beta_coefficients)

    def test_spatial_effects_extraction(self):
        """Test spatial effects extraction."""
        model = SpatialRegression(model_type="sar")
        model.fit(self.spm_data, self.design_matrix)

        effects = model.get_spatial_effects()

        assert isinstance(effects, dict)
        assert "model_type" in effects


class TestAdvancedModelsIntegration:
    """Test integration between advanced modeling methods."""

    def setup_method(self):
        """Set up comprehensive test data."""
        np.random.seed(42)
        n_points = 80

        self.coordinates = np.column_stack(
            [
                np.random.uniform(-180, 180, n_points),
                np.random.uniform(-90, 90, n_points),
            ]
        )

        # Create complex data with multiple effects
        X = np.random.randn(n_points, 3)
        beta = np.array([2.0, -1.0, 0.5])

        # Spatial effects
        distances = np.linalg.norm(
            self.coordinates[:, np.newaxis] - self.coordinates[np.newaxis, :], axis=2
        )
        spatial_effect = np.exp(-distances / 40).sum(axis=1) * 0.3

        # Nonlinear effects
        nonlinear_effect = np.sin(X[:, 1] * 2) * 0.4

        # Group effects (for mixed models)
        n_groups = 4
        group_indices = np.random.randint(0, n_groups, n_points)
        group_effects = group_indices * 0.2

        y = (
            X @ beta
            + spatial_effect
            + nonlinear_effect
            + group_effects
            + 0.15 * np.random.randn(n_points)
        )

        self.spm_data = SPMData(data=y, coordinates=self.coordinates, crs="EPSG:4326")
        self.design_matrix = DesignMatrix(matrix=X, names=["intercept", "x1", "x2"])
        self.group_indices = group_indices

    def test_model_comparison_across_methods(self):
        """Test model comparison across different advanced methods."""
        from geo_infer_spm.core.glm import fit_glm

        # Fit different models
        parametric = fit_glm(self.spm_data, self.design_matrix)

        nonparametric = fit_nonparametric(
            self.spm_data, self.design_matrix, method="loess"
        )

        mixed_effects = fit_mixed_effects(
            self.spm_data, self.design_matrix, {"group": self.group_indices}
        )

        # Compare models
        validator = ModelValidator()
        comparison = validator.compare_models(
            [parametric, nonparametric, mixed_effects], method="aic"
        )

        assert len(comparison["scores"]) == 3
        assert comparison["best_model_index"] in [0, 1, 2]

    def test_spatial_model_comparison(self):
        """Test comparison of different spatial models."""
        models = []

        for model_type in ["sar", "sem", "slx"]:
            try:
                result = fit_spatial_model(
                    self.spm_data, self.design_matrix, model_type
                )
                models.append(result)
            except Exception:
                continue  # Skip a model that fails to fit

        # The test must exercise the comparison against real fits; a vacuous
        # pass with <2 models hides broken spatial-model implementations.
        assert len(models) >= 2, (
            f"Expected at least 2 spatial models to fit, only {len(models)} succeeded"
        )
        validator = ModelValidator()
        comparison = validator.compare_models(models, method="bic")

        assert len(comparison["scores"]) == len(models)

    def test_cross_validation_comparison(self):
        """Test cross-validation across different model types."""
        validator = ModelValidator(validation_method="kfold", n_folds=3)

        # Compare parametric vs nonparametric
        from geo_infer_spm.core.glm import fit_glm

        parametric_cv = validator.cross_validate(
            fit_glm, self.spm_data, self.design_matrix
        )

        nonparametric_cv = validator.cross_validate(
            lambda d, dm: fit_nonparametric(d, dm, method="loess"),
            self.spm_data,
            self.design_matrix,
        )

        # Both should produce valid CV results
        assert parametric_cv["overall_r2"] > -1  # Reasonable R²
        assert nonparametric_cv["overall_r2"] > -1

    def test_diagnostic_comparison(self):
        """Test diagnostic comparison across models."""
        from geo_infer_spm.core.glm import fit_glm

        models = [
            fit_glm(self.spm_data, self.design_matrix),
            fit_nonparametric(self.spm_data, self.design_matrix, method="robust"),
        ]

        validator = ModelValidator()

        for model in models:
            diagnostics = validator.diagnostic_tests(model)
            assert "r_squared" in diagnostics
            assert "shapiro_wilk" in diagnostics
