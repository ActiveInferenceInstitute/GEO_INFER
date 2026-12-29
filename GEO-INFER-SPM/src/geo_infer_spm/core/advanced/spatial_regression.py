"""
Spatial Regression Models for SPM

This module implements spatial econometrics methods for SPM analysis,
providing models that account for spatial dependence and spatial heterogeneity.

Implemented Methods:
- Spatial Lag Model (SAR/SLX)
- Spatial Error Model (SEM)
- Spatial Durbin Model
- Geographically Weighted Regression (GWR)
- Spatial Filtering
- Local Indicators of Spatial Association (LISA)
"""

from collections.abc import Callable
from functools import cache
import numpy as np
from typing import Any, cast
from scipy import linalg, sparse
from scipy.optimize import brentq, minimize
import warnings

from ...models.data_models import SPMData, SPMResult, DesignMatrix

_DENSE_LAG_LIMIT = 256


def _sparse_lag_radius(block: sparse.csc_matrix, upper: float) -> float:
    """Tighten the induced norm on a large, unstandardized feedback block."""
    for axis in (0, 1):
        sums = np.asarray(block.sum(axis=axis)).ravel()
        if abs(sums[0]) == upper and np.all(sums == sums[0]):
            return upper  # The all-ones left or right eigenvector attains it.

    # For positive v the ratios |W|v/v enclose the Perron root of |W|.
    # Shifted inverse iteration (Noda) works even on periodic components.
    # The upper bound is a weighted infinity norm, also valid for signed W.
    n = block.shape[0]
    magnitude = abs(block)
    identity = sparse.eye(n, format="csc")
    v = np.ones(n)
    eps = np.finfo(float).eps
    tolerance = 64 * n * eps
    for _ in range(32):
        ratios = (magnitude @ v) / v
        upper = min(upper, float(ratios.max()))
        if upper <= 1 + tolerance:
            return upper
        if upper - ratios.min() <= tolerance * upper:
            if (block.data >= 0).all() or (block.data <= 0).all():
                return upper
            break
        shift = upper * (1 + np.sqrt(eps))
        v = sparse.linalg.splu(shift * identity - magnitude).solve(v)
        if not np.isfinite(v).all() or np.any(v <= 0):
            raise ArithmeticError("Could not bound the Perron root")
        v /= v.max()

    # Cancellation can give mixed-sign W a smaller radius than |W|. Keep
    # the bound only if a mode of W actually reaches it within tolerance.
    values = sparse.linalg.eigs(
        block,
        k=1,
        which="LM",
        v0=np.linspace(1.0, 2.0, n),
        return_eigenvectors=False,
        maxiter=512,
    )
    if not np.isfinite(values).all() or abs(abs(values[0]) - upper) > tolerance * upper:
        raise ArithmeticError("Could not resolve the spectral radius")
    return upper


def _lag_filter(
    weights: sparse.csc_matrix,
) -> tuple[sparse.csc_matrix, float, np.ndarray | None, bool]:
    """Scale the diagonal blocks of the spatial filter in the caller's units."""
    # A simultaneous permutation by strongly connected component makes W
    # block triangular. One-way links between blocks affect Wy and WX, but
    # neither the determinant nor the eigenvalues (including multiplicities).
    graph = weights.copy()
    graph.sum_duplicates()
    graph.eliminate_zeros()
    count, labels = sparse.csgraph.connected_components(
        graph, directed=True, connection="strong"
    )
    if count > 1:
        edges = graph.tocoo()
        edges.data[labels[edges.row] != labels[edges.col]] = 0
        edges.eliminate_zeros()
        graph = edges.tocsc()

    magnitude = abs(graph)
    rows, cols = np.zeros(count), np.zeros(count)
    np.maximum.at(rows, labels, np.asarray(magnitude.sum(axis=1)).ravel())
    np.maximum.at(cols, labels, np.asarray(magnitude.sum(axis=0)).ravel())
    bounds = np.minimum(rows, cols)
    if not np.isfinite(bounds).all():
        raise ValueError("Spatial weight sums must be finite")

    # Cap the dense workspace per block. If all blocks are small, one
    # spectrum replaces two solves per column at every score evaluation.
    sizes = np.bincount(labels)
    ends = np.cumsum(sizes)
    order = np.argsort(labels)
    spectrum = (
        graph.diagonal().astype(complex) if sizes.max() <= _DENSE_LAG_LIMIT else None
    )
    radius = max(1.0, float(bounds[sizes == 1].max(initial=0.0)))
    unresolved = 0.0
    for component in np.flatnonzero(sizes > 1):
        size, end = sizes[component], ends[component]
        upper = float(bounds[component])
        if spectrum is None and upper <= radius:
            continue
        sites = order[end - size : end]
        block = graph[:, sites][sites, :]
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                if size <= _DENSE_LAG_LIMIT:
                    values = np.linalg.eigvals(block.toarray())
                    if not np.isfinite(values).all():
                        raise ArithmeticError("Nonfinite spatial spectrum")
                    if spectrum is not None:
                        spectrum[sites] = values
                    estimate = float(np.max(np.abs(values)))
                    # Retain exact regular-graph bounds up to roundoff.
                    if upper - estimate > 64 * np.finfo(float).eps * size * upper:
                        upper = estimate
                elif upper > radius * (1 + 64 * size * np.finfo(float).eps):
                    upper = _sparse_lag_radius(block, upper)
        except (ArithmeticError, RuntimeError, np.linalg.LinAlgError):
            # An unresolved block only matters if its bound could narrow
            # the domain. Do not certify a maximum on a truncated interval.
            spectrum = None
            unresolved = max(unresolved, upper)
            continue
        radius = max(radius, upper)
    limit = 1.0 / max(radius, unresolved)
    if spectrum is not None:
        spectrum *= limit
    return graph * limit, limit, spectrum, unresolved <= radius


