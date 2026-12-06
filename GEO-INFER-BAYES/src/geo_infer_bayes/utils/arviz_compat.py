"""One ArviZ surface for GEO-INFER-BAYES across ArviZ 0.23 and ArviZ 1.x.

ArviZ 1.0 replaced ``InferenceData`` with :class:`xarray.DataTree`, split the
library into ``arviz_base``, ``arviz_stats`` and ``arviz_plots``, removed
``arviz.stats.stats.psislw`` and ``plot_posterior``, and changed the
``from_dict`` signature. ArviZ 1.x requires Python 3.12, so the workspace lock
resolves arviz 0.23 on Python 3.11 and arviz 1.x on Python 3.12 and later.
Every ArviZ call in this package goes through this module, so the rest of the
package does not depend on which major version is installed.

Posterior draws handed to :func:`from_posterior_draws` always carry an explicit
``(chain, draw, *event_shape)`` layout. ArviZ 0.x silently read a pooled
``(n_draws, k)`` array as ``n_draws`` chains of ``k`` draws, and ArviZ 1.x warns
about it, so callers reshape pooled draws before building a container.
"""

from __future__ import annotations

import logging
import warnings
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any, TypeAlias

import arviz as az
import numpy as np
import pandas as pd
import xarray as xr
from scipy.special import logsumexp

logger = logging.getLogger(__name__)

__all__ = [
    "ARVIZ_MAJOR",
    "USES_DATATREE",
    "ArviZData",
    "MIN_PSIS_TAIL_DRAWS",
    "from_posterior_dataset",
    "from_posterior_draws",
    "is_arviz_data",
    "plot_forest",
    "plot_posterior",
    "plot_trace",
    "psis_log_weights",
    "summary",
]

#: Major version of the installed ArviZ.
ARVIZ_MAJOR: int = int(az.__version__.split(".", 1)[0])

#: True when ArviZ stores results in :class:`xarray.DataTree` (ArviZ 1.x).
USES_DATATREE: bool = ARVIZ_MAJOR >= 1

# ArviZ 1.x warns (MigrationWarning) when ``arviz.InferenceData`` is accessed,
# so the 0.x name is only touched when 0.x is installed.
ArviZData: TypeAlias = xr.DataTree if USES_DATATREE else az.InferenceData

#: Fewest right-tail draws a generalized Pareto fit accepts.
MIN_PSIS_TAIL_DRAWS: int = 5


def is_arviz_data(obj: object) -> bool:
    """Return whether ``obj`` is the installed ArviZ's native data container.

    Args:
        obj: Any object, for example the trace returned by ``pymc.sample``.

    Returns:
        True for an :class:`xarray.DataTree` under ArviZ 1.x or an
        ``arviz.InferenceData`` under ArviZ 0.x.

    Example:
        >>> import numpy as np
        >>> is_arviz_data(from_posterior_draws({"mu": np.zeros((1, 4))}))
        True
    """
    return isinstance(obj, ArviZData)


def from_posterior_draws(
    posterior: Mapping[str, Any],
    observed_data: Mapping[str, Any] | xr.Dataset | None = None,
) -> Any:
    """Build an ArviZ container from per-chain posterior draws.

    Args:
        posterior: Parameter name to draws shaped ``(chain, draw, *event_shape)``.
        observed_data: Optional observed values, as a mapping of arrays or a
            :class:`xarray.Dataset`; stored as the ``observed_data`` group.

    Returns:
        A :class:`xarray.DataTree` (ArviZ 1.x) or ``arviz.InferenceData``
        (ArviZ 0.x) with a ``posterior`` group.

    Raises:
        ValueError: If a parameter lacks the chain and draw axes.

    Example:
        >>> import numpy as np
        >>> data = from_posterior_draws({"mu": np.zeros((2, 50))})
        >>> dict(data.posterior["mu"].sizes)
        {'chain': 2, 'draw': 50}
    """
    draws: dict[str, np.ndarray] = {}
    for name, values in posterior.items():
        array = np.asarray(values)
        if array.ndim < 2:
            raise ValueError(
                f"parameter {name!r} must be shaped (chain, draw, ...); "
                f"got shape {array.shape}"
            )
        draws[name] = array
    if USES_DATATREE:
        groups: dict[str, Any] = {"posterior": draws}
        if observed_data is not None and not isinstance(observed_data, xr.Dataset):
            groups["observed_data"] = dict(observed_data)
        tree = az.from_dict(groups)
        if isinstance(observed_data, xr.Dataset):
            tree["observed_data"] = xr.DataTree(observed_data)
        return tree
    if isinstance(observed_data, xr.Dataset):
        return az.InferenceData(
            posterior=az.from_dict(posterior=draws).posterior,
            observed_data=observed_data,
        )
    observed = None if observed_data is None else dict(observed_data)
    return az.from_dict(posterior=draws, observed_data=observed)


