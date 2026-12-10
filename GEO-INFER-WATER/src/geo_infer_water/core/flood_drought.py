"""Flood and drought analysis module."""

import logging
from numbers import Integral

import numpy as np
import xarray as xr

logger = logging.getLogger(__name__)


class FloodDroughtAnalyzer:
    """Analyze flood and drought risks."""

    def __init__(self, config: dict | None = None):
        """Initialize flood/drought analyzer."""
        self.config = config or {}

    @staticmethod
    def score_flood_warnings(
        counts: xr.DataArray, *, missed_flood_cost: int, false_alarm_cost: int
    ) -> xr.Dataset:
        """Fit a warning action for each observation in a historical count table.

        Args:
            counts: Nonnegative integer counts. The labelled `outcome` dimension
                contains `dry` and `flood` in either order. The remaining dimensions
                describe what the decision maker observes, for example cell and gauge
                reading. Pool cases before calling this method to fit a coarser policy.
            missed_flood_cost: Loss for withholding a warning on a flood case.
            false_alarm_cost: Loss for warning on a dry case. Both costs are
                nonnegative integer loss units. Correct decisions cost zero.

        Returns:
            An xarray dataset on the observation dimensions. `warn_loss` and
            `no_warning_loss` are total loss units for the two actions. `minimum_loss`
            gives the smaller total and `case_count` gives the exposure. `action`
            distinguishes a positive-support tie from an observation with no cases.
        """
        costs = (missed_flood_cost, false_alarm_cost)
        if any(
            isinstance(c, bool) or not isinstance(c, Integral) or c < 0 for c in costs
        ):
            raise ValueError("warning costs must be nonnegative integers")
        if "outcome" not in counts.dims or "outcome" not in counts.coords:
            raise ValueError("counts requires a labelled outcome dimension")
        labels = counts.get_index("outcome")
        if len(labels) != 2 or set(labels) != {"dry", "flood"}:
            raise ValueError("outcome labels must contain dry and flood exactly once")
        values = counts.to_numpy()
        if values.dtype.kind not in "iu" or (values < 0).any():
            raise ValueError("counts must be nonnegative integers")
        miss_cost, alarm_cost = map(int, costs)
        # Bound both products and any sums of the resulting loss/count arrays.
        # Python integers preserve exact totals when a fixed-width dtype is too small.
        bound = (
            max(1, values.size)
            * max(1, int(values.max(initial=0)))
            * max(1, miss_cost, alarm_cost)
        )
        dtype = np.int64 if bound <= np.iinfo(np.int64).max else object
        table = counts.copy(data=values.astype(dtype, copy=False))
        dry = table.sel(outcome="dry", drop=True)
        floods = table.sel(outcome="flood", drop=True)
        cases = dry + floods
        warn = dry * alarm_cost
        withhold = floods * miss_cost
        action = xr.where(
            warn < withhold, "warn", xr.where(withhold < warn, "no warning", "tie")
        )
        return xr.Dataset(
            {
                "case_count": cases,
                "warn_loss": warn,
                "no_warning_loss": withhold,
                "minimum_loss": xr.where(warn <= withhold, warn, withhold),
                "action": xr.where(cases == 0, "no cases", action),
            }
        )

    def assess_flood_risk(
        self,
        precipitation: xr.DataArray,
        elevation: xr.DataArray,
        soil_saturation: xr.DataArray | None = None,
    ) -> xr.Dataset:
        """
        Assess flood risk.

        Flood risk is a simple equal-weight composite of binary hazard
        indicators: the temporal frequency of extreme precipitation (days
        above the 95th percentile) and membership in the low-elevation
        band (below the 20th percentile). When soil saturation is
        supplied, a third saturated-soil indicator (saturation > 0.8)
        is averaged in with the same weight. Each indicator contributes
        0/1 and the composite is the arithmetic mean, so a cell at high
        elevation with frequent extreme rain can score the same as a
        low-elevation cell with moderate rain; the weighting is a
        deliberate first-order screening heuristic, not a calibrated
        flood model.

        Args:
            precipitation: Precipitation data (time, lat, lon)
            elevation: Elevation data (lat, lon)
            soil_saturation: Optional soil saturation data (0-1)

        Returns:
            Flood risk assessment
        """
        # Extreme precipitation
        precip_threshold = precipitation.quantile(0.95, dim="time").drop_vars(
            "quantile"
        )
        extreme_precip = precipitation > precip_threshold

        # Low elevation (flood-prone areas)
        elevation_threshold = elevation.quantile(0.2).drop_vars("quantile")
        low_elevation = elevation < elevation_threshold

        indicators = [
            extreme_precip.astype(float).mean(dim="time"),
            low_elevation.astype(float),
        ]
        if soil_saturation is not None:
            # Saturated soil increases risk
            saturated = soil_saturation > 0.8
            indicators.append(saturated.astype(float))
        flood_risk = sum(indicators) / len(indicators)

        return xr.Dataset(
            {
                "flood_risk": flood_risk,
                "extreme_precipitation": extreme_precip,
                "low_elevation": low_elevation,
            }
        )

    def assess_drought_risk(
        self,
        precipitation: xr.DataArray,
        evapotranspiration: xr.DataArray | None = None,
        soil_moisture: xr.DataArray | None = None,
    ) -> xr.Dataset:
        """
        Assess drought risk.

        Args:
            precipitation: Precipitation data
            evapotranspiration: Optional ET data
            soil_moisture: Optional soil moisture data

        Returns:
            Drought risk assessment. The ``water_deficit`` variable is
            ``None`` when no ET data is supplied.
        """
        # Low precipitation
        precip_threshold = precipitation.quantile(0.1, dim="time")
        low_precip = precipitation < precip_threshold

        # Water deficit (None when no ET data is supplied)
        water_deficit = None
        if evapotranspiration is not None:
            water_deficit = evapotranspiration - precipitation
            deficit_threshold = water_deficit.quantile(0.9)
            high_deficit = water_deficit > deficit_threshold
        else:
            high_deficit = low_precip

        indicators = [low_precip.astype(float), high_deficit.astype(float)]
        if soil_moisture is not None:
            # Low soil moisture increases risk
            low_moisture = soil_moisture < soil_moisture.quantile(0.2)
            indicators.append(low_moisture.astype(float))
        drought_risk = sum(indicators) / len(indicators)

        return xr.Dataset(
            {
                "drought_risk": drought_risk,
                "low_precipitation": low_precip,
                "water_deficit": water_deficit,
            }
        )