def _lag_trace_bounds(
    feedback: sparse.csc_matrix,
    identity: sparse.csc_matrix,
    theta: float,
    spectrum: np.ndarray | None,
) -> tuple[float, float, float, float]:
    """Mean traces of Z, Z² and bounds on max |z| and mean |z|² for z in spec(Z)."""
    n = feedback.shape[0]
    if theta == 0:
        # Short closed walks give these moments directly. In particular a
        # missing loop or two-cycle gives an exact zero without cancellation.
        trace = float(feedback.diagonal().sum())
        trace2 = float(feedback.multiply(feedback.T).sum())
        square = min(1.0, float(feedback.data @ feedback.data) / n)
        return trace / n, trace2 / n, 1.0, square
    block = 32
    if spectrum is not None:
        z = spectrum / (1 - theta * spectrum)
        magnitudes = np.abs(z)
        mean = float(z.real.mean())
        mean2 = float((z * z).real.mean())
        square = float(np.mean(magnitudes**2))
        # At a very flat peak, cancellation in both traces can amplify
        # eigenvalue roundoff in the root. Recompute from the original
        # filter when the solve fits in one block of right-hand sides.
        tol = np.sqrt(np.finfo(float).eps)
        if (
            n > block
            or abs(mean) >= tol * np.sqrt(square)
            or abs(mean2) >= tol * square
        ):
            return mean, mean2, float(magnitudes.max()), square
    # Z = (I - theta F)^-1 F. Block the dense right-hand sides to use
    # O(n) extra storage beyond the LU factors. The second solve gives Z².
    lu = sparse.linalg.splu(identity - theta * feedback)
    trace = trace2 = norm = frobenius2 = 0.0
    for start in range(0, n, block):
        columns = lu.solve(feedback[:, start : start + block].toarray())
        trace += columns.trace(offset=-start)
        trace2 += lu.solve(feedback @ columns).trace(offset=-start)
        norm = max(norm, np.abs(columns).sum(axis=0).max())
        frobenius2 += np.sum(columns**2)
    # |lambda(F)| <= 1, and the squared Frobenius norm bounds the sum of
    # squared eigenvalue magnitudes even for directed, nonnormal graphs.
    radius = min(norm, 1 / (1 - abs(theta)))
    return trace / n, trace2 / n, radius, min(radius**2, frobenius2 / n)


def _lag_interval_bound(
    log_likelihood: Callable[[float], float],
    errors: np.ndarray,
    vertex: float,
    left: float,
    right: float,
) -> tuple[float, float]:
    """Upper bound on the interval likelihood and exact minimum of its RSS."""
    # For |lambda| <= 1 and 0 <= s <= t <= 1, |1-t*lambda|/|1-s*lambda|
    # is at most (1+t)/(1+s). Reflect lambda on negative intervals. Bound
    # each factor from the endpoint nearer zero, or from zero if contained.
    near = min(right, max(left, 0.0))
    far = max(abs(left), abs(right))
    a, b = errors.T
    best_residual = a - min(right, max(left, vertex)) * b
    rss_min = float(best_residual @ best_residual)
    ratio = np.linalg.norm(a - near * b) / np.sqrt(rss_min)
    upper = log_likelihood(near) + len(a) * np.log(ratio * (1 + far) / (1 + abs(near)))
    return float(upper), rss_min