def from_posterior_dataset(posterior: xr.Dataset) -> Any:
    """Wrap a posterior :class:`xarray.Dataset` that already has chain/draw dims.

    Args:
        posterior: Dataset whose variables carry ``chain`` and ``draw`` dims.

    Returns:
        An ArviZ container whose ``posterior`` group is ``posterior``.

    Raises:
        ValueError: If ``posterior`` lacks a ``chain`` or ``draw`` dimension.

    Example:
        >>> import numpy as np, xarray as xr
        >>> ds = xr.Dataset({"mu": (("chain", "draw"), np.zeros((1, 3)))})
        >>> from_posterior_dataset(ds).posterior["mu"].shape
        (1, 3)
    """
    missing = {"chain", "draw"} - set(posterior.dims)
    if missing:
        raise ValueError(
            f"posterior dataset is missing sample dimensions {sorted(missing)}"
        )
    if USES_DATATREE:
        return xr.DataTree.from_dict({"posterior": posterior})
    return az.InferenceData(posterior=posterior)


def summary(data: Any, var_names: Sequence[str] | None = None) -> pd.DataFrame:
    """Tabulate posterior moments, intervals and convergence diagnostics.

    ``mean``, ``sd``, ``ess_bulk``, ``ess_tail``, ``r_hat``, ``mcse_mean`` and
    ``mcse_sd`` are columns under both ArviZ majors. The interval columns are
    the installed ArviZ's defaults: ``hdi_3%`` and ``hdi_97%`` under 0.x,
    ``eti89_lb`` and ``eti89_ub`` under 1.x.

    Args:
        data: An ArviZ container, see :func:`from_posterior_draws`.
        var_names: Parameters to summarize; all when None.

    Returns:
        One row per parameter component.

    Example:
        >>> import numpy as np
        >>> rng = np.random.default_rng(0)
        >>> table = summary(from_posterior_draws({"mu": rng.normal(size=(2, 50))}))
        >>> list(table.index)
        ['mu']
    """
    return az.summary(data, var_names=_names(var_names))


def psis_log_weights(
    log_likelihood: np.ndarray, r_eff: float = 1.0
) -> tuple[np.ndarray, np.ndarray]:
    """Pareto-smoothed importance-sampling log weights for leave-one-out CV.

    Implements PSIS (Vehtari, Gelman and Gabry 2017; Vehtari et al. 2024) with
    ArviZ: the leave-one-out importance ratios are ``1 / p(y_i | theta_s)``,
    their largest values are replaced by quantiles of a fitted generalized
    Pareto distribution, and the weights are normalized per observation.

    The fit needs at least five right-tail draws. With fewer draws (fewer than
    25 independent draws) the raw importance ratios are normalized unsmoothed
    and ``pareto_k`` is infinite, which marks every estimate as unreliable.
    This is what arviz 0.x and the R ``loo`` package report; arviz 1.x raises
    instead, so the fallback is applied here before calling it. When a tail
    cannot be fit at all, arviz 1.x leaves it unsmoothed and returns a NaN
    shape; that is reported as ``inf`` too, so ``pareto_k > 0.7`` flags it
    rather than silently passing.

    Args:
        log_likelihood: Posterior pointwise log-likelihood, shaped
            ``(n_samples, n_observations)``.
        r_eff: Relative MCMC efficiency of the draws (1 for independent draws).

    Returns:
        ``(log_weights, pareto_k)``: normalized log weights shaped
        ``(n_observations, n_samples)`` and the Pareto shape estimate per
        observation, shaped ``(n_observations,)``.

    Raises:
        ValueError: If ``log_likelihood`` is not two-dimensional.

    Example:
        >>> import numpy as np
        >>> ll = np.random.default_rng(0).normal(-1.0, 0.5, size=(400, 3))
        >>> weights, k = psis_log_weights(ll)
        >>> weights.shape, k.shape
        ((3, 400), (3,))
    """
    matrix = np.asarray(log_likelihood, dtype=float)
    if matrix.ndim != 2:
        raise ValueError(
            "log_likelihood must be shaped (n_samples, n_observations); "
            f"got shape {matrix.shape}"
        )
    # Both ArviZ implementations smooth along the last axis (samples).
    by_observation = np.ascontiguousarray(matrix.T)
    if USES_DATATREE:
        n_samples = by_observation.shape[-1]
        if _psis_tail_draws(n_samples, r_eff) < MIN_PSIS_TAIL_DRAWS:
            logger.warning(
                "PSIS needs at least %d tail draws; %d draws give fewer, so the "
                "importance weights are not smoothed and pareto_k is inf",
                MIN_PSIS_TAIL_DRAWS,
                n_samples,
            )
            log_ratios = -by_observation
            log_weights = log_ratios - logsumexp(log_ratios, axis=-1, keepdims=True)
            return log_weights, np.full(by_observation.shape[0], np.inf)

        from arviz_stats.base import array_stats

        # arviz_stats takes the log-likelihood and negates it into log ratios.
        log_weights, pareto_k = array_stats.psislw(by_observation, r_eff=r_eff, axis=-1)
    else:
        from arviz.stats.stats import psislw

        # ArviZ 0.x takes the log importance ratios themselves.
        log_weights, pareto_k = psislw(-by_observation, reff=r_eff)
    shape = np.atleast_1d(np.asarray(pareto_k, dtype=float))
    return np.asarray(log_weights, dtype=float), np.where(
        np.isnan(shape), np.inf, shape
    )


