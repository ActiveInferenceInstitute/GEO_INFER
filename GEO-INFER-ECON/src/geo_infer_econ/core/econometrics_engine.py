"""
Spatial Econometrics Engine - Advanced spatial econometric analysis capabilities.

This module provides comprehensive spatial econometric analysis tools including:
- Spatial weights matrix construction and management
- Spatial regression models (SAR, SEM, SDM, SAC)
- Geographically Weighted Regression (GWR)
- Spatial panel data models
- Spatial diagnostic tests and validation
- Bayesian spatial econometric methods
"""

import logging
import warnings
from collections.abc import Callable
from itertools import pairwise
from typing import cast, Any

import numpy as np
import geopandas as gpd
from dataclasses import dataclass
from scipy import stats, optimize
from scipy.linalg.lapack import dgetrf
from scipy.spatial.distance import pdist, squareform, cdist
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.metrics import mean_squared_error, r2_score

from ..utils.rng import resolve_rng


_PROFILE_CAP = 0.999


def _design_inverse(X: np.ndarray) -> tuple[np.ndarray, np.ndarray, int, np.ndarray]:
    """Return the least-squares map, estimability mask, rank and null basis."""
    n, k = X.shape
    # Retain the entire right null space even for a wide design, without
    # allocating an n by n left factor for a tall design.
    u, s, vt = np.linalg.svd(X, full_matrices=n < k)
    tol = np.finfo(s.dtype).eps * max(n, k)
    rank = int(np.count_nonzero(s > tol * s[0]))
    inverse = (vt[:rank].T / s[:rank]) @ u[:, :rank].T
    # beta_j is unique iff every null vector has zero j-th component.
    estimable = np.linalg.norm(vt[rank:], axis=0) <= tol
    return inverse, estimable, rank, vt[rank:]


