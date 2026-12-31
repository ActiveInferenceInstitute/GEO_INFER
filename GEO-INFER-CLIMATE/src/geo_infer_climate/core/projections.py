"""
Climate projections module.

Handles climate change projections and scenario analysis.
"""

import logging
from datetime import timedelta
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
                coordinate (datetime, decoded CF dates or numeric years)
            scenario: Climate scenario (ssp126, ssp245, ssp370, ssp585)
            years: Target years, evaluated at January 1. For datetime
                observations both axes use elapsed days divided by 365.25.
                Decoded CF dates retain their calendar, with 360, 365 or
                366 days per year for fixed-length calendars. Numeric
                coordinates and targets are already year values.

        Returns:
            Projected climate data with time first and the original spatial
            coordinates. Each cell needs at least two distinct observation
            times with finite values, otherwise its projections are NaN.
        """
        if scenario not in self.scenarios:
            raise ValueError(f"Unknown scenario: {scenario}")

        years = years or [2050, 2100]

        time_years = self._time_elapsed_years(historical_data)
        time = historical_data["time"]
        first = time.values[0]
        cf_time = hasattr(first, "calendar")
        if cf_time:
            # Preserve the native CF calendar and its year-zero convention.
            january = first.replace(
                month=1, day=1, hour=0, minute=0, second=0, microsecond=0
            )
            dates = np.array(
                [january.replace(year=year) for year in years], dtype=object
            )
            targets = dates
        else:
            dates = np.array(
                [f"{year:04d}-01-01" for year in years], dtype="datetime64[D]"
            )
            targets = dates if isinstance(first, np.datetime64) else np.asarray(years)
        target_years = self._time_elapsed_years(historical_data, at=targets)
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

        result = cast(xr.DataArray, xr.concat(projections, dim="time"))
        if "units" in historical_data.attrs:
            result.attrs["units"] = historical_data.attrs["units"]
        if cf_time:
            for key in ("units", "calendar"):
                if key in time.encoding:
                    result["time"].encoding[key] = time.encoding[key]
        return result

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
        if times.dtype.kind == "O" and any(hasattr(t, "calendar") for t in times):
            # Validate the values even if the caller dropped the time index.
            # A generic cftime.datetime can represent different calendars.
            message = "time requires complete dates in one CF calendar"
            try:
                index = xr.CFTimeIndex(times)
            except (TypeError, ValueError) as exc:
                raise ValueError(message) from exc
            if len({(t.calendar, t.has_year_zero) for t in index}) != 1:
                raise ValueError(message)
            origin = min(index).replace(hour=0, minute=0, second=0, microsecond=0)
            fixed = {"360_day": 360, "noleap": 365, "all_leap": 366}
            year = timedelta(days=fixed.get(index.calendar, 365.25))
            points = times if at is None else at
            return np.fromiter(((t - origin) / year for t in points), dtype=float)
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