def _lag_stationary_points(
    feedback: sparse.csc_matrix,
    errors: np.ndarray,
    bound: float,
    spectrum: np.ndarray | None,
    log_likelihood: Callable[[float], float],
    vertex: float,
    incumbent: float,
) -> tuple[set[float], float]:
    """Isolate competing stationary points or reject an unresolved search."""
    n = len(errors)
    identity = sparse.eye(n, format="csc")
    a, b = errors.T
    B = float(b @ b)
    eps = np.finfo(float).eps
    guard = 64 * n * eps

    @cache
    def score(theta: float) -> tuple[float, float, float, float, float]:
        # Multiply the likelihood derivative by RSS/n, positive throughout.
        # For e = a - theta b, R = e'e and H = b'e, g = H - R mean(z).
        mean, mean2, radius, square = _lag_trace_bounds(
            feedback, identity, theta, spectrum
        )
        e = a - theta * b
        R, H = float(e @ e), float(b @ e)
        value = H - R * mean
        slope = -B + 2 * H * mean - R * mean2
        envelope = B + 2 * abs(H) * np.sqrt(square) + R * square
        noise = guard * (np.sqrt(B) * np.sqrt(R) + R * radius)
        terms = (value, slope, radius, envelope, noise)
        if not np.isfinite(terms).all():
            raise ArithmeticError("Nonfinite profile score")
        return terms

    def remainders(
        theta: float, half: float, ratio: float, slope: float, envelope: float
    ) -> tuple[float, float]:
        """Bound |g(theta+d) - g(theta) - d*slope| / |d| and |g'(theta+d) - slope|."""
        tail = ratio / (1 - ratio)
        slope_error = envelope * (tail * (2 + tail) + guard)
        if (
            spectrum is None
            or n > _DENSE_LAG_LIMIT
            or ratio >= 0.5
            or abs(slope) > slope_error
        ):
            return envelope * (tail + guard), slope_error

        # Individual modes can be large even when their low moments cancel.
        # Sum each signed coefficient before bounding it on |d| <= half.
        e = a - theta * b
        z = spectrum / (1 - theta * spectrum)
        terms = B - 2 * (b @ e) * z + (e @ e) * z * z
        step = half * z
        order = 5
        change = slope_error = guard * envelope
        for k in range(1, order + 1):
            terms *= step
            moment = abs(float(terms.real.mean()))
            change += moment
            slope_error += (k + 1) * moment
        # For k > order, sum q^k and (k+1) q^k with q >= half * max |z|.
        rest = envelope * ratio**order * tail
        return change + rest, slope_error + rest * (order + 2 + tail)

    # Clearing det(I - theta F) leaves a polynomial of degree at most n
    # (the leading terms cancel). Budget one mantissa's worth of bisections
    # per possible root plus one interval. Exhaustion invalidates the fit.
    budget = (n + 1) * np.finfo(float).nmant
    pending = [(-bound, bound)]
    roots: set[float] = set()
    while pending:
        left, right = pending.pop()
        # A cheap determinant bound can avoid all the trace solves here.
        upper, rss_min = _lag_interval_bound(
            log_likelihood, errors, vertex, left, right
        )
        margin = guard * max(1.0, abs(incumbent), n)
        if upper < incumbent - margin:
            continue
        mid = (left + right) / 2
        half = max(mid - left, right - mid)
        value, slope, radius, envelope, noise = score(mid)
        if value == slope == 0:
            # A multiple root need not change sign. The likelihood bound
            # below can still rule out intervals with small nonzero scores.
            raise ArithmeticError("Spatial lag profile is unresolved or unidentified")
        # At offset d, z becomes z/(1-dz). With C = B - 2Hz + Rz²,
        # g(mid+d) = g(mid) - d mean(C/(1-dz)). The envelope bounds
        # mean |C|. Bound the geometric tail and its derivative separately.
        ratio = half * radius
        if ratio < 1:
            change, slope_error = remainders(mid, half, ratio, slope, envelope)
            if abs(value) > noise + half * (abs(slope) + change):
                continue  # Zero excluded throughout this interval.
            if abs(slope) > slope_error:
                # Strictly monotone, so there is at most one stationary point.
                lo, hi = score(left)[0], score(right)[0]
                if min(lo, hi) <= 0 <= max(lo, hi):
                    root = brentq(lambda t: score(t)[0], left, right, xtol=eps)
                    roots.add(root)
                    incumbent = max(incumbent, log_likelihood(root))
                continue
            # At distance u in either direction the outward score is at
            # most |g| + u (slope + change). Integrate n*g/RSS
            # using the interval's minimum RSS and a nonnegative bound.
            center = log_likelihood(mid)
            incumbent = max(incumbent, center)
            growth = max(0.0, slope + change)
            rise = n * half * (abs(value) + noise + half * growth / 2) / rss_min
            if center + rise < incumbent - margin:
                continue
        if budget == 0 or mid in (left, right):
            raise ArithmeticError("Spatial lag profile is unresolved or unidentified")
        budget -= 1
        pending.extend(((left, mid), (mid, right)))
    return roots, incumbent


def _maximize_lag_profile(
    log_likelihood: Callable[[float], float],
    feedback: sparse.csc_matrix,
    errors: np.ndarray,
    vertex: float,
    spectrum: np.ndarray | None,
) -> tuple[float, float, str | None]:
    """Compare stationary likelihoods and bound both open endpoint strips."""
    bound = 1.0 - 1e-8

    @cache
    def evaluate(theta: float) -> float:
        result = log_likelihood(theta)
        if not np.isfinite(result):
            raise ArithmeticError("No finite profile maximum")
        return result

    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            # Geometric probes resolve the O(1/n) edge scale of long
            # cycles. They seed a lower bound, never a convergence decision.
            probes = [-bound, bound, 0.0, np.clip(vertex, -bound, bound)]
            for depth in range(1, len(errors).bit_length() + 1):
                t = min(bound, 1 - 2.0**-depth)
                probes.extend((-t, t))
            values = [evaluate(t) for t in probes]
            points, best_seen = _lag_stationary_points(
                feedback, errors, bound, spectrum, evaluate, vertex, max(values)
            )
            roots = sorted(points)
            candidates = np.array([evaluate(t) for t in roots])
            scores = np.array([*values, best_seen, *candidates])
            ends = [
                _lag_interval_bound(evaluate, errors, vertex, left, right)[0]
                for left, right in ((-1.0, -bound), (bound, 1.0))
            ]
    except (ArithmeticError, RuntimeError, ValueError) as exc:
        return 0.0, -np.inf, f"Could not isolate spatial profile maximum ({exc})"
    if not np.isfinite(scores).all():
        return 0.0, -np.inf, "No finite profile maximum"
    tolerance = 64 * np.finfo(float).eps * max(1.0, np.max(abs(scores)))
    if np.ptp(scores) <= tolerance:
        return 0.0, -np.inf, "Spatial dependence is unidentified on a flat profile"
    if not roots or scores.max() > candidates.max() + tolerance:
        return 0.0, -np.inf, "No resolved interior profile maximum"
    best = int(np.argmax(candidates))
    value = candidates[best]
    if np.count_nonzero(candidates >= value - tolerance) > 1:
        return 0.0, -np.inf, "Spatial profile maxima are numerically indistinguishable"
    if not np.isfinite(ends).all() or max(ends) >= value - tolerance:
        return 0.0, -np.inf, "No resolved interior profile maximum"
    return float(roots[best]), float(value), None