def _coefficient_statistics(
    beta: np.ndarray,
    sigma2: float,
    inverse: np.ndarray,
    estimable: np.ndarray,
    rank: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Approximate OLS-style inference only for estimable regression effects."""
    df = inverse.shape[1] - rank
    se = np.full(len(beta), np.nan)
    t = np.full_like(se, np.nan)
    p = np.full_like(se, np.nan)
    if df > 0:
        se[estimable] = np.sqrt(sigma2 * np.sum(inverse[estimable] ** 2, axis=1))
        valid = se > 0
        t[valid] = beta[valid] / se[valid]
        p[valid] = 2 * stats.t.sf(np.abs(t[valid]), df)
    return se, t, p


def _maximize_profile(
    profile: Callable[[float], tuple[float, float]],
    tolerance: float,
    max_iter: int,
    extra_point: float = 0.0,
) -> tuple[float, bool, str]:
    """Compare stationary points, probes and bounds of a spatial likelihood.

    Work in z = atanh(theta) with theta scaled to the graph's stable
    interval. Equally spaced z values resolve changes in the distance to
    either limit. A single apparent peak can hide several stationary points.
    """
    bound = np.arctanh(_PROFILE_CAP)
    grid = np.linspace(-bound, bound, 65)
    vertex = np.arctanh(np.clip(extra_point, -_PROFILE_CAP, _PROFILE_CAP))
    grid = np.unique(np.append(grid, vertex))
    samples: dict[float, tuple[float, float]] = {}

    def score(z: float) -> float:
        if z not in samples:
            theta = float(np.tanh(z))
            value, derivative = profile(theta)
            samples[z] = value, (1 - theta**2) * derivative
        return samples[z][1]

    for z in grid:
        score(z)
    values = np.array([value for value, _ in samples.values()])
    if not np.isfinite(values).all():
        return 0.0, False, "No finite profile maximum"
    if np.ptp(values) <= 64 * np.finfo(float).eps * max(1.0, np.max(abs(values))):
        return 0.0, False, "Spatial dependence is unidentified on a flat profile"

    # Probe inside each interval. Subdivide sign changes and intervals
    # where curvature could hide a second crossing on the same side of
    # zero. This is a numerical search, not a proof of global optimality.
    pending = list(pairwise(grid))
    while pending:
        left, right = pending.pop()
        mid = (left + right) / 2
        a, b, c = score(left), score(mid), score(right)
        if right - left <= 1e-4 or not np.isfinite([a, b, c]).all():
            continue
        low, high = min(a, b, c), max(a, b, c)
        if low == high:
            continue
        curvature = abs(a - 2 * b + c)
        if low <= 0 <= high or min(abs(a), abs(b), abs(c)) <= curvature:
            pending.extend(((left, mid), (mid, right)))

    # Root refinement is independent for each crossing. Retain all
    # likelihoods, including an exact zero score at a probe or endpoint.
    candidates = {z for z, (_, derivative) in samples.items() if derivative == 0}
    candidates.update((-bound, bound))
    for left, right in pairwise(sorted(samples)):
        a, b = score(left), score(right)
        if not (a < 0 < b or b < 0 < a):
            continue
        result = optimize.root_scalar(
            score,
            bracket=(left, right),
            method="brentq",
            xtol=min(tolerance, 1e-10),
            maxiter=max_iter,
        )
        if not result.converged:
            return 0.0, False, str(result.flag)
        score(result.root)
        candidates.add(result.root)

    if any(not np.isfinite(v) for v, _ in samples.values()):
        return 0.0, False, "No finite profile maximum"
    best = max(candidates, key=lambda z: samples[z][0])
    peak = samples[best][0]
    observed = max(value for value, _ in samples.values())
    # A better interior probe without a corresponding stationary solution
    # is evidence that refinement failed, even if a local solver converged.
    if observed - peak > 1e-10 * max(1.0, abs(observed)):
        return 0.0, False, "No resolved stationary or boundary maximum"

    # A root and a nearby probe or bound can represent the same optimum.
    # Only a lower stationary value between tied solutions separates two
    # peaks. Compare their likelihoods at the scale of rounding error.
    tie_tol = 64 * np.finfo(float).eps * max(1.0, abs(peak))
    tied = [z for z in candidates if peak - samples[z][0] <= tie_tol]
    if len(tied) > 1:
        left, right = min(tied), max(tied)
        floor = peak - 2 * tie_tol
        if any(left < z < right and samples[z][0] < floor for z in candidates):
            return 0.0, False, "Spatial parameter unidentified at tied profile maxima"
    return (
        float(np.tanh(best)),
        True,
        "Compared sampled, stationary and boundary values",
    )


@dataclass
class SpatialWeightsConfig:
    """Configuration for spatial weights matrix construction."""

    method: str  # 'contiguity', 'distance', 'knn', 'kernel', 'adaptive'
    parameters: dict[str, Any]
    standardization: str = "row"  # 'row', 'col', 'none'
    threshold: float | None = None  # Minimum weight threshold


@dataclass
class EconometricResults:
    """Container for econometric estimation results."""

    coefficients: np.ndarray
    standard_errors: np.ndarray
    t_statistics: np.ndarray
    p_values: np.ndarray
    r_squared: float
    log_likelihood: float | None = None
    aic: float | None = None
    bic: float | None = None
    spatial_diagnostics: dict[str, float] | None = None
    model_type: str = ""
    residuals: np.ndarray | None = None
    fitted_values: np.ndarray | None = None
    convergence_info: dict[str, Any] | None = None


class SpatialEconometricsEngine(BaseEstimator, RegressorMixin):
    """
    Advanced spatial econometric analysis engine.

    Provides comprehensive spatial econometric capabilities including:
    - Spatial weights matrix construction and management
    - Spatial regression models (SAR, SEM, SDM, SAC, SLX)
    - Geographically Weighted Regression (GWR)
    - Spatial panel data models
    - Bayesian spatial econometric methods
    - Spatial diagnostic tests and validation
    - Cross-validation and model selection
    """

    def __init__(self, config: dict[str, Any] | None = None):
        """
        Initialize the Spatial Econometrics Engine.

        Args:
            config: Optional configuration dictionary with keys:
                - max_iter: Maximum iterations for optimization (default: 1000)
                - tolerance: Convergence tolerance (default: 1e-6)
                - method: SAC optimization method (default: 'L-BFGS-B').
                  SAR, SDM and SEM use bounded scalar profile searches.
                - verbose: Verbosity level (default: 0)
        """
        self.logger = logging.getLogger(__name__)
        self.config = config or {}
        self.spatial_weights_cache: dict[str, Any] = {}
        self.fitted_models: dict[str, Any] = {}

        # Optimization settings
        self.max_iter = self.config.get("max_iter", 1000)
        self.tolerance = self.config.get("tolerance", 1e-6)
        self.method = self.config.get("method", "L-BFGS-B")
        self.verbose = self.config.get("verbose", 0)

        # Model settings
        self.model_type: str | None = None
        self.is_fitted = False

    def construct_spatial_weights(
        self, gdf: gpd.GeoDataFrame, config: SpatialWeightsConfig
    ) -> np.ndarray:
        """
        Construct spatial weights matrix from geographic data.

        Supports multiple weighting schemes including contiguity, distance-based,
        kernel-based, and adaptive methods.

        Args:
            gdf: GeoDataFrame with spatial geometries
            config: Configuration for weights construction

        Returns:
            Spatial weights matrix

        Raises:
            ValueError: If invalid configuration or insufficient data
        """
        if len(gdf) < 2:
            raise ValueError("Need at least 2 observations for spatial weights")

        n = len(gdf)
        weights = np.zeros((n, n))

        try:
            if config.method == "contiguity":
                weights = self._contiguity_weights(gdf, config)
            elif config.method == "distance":
                weights = self._distance_weights(gdf, config)
            elif config.method == "knn":
                weights = self._knn_weights(gdf, config)
            elif config.method == "kernel":
                weights = self._kernel_weights(gdf, config)
            elif config.method == "adaptive":
                weights = self._adaptive_weights(gdf, config)
            else:
                raise ValueError(f"Unknown weights method: {config.method}")

            # A nearest-neighbor link need not be reciprocal.
            if config.method != "knn":
                weights = (weights + weights.T) / 2

            # Apply threshold if specified
            if config.threshold is not None:
                weights = np.where(weights < config.threshold, 0, weights)

            # Apply standardization
            weights = self._standardize_weights(weights, config.standardization)

            # Store in cache
            cache_key = self._get_weights_cache_key(config)
            self.spatial_weights_cache[cache_key] = weights

            return weights

        except Exception as e:
            self.logger.error(f"Error constructing spatial weights: {str(e)}")
            raise

    def _contiguity_weights(
        self, gdf: gpd.GeoDataFrame, config: SpatialWeightsConfig
    ) -> np.ndarray:
        """Construct contiguity-based weights matrix."""
        n = len(gdf)
        weights = np.zeros((n, n))
        contiguity_type = config.parameters.get("type", "queen")

        for i in range(n):
            for j in range(i + 1, n):
                geom_i, geom_j = gdf.geometry.iloc[i], gdf.geometry.iloc[j]

                if contiguity_type == "queen":
                    is_neighbor = geom_i.touches(geom_j) or geom_i.intersects(geom_j)
                else:  # rook
                    shared_boundary = geom_i.boundary.intersection(geom_j.boundary)
                    is_neighbor = shared_boundary.length > 0

                if is_neighbor:
                    weights[i, j] = 1
                    weights[j, i] = 1

        return weights

    def _distance_weights(
        self, gdf: gpd.GeoDataFrame, config: SpatialWeightsConfig
    ) -> np.ndarray:
        """Construct distance-based weights matrix."""
        n = len(gdf)
        weights = np.zeros((n, n))

        # Calculate centroids
        centroids = np.array(
            [[geom.centroid.x, geom.centroid.y] for geom in gdf.geometry]
        )

        # Distance decay parameters
        threshold = config.parameters.get("threshold", float("inf"))
        decay_type = config.parameters.get(
            "decay", "binary"
        )  # 'binary', 'exponential', 'power'

        for i in range(n):
            distances = cdist(centroids[i : i + 1], centroids)[0]

            if decay_type == "binary":
                weights[i] = (distances <= threshold) & (distances > 0)
            elif decay_type == "exponential":
                bandwidth = config.parameters.get("bandwidth", 1.0)
                weights[i] = np.exp(-distances / bandwidth) * (distances <= threshold)
            elif decay_type == "power":
                power = config.parameters.get("power", -2.0)
                weights[i] = np.power(distances + 1e-10, power) * (
                    distances <= threshold
                )

        return weights

    def _knn_weights(
        self, gdf: gpd.GeoDataFrame, config: SpatialWeightsConfig
    ) -> np.ndarray:
        """Construct k-nearest neighbors weights matrix."""
        n = len(gdf)
        weights = np.zeros((n, n))
        k = config.parameters.get("k", 5)
        if not isinstance(k, (int, np.integer)) or k < 1:
            raise ValueError("k must be a positive integer")
        k = min(k, n - 1)

        centroids = np.array(
            [[geom.centroid.x, geom.centroid.y] for geom in gdf.geometry]
        )
        distances = squareform(pdist(centroids))

        # Coincident centroids can tie at zero. Exclude self explicitly and
        # resolve equal distances by original row order.
        np.fill_diagonal(distances, np.inf)
        for i in range(n):
            nearest_indices = np.argsort(distances[i], kind="stable")[:k]
            weights[i, nearest_indices] = 1

        return weights

    def _kernel_weights(
        self, gdf: gpd.GeoDataFrame, config: SpatialWeightsConfig
    ) -> np.ndarray:
        """Construct kernel-based weights matrix."""
        n = len(gdf)
        weights = np.zeros((n, n))

        centroids = np.array(
            [[geom.centroid.x, geom.centroid.y] for geom in gdf.geometry]
        )
        distances = squareform(pdist(centroids))

        # Kernel parameters
        kernel_type = config.parameters.get("kernel", "gaussian")
        bandwidth = config.parameters.get("bandwidth", 1.0)

        for i in range(n):
            if kernel_type == "gaussian":
                weights[i] = np.exp(-(distances[i] ** 2) / (2 * bandwidth**2))
            elif kernel_type == "epanechnikov":
                h = distances[i] / bandwidth
                weights[i] = np.where(h <= 1, 0.75 * (1 - h**2), 0)
            elif kernel_type == "tricube":
                h = distances[i] / bandwidth
                weights[i] = np.where(h <= 1, (70 / 81) * (1 - h**3) ** 3, 0)

        return weights

    def _adaptive_weights(
        self, gdf: gpd.GeoDataFrame, config: SpatialWeightsConfig
    ) -> np.ndarray:
        """Construct adaptive bandwidth weights matrix."""
        n = len(gdf)
        weights = np.zeros((n, n))

        centroids = np.array(
            [[geom.centroid.x, geom.centroid.y] for geom in gdf.geometry]
        )
        distances = squareform(pdist(centroids))

        # Adaptive bandwidth based on k-th nearest neighbor
        k = config.parameters.get("k", 10)

        for i in range(n):
            # Find k-th nearest neighbor distance
            sorted_distances = np.sort(distances[i])
            adaptive_bandwidth = sorted_distances[k] if k < n else sorted_distances[-1]

            # Apply Gaussian kernel with adaptive bandwidth
            weights[i] = np.exp(-(distances[i] ** 2) / (2 * adaptive_bandwidth**2))

        return weights

    def _standardize_weights(self, weights: np.ndarray, method: str) -> np.ndarray:
        """Standardize spatial weights matrix."""
        if method == "row":
            row_sums = weights.sum(axis=1, keepdims=True)
            row_sums = np.where(row_sums == 0, 1, row_sums)  # Avoid division by zero
            return cast(np.ndarray, weights / row_sums)
        elif method == "col":
            col_sums = weights.sum(axis=0, keepdims=True)
            col_sums = np.where(col_sums == 0, 1, col_sums)  # Avoid division by zero
            return cast(np.ndarray, weights / col_sums)
        elif method == "none":
            return weights
        else:
            raise ValueError(f"Unknown standardization method: {method}")

    def _get_weights_cache_key(self, config: SpatialWeightsConfig) -> str:
        """Generate cache key for spatial weights."""
        params_str = str(sorted(config.parameters.items()))
        return f"{config.method}_{config.standardization}_{hash(params_str)}"

    def fit(
        self,
        X: np.ndarray,
        y: np.ndarray,
        W: np.ndarray | None = None,
        model_type: str = "sar",
    ) -> "SpatialEconometricsEngine":
        """
        Fit spatial econometric model (sklearn-compatible interface).

        Args:
            X: Feature matrix
            y: Target variable
            W: Square spatial weights matrix in observation order
            model_type: Type of spatial model ('sar', 'sem', 'sdm', 'sac')

        Returns:
            Self for method chaining. The fitted EconometricResults are
            available as results_ and a copy of the weights as weights_.
            For aliased columns, coefficients retain the minimum-norm
            representation. See convergence_info["estimable_coefficients"]
            for individually identifiable effects. Their standard errors
            are approximate. Unavailable inference is marked with NaN.

            SAR, SDM and SEM constrain |rho| or |lambda| to at most
            0.999 / max(1, min(||W||_1, ||W||_inf)). These conservative
            bounds preserve the units of the supplied weights. A flat
            profile, distinct tied maxima or zero innovation variance
            (including at the outer stability limits before the 0.999 cap)
            trigger an OLS fallback with a warning.
        """
        if W is None:
            raise ValueError("Spatial weights matrix W is required")
        X, y, W = (np.asarray(a, dtype=float) for a in (X, y, W))
        if X.ndim != 2 or not X.shape[1] or len(X) < 2:
            raise ValueError("Expected a design with at least two observations")
        if y.shape == (len(X), 1):
            y = y[:, 0]
        if y.shape != (len(X),):
            raise ValueError("Expected one response per observation")
        if W.shape != (len(X), len(X)):
            raise ValueError("Spatial weights matrix must match the observations")
        if not all(np.isfinite(a).all() for a in (X, y, W)):
            raise ValueError("Features, response and spatial weights must be finite")

        # Add intercept if not present
        if not np.allclose(X[:, 0], 1):
            X = np.column_stack([np.ones(len(X)), X])

        # Fit the specified model
        if model_type == "sar":
            results = self._fit_sar_model(y, X, W)
        elif model_type == "sem":
            results = self._fit_sem_model(y, X, W)
        elif model_type == "sdm":
            results = self._fit_sdm_model(y, X, W)
        elif model_type == "sac":
            results = self._fit_sac_model(y, X, W)
        else:
            raise ValueError(f"Unknown model type: {model_type}")

        # Publish fitted state together only after successful estimation.
        self.model_type = model_type
        self.weights_ = W.copy()
        self._design_width = X.shape[1]
        info = results.convergence_info or {}
        self._null_basis = np.asarray(info.get("regression_null_space", []))
        self.results_ = results
        self.coefficients_ = results.coefficients
        self.fitted_values = results.fitted_values
        self.residuals = results.residuals
        self.is_fitted = True

        return self

    def predict(self, X: np.ndarray, W: np.ndarray | None = None) -> np.ndarray:
        """
        Make predictions using fitted spatial model (sklearn-compatible).

        Args:
            X: Feature matrix for prediction
            W: Spatial weights matrix. Omit for observations in the original
                order. SEM predictions do not depend on the error weights.

        Returns:
            Predicted values

        Raises:
            ValueError: If the new design would require separating effects
                that were aliased in training, including lagged effects.
        """
        if not self.is_fitted:
            raise ValueError("Model must be fitted before making predictions")

        # Infer the intercept from fitted dimensions. A new predictor can
        # happen to equal one in every prediction row.
        X = np.asarray(X, dtype=float)
        if X.ndim != 2:
            raise ValueError("Prediction features must be a two-dimensional matrix")
        if X.shape[1] == self._design_width - 1:
            X = np.column_stack([np.ones(len(X)), X])
        elif X.shape[1] != self._design_width or not np.allclose(X[:, 0], 1):
            raise ValueError("Prediction features must match the fitted design")

        if not np.isfinite(X).all():
            raise ValueError("Prediction features must be finite")
        if self.model_type != "sdm":
            self._check_estimable_prediction(X)
        if self.model_type == "sem":
            # Lambda describes the error process, not the conditional mean.
            return cast(np.ndarray, X @ self.coefficients_[:-1])

        W = self.weights_ if W is None else np.asarray(W, dtype=float)
        if W.shape != (len(X), len(X)):
            raise ValueError("Provide spatial weights matching the prediction rows")
        if not np.isfinite(W).all():
            raise ValueError("Prediction weights must be finite")

        if self.model_type == "sar":
            return self._predict_sar(X, W)
        elif self.model_type == "sdm":
            return self._predict_sdm(X, W)
        elif self.model_type == "sac":
            return self._predict_sac(X, W)
        else:
            return cast(np.ndarray, X @ self.coefficients_)

    def _check_estimable_prediction(self, design: np.ndarray) -> None:
        """A mean is unique only when its design annihilates every alias."""
        if self._null_basis.size:
            error = np.linalg.norm(design @ self._null_basis.T, axis=1)
            scale = np.maximum(1.0, np.linalg.norm(design, axis=1))
            tol = 10 * np.finfo(float).eps * max(len(self.weights_), design.shape[1])
            if np.any(error > tol * scale):
                raise ValueError("Prediction requires non-estimable regression effects")

    def _fit_sar_model(
        self, y: np.ndarray, X: np.ndarray, W: np.ndarray
    ) -> EconometricResults:
        """Fit Spatial Autoregressive (SAR) model."""
        return self._fit_spatial_profile(y, X, W, model="sar")

    def _fit_sem_model(
        self, y: np.ndarray, X: np.ndarray, W: np.ndarray
    ) -> EconometricResults:
        """Fit Spatial Error Model (SEM)."""
        return self._fit_spatial_profile(y, X, W, model="sem")

    def _fit_spatial_profile(
        self, y: np.ndarray, X: np.ndarray, W: np.ndarray, *, model: str
    ) -> EconometricResults:
        """Concentrate out beta and the innovation variance at each trial."""
        n = len(y)
        error_model = model == "sem"
        identity = np.eye(n)
        inverse, estimable, rank, null_basis = _design_inverse(X)
        # Each induced norm bounds the spectral radius, including for
        # signed or directed weights. Optimize theta with parameter =
        # theta * limit so the filter is invertible throughout the search.
        # The SDM design still contains the original (unscaled) WX.
        graph_norm = min(np.linalg.norm(W, 1), np.linalg.norm(W, np.inf))
        if not np.isfinite(graph_norm):
            raise ValueError("Spatial weight sums must be finite")
        limit = 1.0 / max(1.0, float(graph_norm))
        feedback = W * limit if limit < 1.0 else W
        Wy = feedback @ y
        WX = feedback @ X if error_model else None
        scale = np.finfo(float).eps * max(X.shape)

        def regression(theta: float) -> tuple[np.ndarray, np.ndarray, float]:
            # SAR filters only y. SEM filters the entire regression, giving
            # innovations (I - lambda W)(y - X beta) even for asymmetric W.
            response = y - theta * Wy
            if WX is None:
                design = X
                beta = inverse @ response
            else:
                design = X - theta * WX
                beta = np.linalg.lstsq(design, response, rcond=None)[0]
            innovations = response - design @ beta
            sigma2 = float(innovations @ innovations) / n
            if np.linalg.norm(innovations) <= scale * np.linalg.norm(response):
                sigma2 = 0.0  # No finite Gaussian MLE.
            return beta, innovations, sigma2

        def profile(theta: float) -> tuple[float, float]:
            beta, innovations, sigma2 = regression(theta)
            factors = 1 - theta * spectrum
            if np.any(factors == 0):
                return -np.inf, np.nan  # Singular filter
            if sigma2 == 0:
                return np.inf, np.nan
            log_det = np.log(np.abs(factors)).sum()
            ll = log_det - 0.5 * n * (np.log(2 * np.pi * sigma2) + 1)
            # For F = feedback the derivative is -tr((I - theta F)^-1 F).
            # Orthogonality to the fitted design cancels d(beta)/d(parameter)
            # from the derivative of the minimized innovation sum of squares.
            lag = Wy if WX is None else Wy - WX @ beta
            derivative = (innovations @ lag) / sigma2 - (spectrum / factors).real.sum()
            return float(ll), float(derivative)

        if np.array_equal(W, W[0, 0] * identity):
            theta, converged = 0.0, False
            message = "Spatial dependence is unidentified for scalar identity weights"
        elif any(
            np.linalg.norm(regression(edge)[1]) <= scale * np.linalg.norm(y)
            for edge in (-1.0, 1.0)
        ):
            # At a singular endpoint a collapsing innovation variance can
            # dominate the determinant. The numerical cap would hide this.
            theta, converged = 0.0, False
            message = "No finite profile maximum at zero innovation variance"
        else:
            # For a lag model the innovation RSS is quadratic in rho. Add
            # its vertex so a narrow peak cannot hide between mesh points.
            vertex = 0.0
            if not error_model:
                residual = y - X @ (inverse @ y)
                lag = Wy - X @ (inverse @ Wy)
                if lag @ lag > 0:
                    vertex = float((residual @ lag) / (lag @ lag))
            # Factor the determinant once for the adaptive search. Conjugate
            # eigenvalues contribute real log-magnitudes on directed graphs.
            spectrum = np.linalg.eigvals(feedback)
            theta, converged, message = _maximize_profile(
                profile, self.tolerance, self.max_iter, vertex
            )
        beta, _, sigma2 = regression(theta)
        parameter = theta * limit
        ll = None
        if converged:
            # Check the full filter using pivoted LU. On some Accelerate
            # builds slogdet raises floating-point warnings even for I_50.
            # Row swaps only affect the sign, which drops out of log |det|.
            lu, _, info = dgetrf(identity - parameter * W)
            log_det = np.log(np.abs(lu.diagonal())).sum() if info == 0 else -np.inf
            if not np.isfinite(log_det) or not 0 < sigma2 < np.inf:
                converged, message = False, "No finite profile maximum"
                parameter = 0.0
                beta, _, sigma2 = regression(parameter)
            else:
                ll = float(log_det - 0.5 * n * (np.log(2 * np.pi * sigma2) + 1))
        if not converged:
            warnings.warn(f"{model.upper()} using OLS: {message}", stacklevel=2)

        fitted_values = X @ beta
        if not error_model:
            fitted_values = np.linalg.solve(identity - parameter * W, fitted_values)
        residuals = y - fitted_values
        tss = np.sum((y - np.mean(y)) ** 2)
        r_squared = 1 - np.sum(residuals**2) / tss if tss > 0 else 0.0
        n_params = rank + 2  # regression rank, spatial parameter, variance
        if not converged:
            # For an actual OLS fallback use the residual degrees of
            # freedom. An exact fit has no usable variance estimate.
            sigma2 = (
                float(residuals @ residuals) / (n - rank)
                if n > rank and sigma2 > 0
                else np.nan
            )
        se, t, p = _coefficient_statistics(beta, sigma2, inverse, estimable, rank)
        # Preserve the public coefficient order and minimum-norm solution.
        # The OLS approximation does not estimate uncertainty for rho/lambda.
        pos = len(beta) if error_model else 0
        diagnostics = None
        if not error_model:
            diagnostics = {
                "morans_i_residuals": self.spatial_diagnostics(residuals, W)[
                    "morans_i"
                ],
                "spatial_rho": parameter,
                "converged": converged,
            }
        return EconometricResults(
            coefficients=np.insert(beta, pos, parameter),
            standard_errors=np.insert(se, pos, np.nan),
            t_statistics=np.insert(t, pos, np.nan),
            p_values=np.insert(p, pos, np.nan),
            r_squared=r_squared,
            log_likelihood=ll,
            aic=2 * n_params - 2 * ll if ll is not None else np.nan,
            bic=n_params * np.log(n) - 2 * ll if ll is not None else np.nan,
            spatial_diagnostics=diagnostics,
            model_type=model,
            residuals=residuals,
            fitted_values=fitted_values,
            convergence_info={
                "success": converged,
                "message": message,
                "spatial_parameter_bounds": (
                    -_PROFILE_CAP * limit,
                    _PROFILE_CAP * limit,
                ),
                "design_rank": rank,
                "estimable_coefficients": np.insert(estimable, pos, converged).tolist(),
                "regression_null_space": null_basis.tolist(),
                "covariance": (
                    "Approximate OLS-style covariance ignores spatial dependence. "
                    "Inference is unavailable for the spatial parameter and "
                    "for non-estimable regression coefficients."
                ),
            },
        )

    def _fit_sdm_model(
        self, y: np.ndarray, X: np.ndarray, W: np.ndarray
    ) -> EconometricResults:
        """Fit Spatial Durbin Model (SDM)."""
        # SDM is SAR with spatially lagged X variables
        WX = W @ X
        X_sdm = np.column_stack([X, WX])

        return self._fit_spatial_profile(y, X_sdm, W, model="sdm")

    def _fit_sac_model(
        self, y: np.ndarray, X: np.ndarray, W: np.ndarray
    ) -> EconometricResults:
        """Fit Spatial Autoregressive Combined (SAC) model.

        SAC combines a spatial lag with a spatially autoregressive error
        process:

            y = rho * W * y + X * beta + u,   u = lambda * W * u + eps

        Estimated by full maximum likelihood over
        (rho, beta, lambda, sigma2). The returned coefficient vector is
        [rho, beta_1..beta_k, lambda].
        """
        n, k = X.shape

        def sac_log_likelihood(params: np.ndarray) -> float:
            """SAC model log-likelihood function."""
            rho = params[0]
            beta = params[1 : k + 1]
            lambda_param = params[k + 1]
            sigma2 = params[k + 2]

            if abs(rho) >= 1 or abs(lambda_param) >= 1:
                return 1e10

            try:
                A = np.eye(n) - rho * W
                B = np.eye(n) - lambda_param * W
                u = A @ y - X @ beta
                e = B @ u

                ll = (
                    -0.5 * n * np.log(2 * np.pi * sigma2)
                    + np.log(np.linalg.det(A))
                    + np.log(np.linalg.det(B))
                    - 0.5 * (e.T @ e) / sigma2
                )
                return float(-ll)
            except Exception:
                return 1e10

        # Initial estimates from OLS
        inverse, estimable, rank, null_basis = _design_inverse(X)
        beta_ols = inverse @ y
        residuals_ols = y - X @ beta_ols
        sigma2_ols = np.sum(residuals_ols**2) / n

        initial_params = np.concatenate([[0.1], beta_ols, [0.1], [sigma2_ols]])

        bounds = (
            [(-0.999, 0.999)]
            + [(-np.inf, np.inf)] * k
            + [(-0.999, 0.999), (1e-10, np.inf)]
        )

        if np.array_equal(W, W[0, 0] * np.eye(n)):
            result = None
            message = "Spatial dependence is unidentified for scalar identity weights"
        else:
            result = optimize.minimize(
                sac_log_likelihood,
                initial_params,
                method=self.method,
                bounds=bounds,
                options={"maxiter": self.max_iter, "ftol": self.tolerance},
            )
            message = result.message
        if result is not None and result.success:
            converged = True
            log_likelihood = -float(result.fun)
            rho = result.x[0]
            beta = result.x[1 : k + 1]
            lambda_param = result.x[k + 1]
            sigma2 = result.x[k + 2]
        else:
            warnings.warn(f"SAC using OLS: {message}", stacklevel=2)
            converged = False
            log_likelihood = None
            rho, beta, lambda_param = 0.0, beta_ols, 0.0
            sigma2 = sigma2_ols * n / (n - rank) if n > rank else np.nan

        # Conditional mean: E[y] = (I - rho*W)^{-1} X beta
        A = np.eye(n) - rho * W
        fitted_values = np.linalg.solve(A, X @ beta)
        residuals = y - fitted_values

        # Simplified covariance: OLS-style sigma2 * inv(X'X) ignoring the
        # spatial dependence induced by rho and lambda. Standard errors and
        # p-values are therefore approximate; see convergence_info["covariance"].
        se, t, p = _coefficient_statistics(beta, sigma2, inverse, estimable, rank)

        # R-squared
        y_mean = np.mean(y)
        tss = np.sum((y - y_mean) ** 2)
        rss = np.sum(residuals**2)
        r_squared = 1 - rss / tss if tss > 0 else 0

        return EconometricResults(
            coefficients=np.concatenate([[rho], beta, [lambda_param]]),
            standard_errors=np.r_[np.nan, se, np.nan],
            t_statistics=np.r_[np.nan, t, np.nan],
            p_values=np.r_[np.nan, p, np.nan],
            r_squared=r_squared,
            log_likelihood=log_likelihood,
            spatial_diagnostics={
                "spatial_rho": float(rho),
                "spatial_lambda": float(lambda_param),
                "converged": converged,
            },
            model_type="sac",
            residuals=residuals,
            fitted_values=fitted_values,
            convergence_info={
                "success": converged,
                "message": message,
                "design_rank": rank,
                "regression_null_space": null_basis.tolist(),
                "estimable_coefficients": [converged, *estimable.tolist(), converged],
                "covariance": (
                    "Approximate OLS-style covariance ignores spatial dependence. "
                    "Inference is unavailable for rho, lambda and non-estimable "
                    "regression coefficients."
                ),
            },
        )

    def _predict_sar(self, X: np.ndarray, W: np.ndarray) -> np.ndarray:
        """Make predictions for SAR model."""
        if W is None:
            raise ValueError("Spatial weights matrix required for SAR prediction")

        rho = self.coefficients_[0]
        beta = self.coefficients_[1:]

        # Solve: y = rho * W * y + X * beta
        # Rearranged: y - rho * W * y = X * beta
        # (I - rho * W) * y = X * beta
        S = np.eye(len(X)) - rho * W
        return np.linalg.solve(S, X @ beta)

    def _predict_sdm(self, X: np.ndarray, W: np.ndarray) -> np.ndarray:
        """Make predictions for SDM model."""
        if W is None:
            raise ValueError("Spatial weights matrix required for SDM prediction")

        # SDM coefficients: [rho, beta_X, beta_WX]
        rho = self.coefficients_[0]
        WX = W @ X
        X_sdm = np.column_stack([X, WX])
        self._check_estimable_prediction(X_sdm)

        S = np.eye(len(X)) - rho * W
        return np.linalg.solve(S, X_sdm @ self.coefficients_[1:])

    def _predict_sac(self, X: np.ndarray, W: np.ndarray) -> np.ndarray:
        """Make predictions for SAC model.

        The SAC conditional mean is E[y] = (I - rho*W)^{-1} X beta. The
        spatially autoregressive error process (lambda) has zero mean and
        does not enter the conditional expectation.
        """
        if W is None:
            raise ValueError("Spatial weights matrix required for SAC prediction")

        rho = self.coefficients_[0]
        beta = self.coefficients_[1:-1]

        S = np.eye(len(X)) - rho * W
        return np.linalg.solve(S, X @ beta)

    def _lm_lag_test(self, y: np.ndarray, X: np.ndarray, W: np.ndarray) -> float:
        """Lagrange Multiplier test for spatial lag dependence."""
        n = len(y)

        # OLS regression
        beta_ols = np.linalg.lstsq(X, y, rcond=None)[0]
        residuals = y - X @ beta_ols
        sigma2 = np.sum(residuals**2) / n

        # Test statistic
        wy = W @ y
        m = wy - X @ np.linalg.lstsq(X, wy, rcond=None)[0]
        lm_lag = (residuals.T @ m) ** 2 / (sigma2 * (m.T @ m))

        return float(lm_lag)

    def _lm_error_test(self, y: np.ndarray, X: np.ndarray, W: np.ndarray) -> float:
        """Lagrange Multiplier test for spatial error dependence."""
        n = len(y)

        # OLS regression
        beta_ols = np.linalg.lstsq(X, y, rcond=None)[0]
        residuals = y - X @ beta_ols
        sigma2 = np.sum(residuals**2) / n

        # Test statistic
        we = W @ residuals
        lm_error = (residuals.T @ we) ** 2 / (sigma2 * np.trace(W.T @ W + W @ W))

        return float(lm_error)

    def score(
        self, X: np.ndarray, y: np.ndarray, sample_weight: np.ndarray | None = None
    ) -> float:
        """Return the coefficient of determination R^2 of the prediction (sklearn-compatible)."""
        y_pred = self.predict(X)
        return float(r2_score(y, y_pred, sample_weight=sample_weight))

    def get_params(self, deep: bool = True) -> dict[str, Any]:
        """Get parameters for this estimator (sklearn-compatible)."""
        return {
            "config": self.config,
            "max_iter": self.max_iter,
            "tolerance": self.tolerance,
            "method": self.method,
            "verbose": self.verbose,
        }

    def set_params(self, **params: Any) -> "SpatialEconometricsEngine":
        """Set parameters for this estimator (sklearn-compatible)."""
        for key, value in params.items():
            if hasattr(self, key):
                setattr(self, key, value)
            elif key in self.config:
                self.config[key] = value
            else:
                raise ValueError(f"Unknown parameter: {key}")
        return self

    def geographically_weighted_regression(
        self,
        y: np.ndarray,
        X: np.ndarray,
        coordinates: np.ndarray,
        bandwidth: float | None = None,
    ) -> dict[str, Any]:
        """
        Perform Geographically Weighted Regression (GWR).

        Args:
            y: Dependent variable
            X: Independent variables matrix
            coordinates: Spatial coordinates for observations. For integer
                coordinates, the span of each axis must be at most 2**53
                to preserve unit differences after centering.
            bandwidth: Bandwidth for spatial kernel (auto-selected if None)

        Returns:
            Dictionary with local coefficients and diagnostics. Standard
            errors use the local weighted residual variance with a leverage
            correction. Non-estimable local coefficients and their errors
            are NaN. Without residual degrees of freedom all local errors
            are NaN, even for estimable effects.
        """
        n = len(y)
        k = X.shape[1]

        # Center each integer axis exactly before converting to float. Large
        # absolute coordinates can be only one unit apart. Python integers
        # avoid wrapping both signed and unsigned fixed-width differences.
        sites = np.asarray(coordinates)
        if sites.dtype.kind in "iu" and sites.size:
            exact = sites.astype(object)
            offsets = exact - exact.min(axis=0)
            if np.any(offsets > 2**53):
                raise ValueError("integer coordinate span exceeds exact float64 range")
            sites = offsets
        sites = np.asarray(sites, dtype=float)
        if bandwidth is None:
            bandwidth = self._select_gwr_bandwidth(y, X, sites)
        if not bandwidth > 0:
            raise ValueError("GWR bandwidth must be positive")

        local_coefficients = np.zeros((n, k))
        local_standard_errors = np.full((n, k), np.nan)
        local_r_squared = np.zeros(n)
        local_residuals = np.zeros(n)

        for i in range(n):
            offsets = (sites - sites[i]) / bandwidth
            weights = np.exp(-np.sum(offsets**2, axis=1))

            # C maps y to the local WLS coefficients. Factor the weighted
            # design directly to avoid squaring its condition number.
            root_w = np.sqrt(weights)
            inverse, estimable, rank, _ = _design_inverse(root_w[:, None] * X)
            C = inverse * root_w
            beta_i = C @ y

            # Fitted values are unique even if individual coefficients are
            # not. Use the minimum-norm fit for residuals only in that case.
            local_coefficients[i] = np.where(estimable, beta_i, np.nan)

            # For H = X C, E[RSS] = sigma2 * tr(W (I - H)). With uniform
            # weights this recovers the usual OLS divisor n - rank(X).
            residuals_i = y - X @ beta_i
            rss = np.sum(weights * residuals_i**2)
            leverage = np.einsum("ij,ji->i", X, C)
            residual_df = weights @ (1.0 - leverage)
            weights_sum = np.sum(weights)
            if (
                np.count_nonzero(weights) > rank
                and residual_df > np.finfo(float).eps * max(n, k) * weights_sum
            ):
                sigma2 = rss / residual_df
                # Diagonal of sigma2 C C' without forming a dense n x n W.
                local_standard_errors[i, estimable] = np.sqrt(
                    sigma2 * np.sum(C[estimable] ** 2, axis=1)
                )

            # Local R-squared
            y_weighted_mean = np.sum(weights * y) / weights_sum

            tss = np.sum(weights * (y - y_weighted_mean) ** 2)
            local_r_squared[i] = 1 - rss / tss if tss > 0 else 0

            # Store residuals for location i
            local_residuals[i] = residuals_i[i]

        return {
            "local_coefficients": local_coefficients,
            "local_standard_errors": local_standard_errors,
            "local_r_squared": local_r_squared,
            "local_residuals": local_residuals,
            "bandwidth": bandwidth,
            "coordinates": coordinates,
        }

    def _select_gwr_bandwidth(
        self, y: np.ndarray, X: np.ndarray, coordinates: np.ndarray
    ) -> float:
        """Select optimal bandwidth for GWR using cross-validation."""
        distances = pdist(coordinates)
        distances = distances[distances > 0]
        if not distances.size:
            return np.inf  # All sites coincide, hence uniform weights.
        min_dist, max_dist = np.min(distances), np.max(distances)

        # Test range of bandwidths
        bandwidths = np.linspace(min_dist, max_dist, 10)
        cv_scores = []

        for bw in bandwidths:
            cv_score: float = 0
            n = len(y)

            for i in range(n):
                # Leave-one-out cross validation
                y_train = np.delete(y, i)
                X_train = np.delete(X, i, axis=0)
                coord_train = np.delete(coordinates, i, axis=0)

                # Predict for observation i
                offsets = (coord_train - coordinates[i]) / bw
                weights = np.exp(-np.sum(offsets**2, axis=1))

                root_w = np.sqrt(weights)
                beta = np.linalg.lstsq(
                    X_train * root_w[:, None], y_train * root_w, rcond=None
                )[0]
                cv_score += (y[i] - X[i] @ beta) ** 2

            cv_scores.append(cv_score / n)

        optimal_bandwidth = bandwidths[np.argmin(cv_scores)]
        return float(optimal_bandwidth)

    def spatial_diagnostics(
        self, residuals: np.ndarray, W: np.ndarray
    ) -> dict[str, float]:
        """
        Comprehensive spatial diagnostic tests.

        Args:
            residuals: Model residuals
            W: Spatial weights matrix

        Returns:
            Moran's I and Geary's C exclude self-weights. Both are reported
            as zero for constant residuals or no neighbors. The randomization
            test reports z=0 and p=1 if its variance is unavailable (including
            samples with fewer than four observations).
        """
        residuals = np.asarray(residuals, dtype=float).ravel()
        W = np.asarray(W, dtype=float)
        n = len(residuals)
        if n < 2 or W.shape != (n, n):
            raise ValueError("Spatial weights must match at least two residuals")

        # Retain the supplied diagonal for Getis-Ord G*, which includes self.
        neighbors = W.copy()
        np.fill_diagonal(neighbors, 0.0)
        s0 = float(neighbors.sum())
        # Subtract a common origin first so a constant non-binary float
        # (e.g., six copies of 0.1) centers to exact zeros.
        z = residuals - residuals[0]
        z -= np.mean(z)
        residual_ss = float(z @ z)
        expected_i = -1.0 / (n - 1)
        morans_i = geary_c = z_morans = 0.0
        if residual_ss > 0 and s0 != 0:
            morans_i = n * (z @ neighbors @ z) / (s0 * residual_ss)
            differences = z[:, None] - z[None, :]
            geary_c = (
                (n - 1) * np.sum(neighbors * differences**2) / (2 * s0 * residual_ss)
            )

            if n >= 4:
                # Cliff & Ord randomization variance, including kurtosis.
                # S1 and S2 allow asymmetric (e.g., directed k-NN) weights.
                s1 = 0.5 * np.sum((neighbors + neighbors.T) ** 2)
                s2 = np.sum((neighbors.sum(axis=1) + neighbors.sum(axis=0)) ** 2)
                b2 = n * np.sum(z**4) / residual_ss**2
                numerator = n * ((n**2 - 3 * n + 3) * s1 - n * s2 + 3 * s0**2)
                numerator -= b2 * ((n**2 - n) * s1 - 2 * n * s2 + 6 * s0**2)
                denominator = (n - 1) * (n - 2) * (n - 3) * s0**2
                variance_i = numerator / denominator - expected_i**2
                if variance_i > 0:
                    z_morans = (morans_i - expected_i) / np.sqrt(variance_i)
        p_morans = 2 * stats.norm.sf(abs(z_morans))

        # Getis-Ord G_i* statistic, standardized as a z-score (Getis & Ord 1992).
        # For each location i:
        #
        #   G_i* = sum_j w_ij * x_j,   E[G_i*] = W_i * x_bar
        #   Z(G_i*) = (G_i* - W_i * x_bar) / (S * sqrt((n * sum_j w_ij^2 - W_i^2) / (n - 1)))
        #
        # with x_bar = sum(x)/n and S = sqrt(sum(x^2)/n - x_bar^2). The
        # diagnostic reports the maximum |Z| across locations (hotspot/coldspot
        # magnitude).
        s_scale = np.sqrt(residual_ss / n)
        w_row_sums = np.sum(W, axis=1)
        w_row_sq_sums = np.sum(W**2, axis=1)
        denom = s_scale * np.sqrt(
            np.maximum(n * w_row_sq_sums - w_row_sums**2, 0.0) / (n - 1)
        )
        with np.errstate(divide="ignore", invalid="ignore"):
            z_g_star = np.where(
                denom > 0,
                (W @ z) / denom,
                0.0,
            )
        g_stat = float(np.max(np.abs(z_g_star)))

        return {
            "morans_i": float(morans_i),
            "expected_morans_i": float(expected_i),
            "z_morans": float(z_morans),
            "p_value_morans": float(p_morans),
            "significant_autocorr": bool(p_morans < 0.05),
            "geary_c": float(geary_c),
            "getis_ord_g_star_z": g_stat,
        }

    def cross_validate_spatial_model(
        self,
        X: np.ndarray,
        y: np.ndarray,
        W: np.ndarray,
        cv_folds: int = 5,
        model_type: str = "sar",
        rng: np.random.Generator | None = None,
    ) -> dict[str, Any]:
        """
        Perform cross-validation for spatial models.

        Args:
            X: Feature matrix
            y: Target variable
            W: Spatial weights matrix
            cv_folds: Number of cross-validation folds
            model_type: Type of spatial model
            rng: Optional random generator for fold shuffling. When omitted,
                a fixed-seed generator is used so folds are reproducible by
                default.

        Returns:
            Cross-validation results
        """
        n = len(y)
        fold_size = n // cv_folds

        cv_scores = []
        predictions = np.zeros(n)
        indices = resolve_rng(rng).permutation(n)

        for fold in range(cv_folds):
            # Create train/test split
            test_indices = indices[fold * fold_size : (fold + 1) * fold_size]
            train_indices = np.setdiff1d(indices, test_indices)

            X_train, X_test = X[train_indices], X[test_indices]
            y_train, y_test = y[train_indices], y[test_indices]
            W_train = W[np.ix_(train_indices, train_indices)]
            W_test = W[np.ix_(test_indices, test_indices)]

            # Fit model on training data
            model = SpatialEconometricsEngine(self.config)
            model.fit(X_train, y_train, W_train, model_type)

            # Predict on test data
            y_pred = model.predict(X_test, W_test)

            # Calculate score
            mse = mean_squared_error(y_test, y_pred)
            cv_scores.append(mse)
            predictions[test_indices] = y_pred

        return {
            "cv_scores": cv_scores,
            "mean_cv_score": np.mean(cv_scores),
            "std_cv_score": np.std(cv_scores),
            "predictions": predictions,
            "r_squared_cv": r2_score(y, predictions),
        }
