"""
Extreme weather event analysis module.
"""

import logging
from typing import Any
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from itertools import pairwise
import numpy as np
import xarray as xr
from scipy import stats

logger = logging.getLogger(__name__)


class ExtremeEventType(Enum):
    """Types of extreme events."""

    HEATWAVE = "heatwave"
    COLDSPELL = "coldspell"
    DROUGHT = "drought"
    FLOOD = "flood"
    STORM = "storm"
    EXTREME_PRECIPITATION = "extreme_precipitation"
    COMPOUND = "compound"


class Severity(Enum):
    """Event severity levels."""

    MINOR = "minor"
    MODERATE = "moderate"
    SEVERE = "severe"
    EXTREME = "extreme"
    CATASTROPHIC = "catastrophic"


@dataclass
class ExtremeEvent:
    """Extreme weather event."""

    event_id: str
    event_type: ExtremeEventType
    start_date: str
    end_date: str
    duration_days: int
    peak_value: float
    severity: Severity
    location: tuple[float, float] | None = None
    area_km2: float | None = None
    return_period_years: float | None = None


class ExtremeEventAnalyzer:
    """
    Comprehensive extreme weather event analyzer.

    Provides analysis of:
    - Heatwaves and cold spells
    - Droughts and floods
    - Extreme precipitation
    - Compound events
    - Return period calculation
    - Climate indices
    """

    def __init__(self, config: dict | None = None):
        """
        Initialize extreme event analyzer.

        Args:
            config: Configuration dictionary
        """
        self.config = config or {}

        # Event thresholds
        self.thresholds = {
            "heatwave_percentile": 90.0,
            "coldspell_percentile": 10.0,
            "drought_percentile": 10.0,
            "flood_percentile": 95.0,
            "extreme_precip_percentile": 99.0,
        }

        # Event registry
        self.event_registry: list[ExtremeEvent] = []

    def detect_heatwaves(
        self,
        temperature: xr.DataArray,
        threshold_percentile: float = 90.0,
        min_duration: int = 3,
    ) -> dict[str, Any]:
        """
        Detect heatwave events.

        Args:
            temperature: Temperature data
            threshold_percentile: Percentile threshold for heatwave
            min_duration: Minimum duration in days

        Returns:
            Dictionary with heatwave detection results.
        """
        threshold = float(temperature.quantile(threshold_percentile / 100.0))
        values = temperature.values
        if np.nanmax(values) == np.nanmin(values):
            above_threshold = np.zeros_like(values, dtype=bool)
        else:
            above_threshold = values >= threshold

        events = []
        for cell, event_start, event_end in self._iter_runs(above_threshold):
            if event_end - event_start < min_duration:
                continue
            if values.ndim == 1:
                segment = values[event_start:event_end]
                location: dict[str, Any] = {}
            else:
                lat_idx, lon_idx = np.unravel_index(cell, values.shape[1:])
                segment = values[event_start:event_end, lat_idx, lon_idx]
                location = {"cell": [int(lat_idx), int(lon_idx)]}
            events.append(
                {
                    **location,
                    "start_index": event_start,
                    "end_index": event_end - 1,
                    "duration_days": event_end - event_start,
                    "max_temp": float(np.max(segment)),
                    "mean_temp": float(np.mean(segment)),
                }
            )

        return {
            "threshold_temp": threshold,
            "threshold_percentile": threshold_percentile,
            "min_duration": min_duration,
            "events_detected": len(events),
            "events": events,
            "total_hot_days": int(np.sum(above_threshold)),
        }

    def detect_droughts(
        self,
        precipitation: xr.DataArray,
        threshold_percentile: float = 10.0,
        min_duration: int = 30,
    ) -> dict[str, Any]:
        """
        Detect drought events from precipitation data.

        A drought is a run of consecutive time steps whose precipitation is
        at or below the given percentile threshold (computed over all
        cells). Runs shorter than ``min_duration`` are discarded.

        Args:
            precipitation: Precipitation data; first dimension is time
            threshold_percentile: Percentile threshold for drought
            min_duration: Minimum duration in time steps

        Returns:
            Dictionary with drought detection results.
        """
        threshold = float(precipitation.quantile(threshold_percentile / 100.0))

        values = precipitation.values
        if np.nanmax(values) == np.nanmin(values):
            below_threshold = np.zeros_like(values, dtype=bool)
        else:
            below_threshold = values <= threshold

        events = []
        for cell, event_start, event_end in self._iter_runs(below_threshold):
            if event_end - event_start < min_duration:
                continue
            if values.ndim == 1:
                segment = values[event_start:event_end]
                location: dict[str, Any] = {}
            else:
                lat_idx, lon_idx = np.unravel_index(cell, values.shape[1:])
                segment = values[event_start:event_end, lat_idx, lon_idx]
                location = {"cell": [int(lat_idx), int(lon_idx)]}
            events.append(
                {
                    **location,
                    "start_index": event_start,
                    "end_index": event_end - 1,
                    "duration_days": event_end - event_start,
                    "min_precip": float(np.min(segment)),
                    "mean_precip": float(np.mean(segment)),
                }
            )

        return {
            "threshold_precip": threshold,
            "threshold_percentile": threshold_percentile,
            "min_duration": min_duration,
            "events_detected": len(events),
            "events": events,
            "total_dry_days": int(np.sum(below_threshold)),
        }

    def detect_cold_spells(
        self,
        temperature: xr.DataArray,
        threshold_percentile: float = 10.0,
        min_duration: int = 3,
    ) -> dict[str, Any]:
        """
        Detect cold spell events.

        Args:
            temperature: Temperature data
            threshold_percentile: Percentile for cold threshold
            min_duration: Minimum consecutive days

        Returns:
            Cold spell detection results
        """
        threshold = float(temperature.quantile(threshold_percentile / 100.0))

        values = temperature.values

        if np.nanmax(values) == np.nanmin(values):
            below_threshold = np.zeros_like(values, dtype=bool)
        else:
            below_threshold = values <= threshold

        events = []
        for cell, event_start, event_end in self._iter_runs(below_threshold):
            if event_end - event_start < min_duration:
                continue
            if values.ndim == 1:
                segment = values[event_start:event_end]
                location = {}
            else:
                lat_idx, lon_idx = np.unravel_index(cell, values.shape[1:])
                segment = values[event_start:event_end, lat_idx, lon_idx]
                location = {"cell": [int(lat_idx), int(lon_idx)]}
            events.append(
                {
                    **location,
                    "start_index": event_start,
                    "end_index": event_end - 1,
                    "duration_days": event_end - event_start,
                    "min_temp": float(np.min(segment)),
                    "mean_temp": float(np.mean(segment)),
                }
            )

        return {
            "threshold_temp": threshold,
            "threshold_percentile": threshold_percentile,
            "min_duration": min_duration,
            "events_detected": len(events),
            "events": events,
            "total_cold_days": int(np.sum(below_threshold)),
        }

    @staticmethod
    def _time_first(
        data: xr.DataArray,
        match: xr.DataArray | None = None,
        *,
        reference: bool = False,
    ) -> xr.DataArray:
        """Put time first and require paired fields to describe the same cells."""
        if "time" not in data.dims:
            if data.ndim != 1:
                raise ValueError("gridded inputs require a time dimension")
            data = data.rename({data.dims[0]: "time"})
        if not data.sizes["time"]:
            raise ValueError("time must be nonempty")
        if match is None:
            return data.transpose("time", ...)
        if set(data.dims) != set(match.dims):
            raise ValueError("paired fields must have the same dimensions")
        data = data.transpose(*match.dims)
        # A reference period may have different dates, never a different grid.
        for dim in match.dims:
            if reference and dim == "time":
                continue
            if data.sizes[dim] != match.sizes[dim]:
                raise ValueError(f"paired fields must have matching {dim} coordinates")
        # An unlabeled axis can be identified entirely by auxiliary coordinates
        # such as station_id(site) or easting(y, x). Check both directions.
        for name in sorted(set(data.coords) | set(match.coords), key=str):
            if reference and name == "time":
                continue
            if name not in data.coords or name not in match.coords:
                raise ValueError(f"paired fields must have matching {name} coordinates")
            left = data.coords[name].variable
            right = match.coords[name].variable
            # Equal numbers need equal physical units. Descriptive attributes
            # (e.g. long_name) can differ, as can the storage origin of decoded
            # dates. An unlabeled unit cannot establish a match to a named one.
            if left.attrs.get("units") != right.attrs.get("units"):
                raise ValueError(f"paired fields must have matching {name} units")
            # Undecoded CF day counts can refer to different calendar dates
            # even when the counts, time units and reference epoch agree.
            if left.attrs.get("calendar") != right.attrs.get("calendar"):
                raise ValueError(f"paired fields must have matching {name} calendars")
            # A grid mapping often stores the same scalar zero for unrelated
            # projections. Its defining values are in the coordinate attributes.
            mapping = (
                name in ("spatial_ref", "crs")
                or "grid_mapping_name" in left.attrs
                or "grid_mapping_name" in right.attrs
            )
            if not (left.identical(right) if mapping else left.equals(right)):
                raise ValueError(f"paired fields must have matching {name} coordinates")
        return data

    @staticmethod
    def _day_breaks(data: xr.DataArray) -> np.ndarray | None:
        """Mark gaps in a dated daily series. Undated rows are successive days."""
        times = data["time"].values
        units = data["time"].attrs.get("units")
        if (
            times.dtype.kind in "iuf"
            and isinstance(units, str)
            and "since" in units.lower().split()
        ):
            # Numeric CF timestamps are dates too. Decode only the coordinate
            # so a missing calendar day interrupts a run even on raw inputs.
            try:
                axis = xr.Dataset(coords={"time": data["time"].variable})
                times = xr.decode_cf(axis)["time"].values
            except (ValueError, TypeError, OverflowError, ImportError) as exc:
                raise ValueError("invalid CF time coordinates") from exc
            if times.dtype.kind not in "MO":
                raise ValueError("undecoded CF time coordinates")
        if times.dtype.kind == "O" and any(
            isinstance(t, (date, np.datetime64)) for t in times
        ):
            # Python dates can remain objects even on an indexed time axis.
            # Keep a datetime's own calendar day, including across UTC offsets.
            if not all(isinstance(t, (date, np.datetime64)) for t in times):
                raise ValueError(
                    "daily time coordinates must not contain missing dates or mixed labels"
                )
            try:
                times = np.array(
                    [t.date() if isinstance(t, datetime) else t for t in times],
                    dtype="datetime64[D]",
                )
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(
                    "daily time coordinates must not contain missing dates"
                ) from exc
        if np.issubdtype(times.dtype, np.datetime64):
            days = times.astype("datetime64[D]")
            if np.isnat(days).any():
                raise ValueError(
                    "daily time coordinates must not contain missing dates"
                )
            intervals = np.diff(days).astype(np.int64)
        elif times.dtype.kind == "O" and any(hasattr(t, "calendar") for t in times):
            # A CF coordinate survives drop_indexes("time"). Validate the
            # values themselves, then subtract midnights in their own calendar
            # (including 30 February on a 360-day axis).
            try:
                days = xr.CFTimeIndex(times).floor("D")
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    "daily time coordinates require complete dates in one CF calendar"
                ) from exc
            intervals = np.fromiter(
                ((end - start).days for start, end in pairwise(days)),
                dtype=np.int64,
            )
        else:
            return None
        if np.any(intervals <= 0):
            raise ValueError("daily time coordinates must be distinct and increasing")
        return np.r_[False, intervals != 1]

    @staticmethod
    def _iter_runs(
        above: np.ndarray, breaks: np.ndarray | None = None
    ) -> Iterator[tuple[int, int, int]]:
        """Yield (cell, start, exclusive end) of True runs along the time axis.

        Optional breaks mark observations that cannot continue a previous run.
        """
        flat = above.reshape(above.shape[0], -1)
        for cell in range(flat.shape[1]):
            hot_indices = np.flatnonzero(flat[:, cell])
            if hot_indices.size == 0:
                continue
            split = np.diff(hot_indices) > 1
            if breaks is not None:
                split |= breaks[hot_indices[1:]]
            for run in np.split(hot_indices, np.flatnonzero(split) + 1):
                yield cell, int(run[0]), int(run[-1]) + 1

    @staticmethod
    def _threshold_mask(
        values: np.ndarray, percentile: float, *, high: bool
    ) -> tuple[np.ndarray, np.ndarray]:
        """Finite, cell-local percentiles and inclusive exceedance masks."""
        if not 0 <= percentile <= 100:
            raise ValueError("percentile must be in [0, 100]")
        columns = values.reshape(values.shape[0], -1)
        valid = np.isfinite(columns)
        populated = valid.any(axis=0)
        thresholds = np.full(columns.shape[1], np.nan)
        if populated.any():
            clean = np.where(valid, columns, np.nan)[:, populated]
            thresholds[populated] = np.nanpercentile(clean, percentile, axis=0)
        # A tied threshold at the opposite extreme must not make an entire
        # constant or mostly zero background into a single prolonged event.
        if high:
            baseline = np.min(np.where(valid, columns, np.inf), axis=0)
            mask = (columns >= thresholds) & (columns > baseline)
        else:
            baseline = np.max(np.where(valid, columns, -np.inf), axis=0)
            mask = (columns <= thresholds) & (columns < baseline)
        return thresholds.reshape(values.shape[1:]), (mask & valid).reshape(
            values.shape
        )

    def detect_floods(
        self,
        streamflow: xr.DataArray,
        threshold_percentile: float = 95.0,
        min_duration: int = 1,
    ) -> dict[str, Any]:
        """Detect daily high-flow runs independently at each grid cell.

        For a grid, thresholds follow the non-time dimensions in input
        order and each event carries the corresponding zero-based indices.
        A zero threshold gives an undefined (None) exceedance factor.
        """
        flow = self._time_first(streamflow)
        values = flow.values
        threshold, above = self._threshold_mask(values, threshold_percentile, high=True)
        events = []
        for cell, start, end in self._iter_runs(above, self._day_breaks(flow)):
            if end - start < min_duration:
                continue
            index = np.unravel_index(cell, values.shape[1:])
            segment = values[(slice(start, end), *index)]
            peak = float(np.max(segment))
            level = float(threshold[index])
            events.append(
                {
                    **({"cell": list(map(int, index))} if index else {}),
                    "start_index": start,
                    "end_index": end - 1,
                    "duration_days": end - start,
                    "peak_flow": peak,
                    "mean_flow": float(np.mean(segment)),
                    "exceedance_factor": peak / level if level else None,
                }
            )

        return {
            "threshold_flow": np.where(
                np.isfinite(threshold), threshold, None
            ).tolist(),
            "threshold_percentile": threshold_percentile,
            "events_detected": len(events),
            "events": events,
            "max_peak": max((e["peak_flow"] for e in events), default=None),
        }

    def calculate_return_period(
        self, data: xr.DataArray, value: float, method: str = "gev"
    ) -> dict[str, Any]:
        """
        Estimate an upper-tail return period from one series of annual maxima.

        Each finite observation represents one independent year. The default
        fits a three-parameter GEV by maximum likelihood. SciPy uses shape
        c = -xi. A value beyond a fitted upper endpoint has zero exceedance
        probability and no finite return period (None).
        """
        if method not in {"empirical", "gev", "gumbel"}:
            raise ValueError(f"unsupported return period method: {method!r}")
        if data.ndim != 1 or not np.isfinite(value):
            raise ValueError("expected one series of annual maxima and a finite value")
        values = data.values[np.isfinite(data.values)]
        n = len(values)
        if n == 0:
            raise ValueError("at least one finite observation is required")

        if method == "empirical":
            # Weibull plotting position of the closest observation.
            values = np.sort(values)[::-1]
            rank = int(np.argmin(np.abs(values - value))) + 1
            exceedance_prob = rank / (n + 1)
        elif method == "gumbel":
            beta = np.std(values) * np.sqrt(6) / np.pi
            if beta <= 0:
                raise ValueError("Gumbel fit requires varying annual maxima")
            mu = np.mean(values) - np.euler_gamma * beta
            exceedance_prob = float(stats.gumbel_r.sf(value, loc=mu, scale=beta))
        else:
            if np.unique(values).size < 3:
                raise ValueError(
                    "GEV fit requires at least three distinct finite maxima"
                )
            c, loc, scale = stats.genextreme.fit(values)
            if not np.isfinite([c, loc, scale]).all() or scale <= 0:
                raise ValueError("invalid fitted GEV parameters")
            exceedance_prob = float(stats.genextreme.sf(value, c, loc=loc, scale=scale))
        if not 0 <= exceedance_prob <= 1:
            raise ValueError("invalid fitted exceedance probability")
        estimated_rp = 1 / exceedance_prob if exceedance_prob > 0 else float("inf")

        # Classify severity based on return period
        if estimated_rp < 5:
            severity = Severity.MINOR
        elif estimated_rp < 20:
            severity = Severity.MODERATE
        elif estimated_rp < 50:
            severity = Severity.SEVERE
        elif estimated_rp < 100:
            severity = Severity.EXTREME
        else:
            severity = Severity.CATASTROPHIC

        return {
            "value": float(value),
            "method": method,
            "return_period_years": (
                float(estimated_rp) if estimated_rp != float("inf") else None
            ),
            "exceedance_probability": float(exceedance_prob),
            "severity": severity.value,
            "historical_stats": {
                "mean": float(np.mean(values)),
                "std": float(np.std(values)),
                "max": float(np.max(values)),
                "min": float(np.min(values)),
            },
        }

    def detect_compound_events(
        self,
        temperature: xr.DataArray,
        precipitation: xr.DataArray,
        temp_threshold_percentile: float = 90.0,
        precip_threshold_percentile: float = 10.0,
    ) -> dict[str, Any]:
        """
        Detect coincident hot and dry runs with cell-local percentiles.

        Dimensions may be transposed. Coordinate values and units must
        match. Counts and frequency use paired finite cell-days. Thresholds
        and correlations are scalars for a series or nested lists in the
        temperature field's non-time dimension order. Undefined correlations
        and frequencies are None.
        """
        temp = self._time_first(temperature)
        rain = self._time_first(precipitation, temp)
        tx, pr = temp.values, rain.values
        paired = np.isfinite(tx) & np.isfinite(pr)
        temp_threshold, hot = self._threshold_mask(
            np.where(paired, tx, np.nan), temp_threshold_percentile, high=True
        )
        precip_threshold, dry = self._threshold_mask(
            np.where(paired, pr, np.nan), precip_threshold_percentile, high=False
        )
        compound = hot & dry
        events = []
        for cell, start, end in self._iter_runs(compound, self._day_breaks(temp)):
            index = np.unravel_index(cell, tx.shape[1:])
            segment = (slice(start, end), *index)
            events.append(
                {
                    **({"cell": list(map(int, index))} if index else {}),
                    "start_index": start,
                    "end_index": end - 1,
                    "duration_days": end - start,
                    "max_temp": float(np.max(tx[segment])),
                    "mean_precip": float(np.mean(pr[segment])),
                }
            )

        correlations = np.full(tx.shape[1:], None, dtype=object)
        for index in np.ndindex(tx.shape[1:]):
            series = (slice(None), *index)
            valid = paired[series]
            x, y = tx[series][valid], pr[series][valid]
            if x.size > 1 and np.ptp(x) > 0 and np.ptp(y) > 0:
                correlations[index] = float(np.corrcoef(x, y)[0, 1])

        days = int(paired.sum())
        count = int(compound.sum())
        return {
            "compound_type": "hot_and_dry",
            "temp_threshold": np.where(
                np.isfinite(temp_threshold), temp_threshold, None
            ).tolist(),
            "precip_threshold": np.where(
                np.isfinite(precip_threshold), precip_threshold, None
            ).tolist(),
            "days_analyzed": days,
            "compound_days": count,
            "compound_frequency": 100 * count / days if days else None,
            "events_detected": len(events),
            "events": events,
            "correlation": correlations.tolist(),
        }

    def calculate_climate_indices(
        self,
        temperature: xr.DataArray,
        precipitation: xr.DataArray | None = None,
        *,
        tmin: xr.DataArray | None = None,
        reference_temperature: xr.DataArray | None = None,
    ) -> dict[str, Any]:
        """Summarize one reporting period of daily maxima (TX, degrees C).

        Optional precipitation is in mm/day and tmin is daily minimum
        temperature (TN, degrees C). Without TN, TNn and FD0 are unavailable
        (None) and DTR is omitted. Coordinates, including auxiliary station
        identifiers and grid mappings, must match across fields. A separate
        reference period can have different time labels. In either period,
        decoded dates must increase strictly by calendar day. Gaps are allowed.

        Following the index definitions summarized by Zhang et al. (2011,
        doi:10.1002/wcc.147), TX90p and TX10p are percentages and WSDI counts
        days in runs of at least six days. Thresholds pool daily maxima over
        a supplied reference period or, by default, the reporting period at
        each cell. These are ETCCDI-style summaries without calendar-day windows, in-base
        bootstrapping or annual completeness rules. Missing days break spells.
        Grid results are nested lists in non-time dimension order.
        """
        tx = self._time_first(temperature)
        breaks = self._day_breaks(tx)
        tn = self._time_first(tmin, tx).values if tmin is not None else None
        rain = (
            self._time_first(precipitation, tx).values
            if precipitation is not None
            else None
        )
        maxima = tx.values
        reference = maxima
        if reference_temperature is not None:
            base = self._time_first(reference_temperature, tx, reference=True)
            # Gaps are allowed, but a duplicate day would receive double
            # weight in the pooled percentile at every cell.
            self._day_breaks(base)
            reference = base.values
        shape = tx.shape[1:]
        fields: dict[str, np.ndarray] = {}
        for index in np.ndindex(shape):
            series = (slice(None), *index)
            summary = self._cell_climate_indices(
                maxima[series],
                reference[series],
                tn[series] if tn is not None else None,
                rain[series] if rain is not None else None,
                breaks,
            )
            for name, value in summary.items():
                if name not in fields:
                    fields[name] = np.empty(shape, dtype=object)
                fields[name][index] = value

        descriptions = {
            "TXx": "Maximum daily maximum temperature (°C)",
            "TNn": "Minimum daily minimum temperature (°C, requires tmin)",
            "TX90p": "Percent of valid days with TX above the reference 90th percentile",
            "TX10p": "Percent of valid days with TX below the reference 10th percentile",
            "DTR": "Mean paired daily temperature range TX minus TN (°C)",
            "SU25": "Summer days (TX > 25°C)",
            "FD0": "Frost days (TN < 0°C, requires tmin)",
            "WSDI": "Days in runs of at least six days with TX above the reference 90th percentile",
            "PRCPTOT": "Total wet-day precipitation (days with at least 1 mm)",
            "RX1day": "Maximum one-day precipitation (mm)",
            "SDII": "Mean wet-day precipitation (mm/day)",
            "R10mm": "Days with at least 10 mm",
            "R20mm": "Days with at least 20 mm",
            "CDD": "Maximum consecutive dry days (< 1 mm)",
            "CWD": "Maximum consecutive wet days (>= 1 mm)",
        }
        return {
            "indices": {name: values.tolist() for name, values in fields.items()},
            "description": {name: descriptions[name] for name in fields},
        }

    def _cell_climate_indices(
        self,
        tx: np.ndarray,
        reference: np.ndarray,
        tn: np.ndarray | None,
        rain: np.ndarray | None,
        breaks: np.ndarray | None,
    ) -> dict[str, float | int | None]:
        """Compute daily indices without conflating stations or closing gaps."""
        valid = np.isfinite(tx)
        base = reference[np.isfinite(reference)]
        indices: dict[str, float | int | None] = {
            "TXx": float(tx[valid].max()) if valid.any() else None,
            "TNn": None,
            "TX90p": None,
            "TX10p": None,
            "SU25": int(np.sum(tx[valid] > 25)) if valid.any() else None,
            "FD0": None,
            "WSDI": None,
        }
        if valid.any() and base.size:
            p10, p90 = np.percentile(base, [10, 90])
            warm = valid & (tx > p90)
            indices["TX90p"] = 100 * int(warm.sum()) / int(valid.sum())
            indices["TX10p"] = 100 * float(np.mean(tx[valid] < p10))
            indices["WSDI"] = sum(
                end - start
                for _, start, end in self._iter_runs(warm, breaks)
                if end - start >= 6
            )

        if tn is not None:
            available = np.isfinite(tn)
            if available.any():
                indices["TNn"] = float(tn[available].min())
                indices["FD0"] = int(np.sum(tn[available] < 0))
            paired = available & valid
            indices["DTR"] = (
                float(np.mean(tx[paired] - tn[paired])) if paired.any() else None
            )

        if rain is not None:
            valid_rain = np.isfinite(rain) & (rain >= 0)
            wet = valid_rain & (rain >= 1)
            dry = valid_rain & (rain < 1)
            indices["PRCPTOT"] = float(rain[wet].sum()) if valid_rain.any() else None
            indices["RX1day"] = (
                float(rain[valid_rain].max()) if valid_rain.any() else None
            )
            indices["SDII"] = float(rain[wet].mean()) if wet.any() else None
            for name, amount in (("R10mm", 10), ("R20mm", 20)):
                indices[name] = (
                    int(np.sum(rain[valid_rain] >= amount))
                    if valid_rain.any()
                    else None
                )
            for name, mask in (("CDD", dry), ("CWD", wet)):
                lengths = (
                    end - start for _, start, end in self._iter_runs(mask, breaks)
                )
                indices[name] = max(lengths, default=0) if valid_rain.any() else None
        return indices

    def register_event(self, event: ExtremeEvent) -> str:
        """Register an extreme event."""
        self.event_registry.append(event)
        logger.info(f"Registered {event.event_type.value} event: {event.event_id}")
        return event.event_id

    def get_event_statistics(self) -> dict[str, Any]:
        """Get statistics on registered events."""
        if not self.event_registry:
            return {"error": "No events registered"}

        by_type: dict[str, dict[str, Any]] = {}
        for event in self.event_registry:
            etype = event.event_type.value
            if etype not in by_type:
                by_type[etype] = {
                    "count": 0,
                    "total_duration": 0,
                    "avg_duration": 0.0,
                    "severities": {},
                }
            by_type[etype]["count"] += 1
            by_type[etype]["total_duration"] += event.duration_days

            sev = event.severity.value
            severities: dict[str, int] = by_type[etype]["severities"]
            severities[sev] = severities.get(sev, 0) + 1

        # Calculate averages
        for etype in by_type:
            by_type[etype]["avg_duration"] = (
                by_type[etype]["total_duration"] / by_type[etype]["count"]
            )

        return {"total_events": len(self.event_registry), "by_type": by_type}
