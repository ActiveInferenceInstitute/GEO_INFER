"""
Climate projections module.

Handles climate change projections and scenario analysis.
"""

import logging
from typing import cast
import numpy as np
import xarray as xr

logger = logging.getLogger(__name__)


class ClimateProjections:
    """
    Climate change projections and scenario analysis.
    """

    def __init__(self, config: dict | None = None):
        """
        Initialize climate projections.

        Args:
            config: Configuration dictionary
        """
        self.config = config or {}
        self.scenarios = ["ssp126", "ssp245", "ssp370", "ssp585"]

    def project_future_climate(
        self,
        historical_data: xr.DataArray,
        scenario: str = "ssp245",
        years: list[int] | None = None,
    ) -> xr.DataArray:
        """
        Project future climate based on historical data and scenario.

        This is a simplified linear-scaling projection: the linear trend of
        the historical series is extrapolated forward and scaled by a
        scenario factor. It is NOT a climate model emulator, an ensemble
        method, or a pattern-scaling approach based on CMIP6 response
        patterns; treat results as illustrative, not predictive.

        Args:
            historical_data: Historical climate data with a ``time``
                coordinate (datetime or numeric year values)
            scenario: Climate scenario (ssp126, ssp245, ssp370, ssp585)
            years: Target years, evaluated at January 1. For datetime
                observations both axes use elapsed days divided by 365.25.
                Numeric coordinates and targets are already year values.

        Returns:
            Projected climate data with time first and the original spatial
            coordinates. Each cell needs at least two distinct observation
            times with finite values, otherwise its projections are NaN.
        """
        if scenario not in self.scenarios:
            raise ValueError(f"Unknown scenario: {scenario}")

        years = years or [2050, 2100]

        dates = np.array([f"{year:04d}-01-01" for year in years], dtype="datetime64[D]")
        dated = np.issubdtype(historical_data["time"].dtype, np.datetime64)
        time_years = self._time_elapsed_years(historical_data)
        target_years = self._time_elapsed_years(
            historical_data, at=dates if dated else np.asarray(years)
        )
        data = historical_data.where(np.isfinite(historical_data))
        trend = self._calculate_trend(data, time_years)
        scenario_factor = self._get_scenario_factor(scenario)

        # The fitted line passes through the historical mean at the mean
        # elapsed time, so project from there (mean + slope * years is the
        # least-squares line evaluated at the target year).
        mean_time = (
            xr.DataArray(time_years, dims="time").where(data.notnull()).mean("time")
        )
        mean_data = data.mean("time")
        projections = []
        for date, elapsed in zip(dates, target_years, strict=True):
            projected = mean_data + trend * (elapsed - mean_time) * scenario_factor
            projected = projected.expand_dims(time=[date])
            projections.append(projected)

        return cast(xr.DataArray, xr.concat(projections, dim="time"))

    @staticmethod
    def _time_elapsed_years(
        data: xr.DataArray, *, at: np.ndarray | None = None
    ) -> np.ndarray:
        """Convert observations or targets to years from one fixed origin.

        Use the earliest year or the start of the earliest observed day,
        regardless of row order. Subtract whole days before adding sub-day
        offsets so long spans do not overflow a nanosecond timedelta.
        """
        times = np.asarray(data["time"].values)
        if times.size == 0:
            raise ValueError("historical data requires a nonempty time axis")
        if np.issubdtype(times.dtype, np.datetime64):
            if np.isnat(times).any():
                raise ValueError("time coordinates must be finite")
            points = times if at is None else at
            dates = points.astype("datetime64[D]")
            origin = times.min().astype("datetime64[D]")
            days = (dates - origin).astype(float)
            fraction = (points - dates) / np.timedelta64(1, "D")
            return (days + fraction) / 365.25
        years = times.astype(float)
        if not np.isfinite(years).all():
            raise ValueError("time coordinates must be finite")
        return (years if at is None else at) - years.min()

    def _calculate_trend(
        self, data: xr.DataArray, time_years: np.ndarray | None = None
    ) -> xr.DataArray:
        """Calculate linear trend (per year) from time series."""
        if time_years is None:
            time_years = self._time_elapsed_years(data)
        # Center the two variables on the same valid observations. Named
        # reductions keep all non-time dimensions and coordinates intact.
        y = data.where(np.isfinite(data))
        x = xr.DataArray(time_years, dims="time").where(y.notnull())
        # The mean of repeated fractional years can round away from the
        # common timestamp, leaving a spurious positive sum of squares.
        distinct = x.fillna(np.inf).min("time") < x.fillna(-np.inf).max("time")
        dx = x - x.mean("time")
        numerator = ((y - y.mean("time")) * dx).sum("time")
        denominator = (dx**2).sum("time")
        return numerator / denominator.where(distinct & (denominator > 0))

    def _get_scenario_factor(self, scenario: str) -> float:
        """Get scenario-specific scaling factor."""
        factors = {
            "ssp126": 0.5,  # Low emissions
            "ssp245": 1.0,  # Medium emissions
            "ssp370": 1.5,  # High emissions
            "ssp585": 2.0,  # Very high emissions
        }
        return factors.get(scenario, 1.0)