def plot_trace(data: Any, var_names: Sequence[str] | None = None) -> Any:
    """Plot per-chain traces and marginal densities with ArviZ.

    ArviZ 1.x moved the density-plus-trace layout of 0.x ``plot_trace`` to
    ``plot_trace_dist``; its ``plot_trace`` draws the traces alone.

    Args:
        data: An ArviZ container, see :func:`from_posterior_draws`.
        var_names: Parameters to plot; all when None.

    Returns:
        The ArviZ plot object (a ``PlotCollection`` under ArviZ 1.x, a
        matplotlib axes array under ArviZ 0.x).

    Example:
        >>> import numpy as np
        >>> _ = plot_trace(from_posterior_draws({"mu": np.zeros((2, 20))}))
    """
    if USES_DATATREE:
        return az.plot_trace_dist(data, var_names=_names(var_names))
    with _arviz0_matplotlib_alias_map():
        return az.plot_trace(data, var_names=_names(var_names))


def plot_posterior(data: Any, var_names: Sequence[str] | None = None) -> Any:
    """Plot marginal posterior densities with ArviZ.

    ArviZ 1.x renamed ``plot_posterior`` to ``plot_dist``.

    Args:
        data: An ArviZ container, see :func:`from_posterior_draws`.
        var_names: Parameters to plot; all when None.

    Returns:
        The ArviZ plot object.

    Example:
        >>> import numpy as np
        >>> _ = plot_posterior(from_posterior_draws({"mu": np.zeros((2, 20))}))
    """
    if USES_DATATREE:
        return az.plot_dist(data, var_names=_names(var_names))
    with _arviz0_matplotlib_alias_map():
        return az.plot_posterior(data, var_names=_names(var_names))


def plot_forest(data: Any, var_names: Sequence[str] | None = None) -> Any:
    """Draw a forest plot of posterior credible intervals with ArviZ.

    Args:
        data: An ArviZ container, see :func:`from_posterior_draws`.
        var_names: Parameters to plot; all when None.

    Returns:
        The ArviZ plot object.

    Example:
        >>> import numpy as np
        >>> _ = plot_forest(from_posterior_draws({"mu": np.zeros((2, 20))}))
    """
    if USES_DATATREE:
        return az.plot_forest(data, var_names=_names(var_names))
    with _arviz0_matplotlib_alias_map():
        return az.plot_forest(data, var_names=_names(var_names))


@contextmanager
def _arviz0_matplotlib_alias_map() -> Iterator[None]:
    """Filter the one Matplotlib 3.11 deprecation that ArviZ 0.23 plots raise.

    ArviZ 0.23 passes a dict alias map to ``matplotlib.cbook.normalize_kwargs``,
    which Matplotlib 3.11 deprecates (removal is planned for 3.13). Only that
    message is filtered, and only around ArviZ 0.x plot calls; every other
    warning still propagates.
    """
    from matplotlib import MatplotlibDeprecationWarning

    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="Passing a dict or None as alias_mapping to normalize_kwargs",
            category=MatplotlibDeprecationWarning,
        )
        yield


def _psis_tail_draws(n_samples: int, r_eff: float) -> int:
    """Right-tail length arviz 1.x fits: ``3 sqrt(S / r_eff)`` or ``S / 5``."""
    if n_samples * r_eff > 225:
        return int(np.floor(3.0 * np.sqrt(n_samples / r_eff)))
    return int(np.floor(n_samples / 5.0))


def _names(var_names: Sequence[str] | None) -> list[str] | None:
    """Return ``var_names`` as the list ArviZ accepts, or None for all."""
    return None if var_names is None else list(var_names)
