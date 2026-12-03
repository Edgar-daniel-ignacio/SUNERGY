"""S2 Plane-of-Array (POA) effective irradiance calculation without caller mutation.

Anchored to legacy/Posicion_Solar.py:36-43 (Solar_pos) and :116-192 (Solar_pos_e).
Reproduces the legacy pvlib solar-position and isotropic transposition equations
while returning a new DataFrame, removing mutable module state, and dropping
legacy dependencies on Primer_Funcion_Clima, timezonefinder, and global warnings.
"""

from math import isfinite
from typing import Final

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib

from sunergy.contracts import WEATHER_CAPTURE_COLUMNS, WeatherSeries
from sunergy.weather import weather_series_to_dataframe

POA_COLUMNS: Final[tuple[str, ...]] = (
    "Poa_global",
    "Poa_direct",
    "Poa_diffuse",
    "Poa_sky_diffuse",
    "Poa_ground_diffuse",
)
assert POA_COLUMNS == WEATHER_CAPTURE_COLUMNS[14:19]

POA_REQUIRED_COLUMNS: Final[tuple[str, ...]] = ("dhi", "dni", "ghi", "albedo")
AUTOMATIC_SURFACE_AZIMUTH_DEG: Final[float] = 180.0

_PVLIB_TO_LEGACY_POA_COLUMNS: Final[tuple[tuple[str, str], ...]] = (
    ("poa_global", "Poa_global"),
    ("poa_direct", "Poa_direct"),
    ("poa_diffuse", "Poa_diffuse"),
    ("poa_sky_diffuse", "Poa_sky_diffuse"),
    ("poa_ground_diffuse", "Poa_ground_diffuse"),
)


class PoaValidationError(ValueError):
    """Raised when weather inputs, coordinates, or orientation angles are invalid."""


