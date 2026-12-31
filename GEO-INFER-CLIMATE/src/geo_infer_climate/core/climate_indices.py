"""
Climate indices calculation module.

Implements calculation of various climate indices including:
- Standardized Precipitation Index (SPI)
- Palmer-style drought index (first-order moisture anomaly)
- Heat indices
- Climate extremes indices
"""

import logging
from typing import cast

import numpy as np
import xarray as xr
from scipy import stats

logger = logging.getLogger(__name__)


class ClimateIndicesCalculator:
    """
    Calculate climate indices from climate data.

    Supports SPI, a first-order Palmer-style drought index, heat indices,
    and climate extremes.
    """

    def __init__(self, config: dict | None = None):
        """
        Initialize climate indices calculator.

        Args:
            config: Configuration dictionary
        """
        self.config = config or {}

    def calculate_spi(
        self,
        precipitation: xr.DataArray,
        timescale: int = 3,
        distribution: str = "gamma",
    ) -> xr.DataArray:
        """
        Calculate Standardized Precipitation Index (SPI).

        Args:
            precipitation: Precipitation data array with a ``time`` dimension
            timescale: Accumulation timescale in months
            distribution: Distribution type ('gamma' or 'normal')

        Returns:
            SPI values in the input dimension order. The gamma fit pools
            complete windows at each cell. Negative and non-finite amounts
            are missing, and a cell without two distinct positive totals
            has no identifiable gamma fit (NaN).
        """
        if distribution == "gamma":
            # Mask before rolling so an invalid amount cannot offset a wet day.
            precipitation = precipitation.where(
                np.isfinite(precipitation) & (precipitation >= 0)
            )

        # Accumulate precipitation over timescale
        if timescale > 1:
            precip_accum = precipitation.rolling(time=timescale, center=False).sum()
        else:
            precip_accum = precipitation

        # Calculate SPI using the requested distribution
        if distribution == "gamma":
            spi = self._spi_gamma(precip_accum)
        elif distribution == "normal":
            spi = self._spi_normal(precip_accum)
        else:
            raise ValueError(
                f"climate_indices.calculate_spi: unsupported distribution "
                f"{distribution!r}; expected 'gamma' or 'normal'"
            )

        spi.name = f"SPI_{timescale}"
        return spi

    def _spi_gamma(self, precip: xr.DataArray) -> xr.DataArray:
        """Calculate SPI using the gamma distribution.

        The gamma distribution is fit independently for every grid cell
        (i.e. along the ``time`` dimension only) using
        :func:`xarray.apply_ufunc`, so the time axis may appear in any
        position and arbitrary leading dimensions (``lat``, ``lon``, ...)
        are handled per cell.

        Use the mixed-distribution correction H(0) = q and
        H(x) = q + (1 - q) G(x) for x > 0. This full-record fit does
        not stratify observations by calendar month.
        """

        def _spi_gamma_1d(values: np.ndarray) -> np.ndarray:
            result = np.full(values.shape, np.nan)
            wet = np.isfinite(values) & (values > 0)
            dry = values == 0
            positive = values[wet]
            if positive.size < 2 or positive.min() == positive.max():
                return result

            try:
                alpha, _, beta = stats.gamma.fit(positive, floc=0)
            except (ValueError, RuntimeError, ArithmeticError) as exc:
                logger.warning("Error fitting gamma distribution: %s", exc)
                return result

            # The dry mass belongs to the mixed CDF, outside the gamma fit.
            n_dry = np.count_nonzero(dry)
            q = n_dry / (n_dry + positive.size)
            if n_dry:
                result[dry] = stats.norm.ppf(q)
            cdf = stats.gamma.cdf(positive, alpha, loc=0.0, scale=beta)
            prob = q + (1.0 - q) * cdf
            result[wet] = stats.norm.ppf(np.clip(prob, 1e-9, 1.0 - 1e-9))
            return result

        spi = xr.apply_ufunc(
            _spi_gamma_1d,
            precip,
            input_core_dims=[["time"]],
            output_core_dims=[["time"]],
            vectorize=True,
            dask="forbidden",
            keep_attrs=True,
        )
        return spi.transpose(*precip.dims)

    def _spi_normal(self, precip: xr.DataArray) -> xr.DataArray:
        """Calculate SPI using normal distribution."""
        mean = precip.mean(dim="time")
        std = precip.std(dim="time")

        spi = (precip - mean) / std
        return spi

    def calculate_heat_index(
        self, temperature: xr.DataArray, humidity: xr.DataArray | None = None
    ) -> xr.DataArray:
        """
        Calculate heat index (apparent temperature).

        Args:
            temperature: Temperature in Celsius
            humidity: Relative humidity (0-100) if available

        Returns:
            Heat index values
        """
        if humidity is not None:
            # Full heat index calculation with humidity
            hi = self._heat_index_with_humidity(temperature, humidity)
        else:
            # Temperature-only index basis
            hi = temperature.copy()
            hi.name = "heat_index"

        return hi

    def _heat_index_with_humidity(
        self, temp: xr.DataArray, rh: xr.DataArray
    ) -> xr.DataArray:
        """Calculate heat index using temperature and humidity."""
        # Heat index formula (Rothfusz equation approximation)
        hi = temp.copy()

        # Convert to Fahrenheit for calculation
        temp_f = temp * 9 / 5 + 32

        # Heat index calculation
        hi_values = (
            -42.379
            + 2.04901523 * temp_f
            + 10.14333127 * rh
            - 0.22475541 * temp_f * rh
            - 6.83783e-3 * temp_f**2
            - 5.481717e-2 * rh**2
            + 1.22874e-3 * temp_f**2 * rh
            + 8.5282e-4 * temp_f * rh**2
            - 1.99e-6 * temp_f**2 * rh**2
        )

        # Convert back to Celsius
        hi.values = (hi_values - 32) * 5 / 9
        hi.name = "heat_index"

        return hi

    def calculate_extreme_indices(
        self,
        temperature: xr.DataArray,
        precipitation: xr.DataArray | None = None,
        *,
        base_period: tuple[str | int, str | int] | None = None,
    ) -> xr.Dataset:
        """
        Calculate extremes using each cell's own reference percentiles.

        These are descriptive counts over the supplied time steps. There
        is no calendar-day reference climatology or wet-day selection.

        Args:
            temperature: Temperature data
            precipitation: Optional precipitation data
            base_period: Inclusive time labels for the reference distribution.
                Defaults to the full record. Counts always cover the full input.

        Returns:
            Dataset with extreme indices. Counts are missing where no
            finite reference values are available.
        """

        def percentiles(data: xr.DataArray, levels: list[float]) -> xr.DataArray:
            if base_period is not None:
                if "time" not in data.coords:
                    raise ValueError("base_period requires a labeled time coordinate")
                data = data.sel(time=slice(*base_period))
            if not data.sizes["time"]:
                raise ValueError("empty reference period for extreme indices")
            # Avoid an all-NaN percentile warning for entirely missing cells.
            observed = data.notnull().any("time")
            return (
                data.where(observed, 0.0).quantile(levels, dim="time").where(observed)
            )

        temperature = temperature.where(np.isfinite(temperature))
        indices = {}

        # Hot days (days above 90th percentile)
        # Drop the quantile coordinate so thresholds with different levels
        # can coexist in one Dataset without conflicting scalar coordinates.
        thresholds = percentiles(temperature, [0.1, 0.9])
        temp_90th = thresholds.isel(quantile=1, drop=True)
        hot_days = (temperature > temp_90th).sum(dim="time")
        indices["hot_days"] = hot_days.where(temp_90th.notnull())

        # Cold days (days below 10th percentile)
        temp_10th = thresholds.isel(quantile=0, drop=True)
        cold_days = (temperature < temp_10th).sum(dim="time")
        indices["cold_days"] = cold_days.where(temp_10th.notnull())

        # Maximum temperature
        indices["max_temp"] = temperature.max(dim="time")

        # Minimum temperature
        indices["min_temp"] = temperature.min(dim="time")

        if precipitation is not None:
            # Heavy precipitation days (above 95th percentile)
            precipitation = precipitation.where(np.isfinite(precipitation))
            precip_95th = percentiles(precipitation, [0.95]).isel(quantile=0, drop=True)
            heavy_precip_days = (precipitation > precip_95th).sum(dim="time")
            indices["heavy_precip_days"] = heavy_precip_days.where(
                precip_95th.notnull()
            )

            # Total precipitation
            indices["total_precip"] = precipitation.sum(dim="time", min_count=1)

        return xr.Dataset(indices)

    def calculate_pdsi(
        self,
        precipitation: xr.DataArray,
        temperature: xr.DataArray,
        awc: float = 100.0,  # Available water capacity (mm)
    ) -> xr.DataArray:
        """
        Calculate a first-order Palmer-style drought severity index.

        Note: this is NOT the full Palmer (1965) PDSI. The full system
        requires a monthly water-balance bookkeeping model (soil recharge,
        loss, and surplus coefficients derived from the local AWC) and
        self-calibrating climatic constants. This implementation uses a
        simplified moisture-anomaly proxy: Thornthwaite potential
        evapotranspiration, the monthly water balance ``P - PET``, its
        cumulative sum, and a z-score rescaling onto the Palmer scale
        (clipped to [-6, +6]). The ``awc`` parameter is retained for API
        compatibility but does not affect the calculation.

        Args:
            precipitation: Monthly precipitation (mm)
            temperature: Monthly mean temperature (deg C)
            awc: Available water capacity of soil (mm; currently unused)

        Returns:
            Drought index values on the PDSI scale
        """
        # Calculate potential evapotranspiration (Thornthwaite method)
        pet = self._calculate_pet(temperature)

        # Water balance
        water_balance = precipitation - pet

        # Accumulate water balance
        accumulated = water_balance.cumsum(dim="time")

        # Normalize to PDSI scale (-6 to +6)
        mean_balance = accumulated.mean(dim="time")
        std_balance = accumulated.std(dim="time")

        pdsi = (accumulated - mean_balance) / (std_balance + 1e-10) * 2
        pdsi = xr.where(pdsi > 6, 6, pdsi)
        pdsi = xr.where(pdsi < -6, -6, pdsi)

        pdsi.name = "PDSI"
        return cast(xr.DataArray, pdsi)

    def _calculate_pet(self, temperature: xr.DataArray) -> xr.DataArray:
        """Calculate potential evapotranspiration using the Thornthwaite method.

        Implements the unadjusted Thornthwaite (1948) monthly equation:

        - monthly heat index: ``i = (T / 5) ** 1.514`` for ``T > 0``, else 0
        - annual heat index: ``I = sum(i)``
        - exponent: ``a = 6.75e-7 * I**3 - 7.71e-5 * I**2 + 0.01791 * I + 0.49239``
        - ``PET = 16 * (10 * T / I) ** a`` mm/month for ``T > 0``, else 0

        The latitude/day-length correction factor is not applied (it is
        fixed at 1.0), so results are the standard unadjusted monthly PET
        estimates. Input is expected to be monthly mean temperature (deg C).
        """
        heat_i = xr.where(temperature > 0, (temperature / 5.0) ** 1.514, 0.0)
        heat_index_sum = heat_i.sum(dim="time")
        a = (
            6.75e-7 * heat_index_sum**3
            - 7.71e-5 * heat_index_sum**2
            + 0.01791 * heat_index_sum
            + 0.49239
        )
        # Guard the division: when I == 0 every month has T <= 0 and PET is 0.
        i_safe = xr.where(heat_index_sum > 0, heat_index_sum, 1.0)
        pet = xr.where(temperature > 0, 16.0 * (10.0 * temperature / i_safe) ** a, 0.0)
        pet.name = "PET"
        return cast(xr.DataArray, pet)