def _fit_design(
    X: np.ndarray, responses: np.ndarray
) -> tuple[np.ndarray, int, np.ndarray, np.ndarray]:
    """Fit one or more responses and retain every aliased design direction."""
    # A wide design needs all right singular vectors. For a tall design
    # avoid allocating an n by n left factor.
    u, s, vt = np.linalg.svd(X, full_matrices=X.shape[0] < X.shape[1])
    tol = np.finfo(s.dtype).eps * max(X.shape)
    rank = int(np.count_nonzero(s > tol * s[0]))
    null_basis = vt[rank:]
    estimable = np.linalg.norm(null_basis, axis=0) <= tol
    coefficients = (vt[:rank].T / s[:rank]) @ (u[:, :rank].T @ responses)
    return coefficients, rank, estimable, null_basis


def _checked_weights(weights: Any, n: int) -> sparse.csr_matrix:
    """Copy a user-specified graph without changing its normalization."""
    W = sparse.csr_matrix(weights, dtype=float, copy=True)
    if W.shape != (n, n) or not np.isfinite(W.data).all():
        raise ValueError("Spatial weights must be finite and match the observations")
    return W


def _lag_mean(W: sparse.spmatrix, rho: float, linear: np.ndarray) -> np.ndarray:
    """Solve (I - rho W) E[y|X] = X beta (+ W X theta) on this graph."""
    if rho == 0.0:
        return linear
    system = sparse.eye(len(linear), format="csc") - rho * W.tocsc()
    try:
        return cast(np.ndarray, sparse.linalg.splu(system).solve(linear))
    except RuntimeError as exc:
        raise ValueError("Spatial prediction system is singular") from exc