def _validate_bounded_float(
    value: object,
    *,
    name: str,
    low: float,
    high: float,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PoaValidationError(f"{name} must be a real number, got {type(value).__name__}")
    numeric = float(value)
    if not isfinite(numeric) or numeric < low or numeric > high:
        raise PoaValidationError(f"{name} must be finite and within [{low}, {high}], got {value!r}")
    return numeric


def resolve_orientation(
    latitude: float,
    *,
    tilt: float | None = None,
    azimuth: float | None = None,
) -> tuple[float, float]:
    """Resolve surface (tilt, azimuth) in degrees for automatic or explicit mode.

    Automatic mode (`tilt is None and azimuth is None`) reproduces legacy `Solar_pos`:
    `surface_tilt = latitude`, `surface_azimuth = 180.0` (south-facing).
    Explicit mode (`tilt is not None and azimuth is not None`) reproduces `Solar_pos_e`.
    """
    lat = _validate_bounded_float(latitude, name="latitude", low=-90.0, high=90.0)

    if tilt is None and azimuth is None:
        return lat, AUTOMATIC_SURFACE_AZIMUTH_DEG
    if tilt is None or azimuth is None:
        raise PoaValidationError(
            "Explicit orientation requires both tilt and azimuth; omit both for automatic mode"
        )

    resolved_tilt = _validate_bounded_float(tilt, name="tilt", low=0.0, high=180.0)
    resolved_azimuth = _validate_bounded_float(azimuth, name="azimuth", low=0.0, high=360.0)
    return resolved_tilt, resolved_azimuth


def _validate_weather_frame(frame: pd.DataFrame) -> dict[str, pd.Series]:
    if frame.empty:
        raise PoaValidationError("Weather DataFrame cannot be empty")
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.name != "Time":
        raise PoaValidationError("Weather DataFrame must have a DatetimeIndex named 'Time'")
    if frame.index.tz is None:
        raise PoaValidationError("Weather DataFrame 'Time' index must be timezone-aware")
    if frame.index.hasnans:
        raise PoaValidationError("Weather DataFrame 'Time' index cannot contain missing timestamps")
    if not frame.index.is_unique:
        raise PoaValidationError("Weather DataFrame 'Time' index timestamps must be unique")
    if frame.columns.has_duplicates:
        duplicates = sorted({str(col) for col in frame.columns[frame.columns.duplicated()]})
        raise PoaValidationError("Duplicate weather columns: " + ", ".join(duplicates))

    missing = [col for col in POA_REQUIRED_COLUMNS if col not in frame.columns]
    if missing:
        raise PoaValidationError("Missing required POA weather columns: " + ", ".join(missing))

    validated_series: dict[str, pd.Series] = {}
    for col in POA_REQUIRED_COLUMNS:
        series = frame[col]
        if pd.api.types.is_bool_dtype(series.dtype):
            raise PoaValidationError(f"Column {col!r} must be numeric, not boolean")
        try:
            values = pd.to_numeric(series, errors="raise").to_numpy(dtype=np.float64)
        except (TypeError, ValueError) as exc:
            raise PoaValidationError(f"Column {col!r} contains non-numeric values") from exc
        if not np.isfinite(values).all():
            bad_idx = int(np.flatnonzero(~np.isfinite(values))[0])
            raise PoaValidationError(
                f"Non-finite value in {col!r} at row {bad_idx}: {values[bad_idx]!r}"
            )
        if (values < 0.0).any():
            bad_idx = int(np.flatnonzero(values < 0.0)[0])
            raise PoaValidationError(
                f"Column {col!r} must be >= 0.0 at row {bad_idx}: {values[bad_idx]}"
            )
        if col == "albedo" and (values > 1.0).any():
            bad_idx = int(np.flatnonzero(values > 1.0)[0])
            raise PoaValidationError(
                f"Column 'albedo' must be <= 1.0 at row {bad_idx}: {values[bad_idx]}"
            )
        validated_series[col] = pd.Series(values, index=frame.index, name=col)

    return validated_series


def calculate_poa(
    weather: pd.DataFrame | WeatherSeries,
    latitude: float,
    longitude: float,
    tilt: float | None = None,
    azimuth: float | None = None,
) -> pd.DataFrame:
    """Compute S2 POA irradiance columns into a new DataFrame without mutating input.

    Parameters
    ----------
    weather:
        Validated S1 DataFrame (``Time`` timezone-aware DatetimeIndex and
        ``dhi``, ``dni``, ``ghi``, ``albedo`` columns) or ``WeatherSeries``.
    latitude, longitude:
        Site coordinates in decimal degrees (used for solar position and, in
        automatic mode, ``surface_tilt = latitude``).
    tilt, azimuth:
        Optional explicit plane orientation in degrees (``azimuth``: North=0,
        East=90, South=180, West=270). Omit both for automatic mode
        (``tilt=latitude``, ``azimuth=180.0``).
    """
    lat = _validate_bounded_float(latitude, name="latitude", low=-90.0, high=90.0)
    lon = _validate_bounded_float(longitude, name="longitude", low=-180.0, high=180.0)
    surface_tilt, surface_azimuth = resolve_orientation(lat, tilt=tilt, azimuth=azimuth)

    if isinstance(weather, WeatherSeries):
        result = weather_series_to_dataframe(weather)
    elif isinstance(weather, pd.DataFrame):
        if weather.empty:
            raise PoaValidationError("Weather DataFrame cannot be empty")
        if not isinstance(weather.index, pd.DatetimeIndex) or weather.index.name != "Time":
            raise PoaValidationError("Weather DataFrame must have a DatetimeIndex named 'Time'")
        if weather.index.tz is None:
            raise PoaValidationError("Weather DataFrame 'Time' index must be timezone-aware")
        result = weather.copy(deep=True)
        # Deep-copy the DatetimeIndex so pvlib/pandas caches never mutate caller index state.
        result.index = weather.index.copy(deep=True)
    else:
        raise PoaValidationError(f"Unsupported weather input type: {type(weather).__name__}")

    validated = _validate_weather_frame(result)

    # Timezone-aware DatetimeIndex already determines UTC instants without timezonefinder.
    location = pvlib.location.Location(lat, lon)
    solar_position = location.get_solarposition(result.index)
    zenithal = 90.0 - solar_position["elevation"]
    with np.errstate(divide="ignore", invalid="ignore"):
        airmass_ideal = 1.0 / np.cos(np.radians(zenithal))

    poa_irradiance = pvlib.irradiance.get_total_irradiance(
        surface_tilt=surface_tilt,
        surface_azimuth=surface_azimuth,
        solar_zenith=solar_position["apparent_zenith"],
        solar_azimuth=solar_position["azimuth"],
        dni=validated["dni"],
        ghi=validated["ghi"],
        dhi=validated["dhi"],
        airmass=airmass_ideal,
        albedo=validated["albedo"],
    )

    for source_col, target_col in _PVLIB_TO_LEGACY_POA_COLUMNS:
        result[target_col] = poa_irradiance[source_col].to_numpy(dtype=np.float64)

    return result