class SpatialRegression:
    """
    Spatial regression models for SPM analysis.

    This class implements various spatial econometrics models that account
    for spatial dependence in the data.

    Attributes:
        model_type: Type of spatial model ('sar', 'sem', 'sdm', 'slx', 'gwr')
        spatial_weights: Spatial weights matrix or specification
        fitted_model: Fitted model parameters
    """

    def __init__(self, model_type: str = "sar", spatial_weights: Any | None = None):
        """
        Initialize spatial regression model.

        Args:
            model_type: Type of spatial model ('sar', 'sem', 'sdm', 'slx', 'gwr', 'spatial_filter')
            spatial_weights: Spatial weights matrix or distance-based specification
        """
        self.model_type = model_type.lower()
        self.spatial_weights = spatial_weights
        self.fitted_model: dict[str, Any] | None = None

        self._validate_model_type()

    def _validate_model_type(self) -> None:
        """Validate model type."""
        valid_types = ["sar", "sem", "sdm", "gwr", "spatial_filter", "slx"]
        if self.model_type not in valid_types:
            raise ValueError(f"Model type must be one of {valid_types}")

    def fit(
        self, data: SPMData, design_matrix: DesignMatrix, **kwargs: Any
    ) -> SPMResult:
        """
        Fit spatial regression model.

        Args:
            data: SPMData containing response variable
            design_matrix: Design matrix for the model
            **kwargs: Additional model-specific parameters

        Returns:
            SPMResult with fitted spatial model. For SAR and SDM, residuals
            are the structural innovations. R-squared uses the reduced-form
            mean from predict. SAR, SDM and SLX use minimum-norm coefficients
            and mark individually estimable effects in model_diagnostics.
            SAR and SDM search |rho| < 1 subject to spectral stability.
            The reported bounds use spectra of strongly connected components
            and weighted induced norm bounds for large sparse blocks.
            Coefficients and predictions use the supplied weights unchanged.
            An unresolved or unidentified fit warns and falls back to OLS.
        """
        y = self._extract_response(data)
        X = np.asarray(design_matrix.matrix, dtype=float)
        if X.ndim != 2 or not X.shape[1] or len(y) != len(X) or not len(y):
            raise ValueError("Expected one response per nonempty design row")
        if data.coordinates.shape != (len(y), 2):
            raise ValueError("Expected one coordinate pair per observation")
        if not np.isfinite(y).all() or not np.isfinite(X).all():
            raise ValueError("Response and design must be finite")
        W = self._create_spatial_weights_matrix(data.coordinates, **kwargs)
        fit_kwargs = {**kwargs, "coordinates": data.coordinates}

        if self.model_type == "sar":
            result = self._fit_sar(y, X, W, **fit_kwargs)
        elif self.model_type == "sem":
            result = self._fit_sem(y, X, W, **fit_kwargs)
        elif self.model_type == "sdm":
            result = self._fit_sdm(y, X, W, **fit_kwargs)
        elif self.model_type == "slx":
            result = self._fit_slx(y, X, W, **fit_kwargs)
        elif self.model_type == "gwr":
            result = self._fit_gwr(y, X, data.coordinates, **kwargs)
        elif self.model_type == "spatial_filter":
            result = self._fit_spatial_filter(y, X, W, **fit_kwargs)
        else:
            raise ValueError(f"Unknown model type: {self.model_type}")

        # Preserve the caller's observed coordinates; fitting helpers only
        # operate on response/design arrays and must not invent geometry.
        result.spm_data = data
        if self.model_type == "sar":
            result.design_matrix = design_matrix
        elif self.model_type in {"sdm", "slx"} and design_matrix.names is not None:
            result.design_matrix.names = [
                *design_matrix.names,
                *(f"W({name})" for name in design_matrix.names),
            ]
        self.fitted_model = result.model_diagnostics.copy()
        self._fitted_coefficients = np.array(
            result.beta_coefficients, dtype=float, copy=True
        )
        self._fitted_predictors = X.shape[1]
        self._fitted_weights = W.tocsr()
        self._fitted_coordinates = data.coordinates.copy()
        self._fitted_crs = data.crs
        self._null_basis = np.asarray(
            self.fitted_model.get("regression_null_space", [])
        )
        return result

    def _extract_response(self, data: SPMData) -> np.ndarray:
        """Extract response variable."""
        if isinstance(data.data, np.ndarray):
            return data.data.flatten()
        else:
            raise TypeError("Spatial regression requires array data")

    def _create_spatial_weights_matrix(
        self, coordinates: np.ndarray, **kwargs: Any
    ) -> sparse.csr_matrix:
        """
        Create spatial weights matrix from coordinates.

        Args:
            coordinates: Spatial coordinates
            **kwargs: Weight specification parameters

        Returns:
            Sparse spatial weights matrix
        """
        n_points = len(coordinates)

        if sparse.issparse(self.spatial_weights) or isinstance(
            self.spatial_weights, np.ndarray
        ):
            return _checked_weights(self.spatial_weights, n_points)

        # Create distance-based weights
        bandwidth = kwargs.get("bandwidth", None)
        k_neighbors = kwargs.get("k_neighbors", 5)
        if bandwidth is None and (
            not isinstance(k_neighbors, int | np.integer) or k_neighbors < 0
        ):
            raise ValueError("k_neighbors must be a nonnegative integer")

        rows, cols, weights = [], [], []
        for i in range(n_points):
            dists = np.linalg.norm(coordinates - coordinates[i], axis=1)
            # The adaptive radius belongs to this site. Select it from the
            # same positive distances used by the kernel, including all ties.
            radius = bandwidth
            if radius is None:
                positive = dists[dists > 0]
                if not positive.size or k_neighbors == 0:
                    continue
                k = min(k_neighbors, positive.size) - 1
                radius = np.partition(positive, k)[k]

            neighbors = np.flatnonzero((dists <= radius) & (dists > 0))
            if len(neighbors) > 0:
                kernel_weights = np.exp(-0.5 * (dists[neighbors] / radius) ** 2)

                for j, w in zip(neighbors, kernel_weights):
                    rows.append(i)
                    cols.append(j)
                    weights.append(w)

        W = sparse.csr_matrix((weights, (rows, cols)), shape=(n_points, n_points))

        # Row-normalize
        row_sums = np.array(W.sum(axis=1)).flatten()
        row_sums[row_sums == 0] = 1  # Avoid division by zero
        return W.multiply(1 / row_sums[:, np.newaxis]).tocsr()

    def _fit_sar(
        self, y: np.ndarray, X: np.ndarray, W: sparse.csr_matrix, **kwargs: Any
    ) -> SPMResult:
        """
        Fit Spatial Autoregressive (SAR) model.

        y = ρWy + Xβ + ε

        This model accounts for spatial dependence in the response variable.
        """
        n_points, n_predictors = X.shape

        # For fixed rho, regress Ay = y - rho Wy on X. Linearity of least
        # squares lets us fit y and Wy once, even when SDM duplicates the
        # intercept. Use the estimable rank for the AIC parameter count.
        W = W.tocsc()
        # Only the determinant uses the block diagonal part of W. Retain
        # all edges in the response and the caller's original SDM design.
        feedback, limit, spectrum, stable = _lag_filter(W)
        identity = sparse.eye(n_points, format="csc")
        responses = np.column_stack([y, (W * limit) @ y])
        betas, rank, estimable, null_basis = _fit_design(X, responses)
        tol = np.finfo(float).eps * max(X.shape) * np.linalg.norm(y)
        errors = responses - X @ betas

        def log_likelihood(theta: float) -> float:
            """Concentrated Gaussian likelihood, including log|I - rho W|."""
            innovations = errors[:, 0] - theta * errors[:, 1]
            if np.linalg.norm(innovations) <= tol:
                return np.inf  # No finite maximum at zero innovation variance.
            sigma2 = float(innovations @ innovations) / n_points
            try:
                lu = sparse.linalg.splu(identity - theta * feedback)
            except RuntimeError:  # Singular spatial filter
                return -np.inf
            # L is unit triangular and permutations have determinant +/-1.
            log_det = np.log(np.abs(lu.U.diagonal())).sum()
            return float(log_det - 0.5 * n_points * (np.log(2 * np.pi * sigma2) + 1))

        lag_ss = float(errors[:, 1] @ errors[:, 1])
        vertex = float(errors[:, 0] @ errors[:, 1]) / lag_ss if lag_ss > 0 else 0.0
        # An empty graph or scalar identity weights give a flat profile.
        # Do not report an arbitrary point near a search bound as an MLE.
        if not stable:
            theta, loglik = 0.0, -np.inf
            message = "Spatial lag stability interval is unresolved"
        elif (W - W[0, 0] * identity).nnz == 0:
            theta, loglik = 0.0, -np.inf
            message = "Spatial dependence is unidentified for scalar identity weights"
        elif any(
            np.linalg.norm(errors[:, 0] - edge * errors[:, 1]) <= tol
            for edge in (-1.0, 1.0, np.clip(vertex, -1.0, 1.0))
        ):
            # A zero RSS at a singular endpoint can dominate its vanishing
            # determinant. Never substitute a nearby finite likelihood.
            theta, loglik = 0.0, -np.inf
            message = "No finite profile maximum at zero innovation variance"
        else:
            theta, loglik, message = _maximize_lag_profile(
                log_likelihood, feedback, errors, vertex, spectrum
            )
        converged = message is None
        if not converged:
            warnings.warn(
                f"{self.model_type.upper()} using OLS: {message}", stacklevel=2
            )

        rho_hat = theta * limit
        beta_hat = betas[:, 0] - theta * betas[:, 1]
        residuals = errors[:, 0] - theta * errors[:, 1]
        prediction_error = y - _lag_mean(W, rho_hat, X @ beta_hat)
        tss = np.sum((y - np.mean(y)) ** 2)
        r_squared = 1 - prediction_error @ prediction_error / tss if tss > 0 else np.nan

        # Create SPMResult
        from ...models.data_models import SPMResult, DesignMatrix

        result_design = DesignMatrix(
            matrix=X, names=["intercept"] + [f"x{i}" for i in range(1, n_predictors)]
        )

        spm_result = SPMResult(
            spm_data=SPMData(data=y, coordinates=np.asarray(kwargs["coordinates"])),
            design_matrix=result_design,
            beta_coefficients=beta_hat,
            residuals=residuals,
            model_diagnostics={
                "method": "SAR",
                "spatial_autoregressive_param": rho_hat,
                "spatial_parameter_bounds": (-limit, limit),
                "log_likelihood": loglik,
                "r_squared": float(r_squared),
                "design_rank": rank,
                "estimable_coefficients": estimable.tolist(),
                "regression_null_space": null_basis.tolist(),
                # Regression coefficients, rho and innovation variance.
                "aic": 2 * (int(rank) + 2) - 2 * loglik,
                "converged": converged,
            },
        )

        return spm_result

    def _fit_sem(
        self, y: np.ndarray, X: np.ndarray, W: sparse.csr_matrix, **kwargs: Any
    ) -> SPMResult:
        """
        Fit Spatial Error Model (SEM).

        y = Xβ + u, where u = λWu + ε

        This model accounts for spatial dependence in the error term.
        """
        # Deferred: see docs/deferred_statistical_methods.md
        # ("Exact-ML spatial error model (SEM)").
        n_points, n_predictors = X.shape

        def sem_loglik(params: np.ndarray) -> float:
            lambda_param = params[0]  # Spatial error parameter

            lambda_param = np.clip(lambda_param, -1, 1)

            identity = sparse.eye(n_points)
            B = identity - lambda_param * W

            try:
                # OLS with spatially filtered errors
                beta_hat = linalg.pinv(X.T @ X) @ (X.T @ y)

                # Compute spatially correlated errors
                residuals = y - X @ beta_hat
                filtered_residuals = sparse.linalg.spsolve(B, residuals)

                # Log-likelihood
                sigma2 = np.sum(filtered_residuals**2) / n_points
                loglik = -0.5 * n_points * np.log(2 * np.pi * sigma2) - np.sum(
                    filtered_residuals**2
                ) / (2 * sigma2)

                return float(-loglik)

            except np.linalg.LinAlgError:
                return np.inf

        # Optimize
        init_params = np.concatenate([[0.1], np.linalg.pinv(X) @ y])

        try:
            result = minimize(
                sem_loglik,
                init_params,
                method="L-BFGS-B",
                bounds=[(-0.99, 0.99)] + [(None, None)] * n_predictors,
            )

            if result.success:
                lambda_hat = result.x[0]
                beta_hat = result.x[1:]
                loglik = -result.fun
                converged = True
            else:
                lambda_hat = 0.0
                beta_hat = np.linalg.pinv(X) @ y
                loglik = -np.inf
                converged = False

        except Exception:
            lambda_hat = 0.0
            beta_hat = np.linalg.pinv(X) @ y
            loglik = -np.inf
            converged = False

        residuals = y - X @ beta_hat

        # Create SPMResult
        from ...models.data_models import SPMResult, DesignMatrix

        result_design = DesignMatrix(
            matrix=X, names=["intercept"] + [f"x{i}" for i in range(1, n_predictors)]
        )

        spm_result = SPMResult(
            spm_data=SPMData(data=y, coordinates=np.asarray(kwargs["coordinates"])),
            design_matrix=result_design,
            beta_coefficients=beta_hat,
            residuals=residuals,
            model_diagnostics={
                "method": "SEM",
                "spatial_error_param": lambda_hat,
                "log_likelihood": loglik,
                "converged": converged,
            },
        )

        return spm_result

    def _fit_sdm(
        self, y: np.ndarray, X: np.ndarray, W: sparse.csr_matrix, **kwargs: Any
    ) -> SPMResult:
        """
        Fit Spatial Durbin Model (SDM).

        y = ρWy + Xβ + WXθ + ε

        This model includes spatially lagged predictors.
        """
        # Create spatially lagged X matrix
        WX = W @ X

        # Combined design matrix
        X_sdm = np.column_stack([X, WX])

        # Fit as SAR model
        sdm_result = self._fit_sar(y, X_sdm, W, **kwargs)

        # Update diagnostics
        sdm_result.model_diagnostics["method"] = "SDM"
        sdm_result.model_diagnostics["n_direct_effects"] = X.shape[1]
        sdm_result.model_diagnostics["n_indirect_effects"] = X.shape[1]

        return sdm_result

    def _fit_slx(
        self, y: np.ndarray, X: np.ndarray, W: sparse.csr_matrix, **kwargs: Any
    ) -> SPMResult:
        """
        Fit Spatial Lag of X (SLX) model.

        y = Xβ + WXθ + ε

        This model includes spatially lagged predictors but no spatial lag of y.
        """
        # Create spatially lagged X matrix
        WX = W @ X

        # Combined design matrix
        X_slx = np.column_stack([X, WX])

        # A row-normalized graph duplicates an intercept. Keep its null
        # direction so predictions on a different graph must remain unique.
        beta_hat, rank, estimable, null_basis = _fit_design(X_slx, y)
        residuals = y - X_slx @ beta_hat

        n_predictors = X_slx.shape[1]
        ss_res = np.sum(residuals**2)
        ss_tot = np.sum((y - np.mean(y)) ** 2)
        r_squared = 1 - ss_res / ss_tot if ss_tot > 0 else 0

        # Create SPMResult
        from ...models.data_models import SPMResult, DesignMatrix

        result_design = DesignMatrix(
            matrix=X_slx,
            names=["intercept"] + [f"x{i}" for i in range(1, n_predictors)],
        )

        spm_result = SPMResult(
            spm_data=SPMData(data=y, coordinates=np.asarray(kwargs["coordinates"])),
            design_matrix=result_design,
            beta_coefficients=beta_hat,
            residuals=residuals,
            model_diagnostics={
                "method": "SLX",
                "r_squared": r_squared,
                "design_rank": rank,
                "estimable_coefficients": estimable.tolist(),
                "regression_null_space": null_basis.tolist(),
                "n_direct_effects": X.shape[1],
                "n_spatial_lag_effects": X.shape[1],
            },
        )

        return spm_result

    def _fit_gwr(
        self, y: np.ndarray, X: np.ndarray, coordinates: np.ndarray, **kwargs: Any
    ) -> SPMResult:
        """
        Fit Geographically Weighted Regression (GWR).

        GWR allows regression coefficients to vary spatially.
        """
        bandwidth = kwargs.get("bandwidth", None)
        if bandwidth is None:
            bandwidth = len(y) ** (-1 / 2)  # Rule of thumb

        n_points, n_predictors = X.shape
        local_coefficients = np.zeros((n_points, n_predictors))

        # Fit local regression at each point
        for i in range(n_points):
            # Compute spatial weights
            distances = np.linalg.norm(coordinates - coordinates[i], axis=1)
            weights = np.exp(-0.5 * (distances / bandwidth) ** 2)

            # Weighted least squares
            W = np.diag(weights)
            try:
                beta_i = linalg.pinv(X.T @ W @ X) @ (X.T @ W @ y)
                local_coefficients[i, :] = beta_i
            except np.linalg.LinAlgError:
                # Fallback to global coefficients
                local_coefficients[i, :] = linalg.pinv(X.T @ X) @ (X.T @ y)

        # Compute global predictions for residuals
        global_beta = np.mean(local_coefficients, axis=0)
        y_hat = X @ global_beta
        residuals = y - y_hat

        # Create SPMResult
        from ...models.data_models import SPMResult, DesignMatrix

        result_design = DesignMatrix(
            matrix=X, names=["intercept"] + [f"x{i}" for i in range(1, n_predictors)]
        )

        spm_result = SPMResult(
            spm_data=SPMData(data=y, coordinates=coordinates),
            design_matrix=result_design,
            beta_coefficients=global_beta,  # Global coefficients
            residuals=residuals,
            model_diagnostics={
                "method": "GWR",
                "bandwidth": bandwidth,
                "local_coefficients": local_coefficients,
                "coefficient_variation": np.std(local_coefficients, axis=0),
            },
        )

        return spm_result

    def _fit_spatial_filter(
        self, y: np.ndarray, X: np.ndarray, W: sparse.csr_matrix, **kwargs: Any
    ) -> SPMResult:
        """
        Fit spatial filter model.

        This decomposes the response into spatial patterns and noise.
        """
        # Eigenvalue decomposition of spatial weights
        try:
            eigenvals, eigenvecs = sparse.linalg.eigsh(W, k=min(20, len(y) - 1))

            # Select eigenvectors corresponding to large eigenvalues
            threshold = kwargs.get("eigenvalue_threshold", 0.2)
            selected = np.abs(eigenvals) > threshold

            if np.any(selected):
                spatial_filters = eigenvecs[:, selected]

                # Regress y on spatial filters and X
                X_filter = np.column_stack([X, spatial_filters])
                beta_hat = linalg.pinv(X_filter.T @ X_filter) @ (X_filter.T @ y)
                y_hat = X_filter @ beta_hat
            else:
                # No spatial filters
                beta_hat = linalg.pinv(X.T @ X) @ (X.T @ y)
                y_hat = X @ beta_hat

        except Exception as e:
            warnings.warn(f"Spatial filter fitting failed: {e}", stacklevel=2)
            beta_hat = linalg.pinv(X.T @ X) @ (X.T @ y)
            y_hat = X @ beta_hat

        residuals = y - y_hat

        # Create SPMResult
        from ...models.data_models import SPMResult, DesignMatrix

        result_design = DesignMatrix(
            matrix=X, names=["intercept"] + [f"x{i}" for i in range(1, X.shape[1])]
        )

        spm_result = SPMResult(
            spm_data=SPMData(data=y, coordinates=np.asarray(kwargs["coordinates"])),
            design_matrix=result_design,
            beta_coefficients=beta_hat[: X.shape[1]],  # Only X coefficients
            residuals=residuals,
            model_diagnostics={
                "method": "Spatial_Filter",
                "n_spatial_filters": (
                    spatial_filters.shape[1] if "spatial_filters" in locals() else 0
                ),
            },
        )

        return spm_result

    def predict(
        self,
        new_data: SPMData,
        *,
        spatial_weights: np.ndarray | sparse.spmatrix | None = None,
    ) -> np.ndarray:
        """
        Predict the mean response on a graph of observations.

        Args:
            new_data: Original, unlagged design columns in fitted order.
            spatial_weights: Graph for these rows. SAR, SDM and SLX reuse
                the fitted graph only for the same coordinates, CRS and
                row order. For new locations supply a matching graph.

        Returns:
            Predicted values

        Raises:
            ValueError: If a SAR, SDM or SLX mean depends on effects that the
                fitted design cannot distinguish.
        """
        if self.fitted_model is None:
            raise ValueError("Model must be fitted before making predictions")

        values = np.asarray(new_data.data, dtype=float)
        if values.ndim != 2 or values.shape[1] != self._fitted_predictors:
            raise ValueError(
                "new_data.data must be a two-dimensional design matrix with "
                f"{self._fitted_predictors} predictors"
            )
        if not len(values) or not np.isfinite(values).all():
            raise ValueError("Prediction features must be nonempty and finite")
        method = self.fitted_model["method"]
        if method not in {"SAR", "SDM", "SLX"}:
            return cast(np.ndarray, values @ self._fitted_coefficients)

        n = len(values)
        if new_data.coordinates.shape != (n, 2):
            raise ValueError("Expected one coordinate pair per prediction row")
        if spatial_weights is None:
            if new_data.crs != self._fitted_crs or not np.array_equal(
                new_data.coordinates, self._fitted_coordinates
            ):
                raise ValueError(
                    "Provide spatial weights for new or reordered locations"
                )
            W = self._fitted_weights
        else:
            W = _checked_weights(spatial_weights, n)
        if method in {"SDM", "SLX"}:
            values = np.column_stack([values, W @ values])
        # The minimum-norm split of aliased coefficients is arbitrary.
        # Accept new rows only when all equivalent splits agree on the mean.
        if self._null_basis.size:
            error = np.linalg.norm(values @ self._null_basis.T, axis=1)
            scale = np.maximum(1.0, np.linalg.norm(values, axis=1))
            tol = (
                10
                * np.finfo(float).eps
                * max(self._fitted_weights.shape[0], values.shape[1])
            )
            if np.any(error > tol * scale):
                raise ValueError("Prediction requires non-estimable regression effects")
        linear = values @ self._fitted_coefficients
        if method == "SLX":
            return cast(np.ndarray, linear)

        return _lag_mean(W, self.fitted_model["spatial_autoregressive_param"], linear)

    def get_spatial_effects(self) -> dict[str, Any]:
        """
        Extract spatial effects from fitted model.

        Returns:
            Dictionary with spatial effect estimates
        """
        if self.fitted_model is None:
            return {}

        return {
            "model_type": self.model_type,
            "spatial_parameters": self.fitted_model.get("spatial_params", {}),
            "spatial_autocorrelation": self.fitted_model.get("spatial_autocorr", 0),
        }


def fit_spatial_model(
    data: SPMData, design_matrix: DesignMatrix, model_type: str = "sar", **kwargs: Any
) -> SPMResult:
    """
    Convenience function to fit spatial regression model.

    Args:
        data: SPMData containing response variable
        design_matrix: Design matrix for the model
        model_type: Type of spatial model ('sar', 'sem', 'sdm', 'slx', 'gwr')
        **kwargs: Additional model parameters

    Returns:
        SPMResult with fitted spatial model

    Example:
        >>> result = fit_spatial_model(data, design_matrix, model_type='sar', bandwidth=50)
    """
    model = SpatialRegression(
        model_type=model_type, spatial_weights=kwargs.pop("spatial_weights", None)
    )
    return model.fit(data, design_matrix, **kwargs)
