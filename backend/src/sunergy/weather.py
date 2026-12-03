"""S1 weather input validation and normalization for TMY and SY modes.

Anchored to legacy/Primer_Funcion_Clima.py:92 (TMY fixed 60-minute cadence, leap_day=False)
and :138 (SY multi-year loop with variable 60/30/15/5-minute resolution). Reuses the existing
WeatherSeries/WeatherRecord contracts in sunergy.contracts without inventing new contracts.
"""

from datetime import datetime, timedelta, tzinfo
from math import isfinite
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd  # type: ignore[import-untyped]

from sunergy.contracts import WEATHER_CAPTURE_COLUMNS, WeatherSeries

TMY_INTERVAL_MINUTES: Final[int] = 60
TMY_EXPECTED_ROWS: Final[int] = 8760
SY_ALLOWED_INTERVALS_MIN: Final[tuple[int, ...]] = (60, 30, 15, 5)
_CANONICAL_NON_LEAP_YEAR: Final[int] = 2019

WEATHER_DATE_COLUMNS: Final[tuple[str, ...]] = ("Year", "Month", "Day", "Hour", "Minute")
WEATHER_METEOROLOGICAL_COLUMNS: Final[tuple[str, ...]] = (
    "temp_air",
    "temp_dew",
    "dhi",
    "dni",
    "ghi",
    "albedo",
    "pressure",
    "wind_direction",
    "wind_speed",
)
WEATHER_INPUT_COLUMNS: Final[tuple[str, ...]] = (
    *WEATHER_DATE_COLUMNS,
    *WEATHER_METEOROLOGICAL_COLUMNS,
)
WEATHER_DERIVED_COLUMNS: Final[tuple[str, ...]] = (
    "Poa_global",
    "Poa_direct",
    "Poa_diffuse",
    "Poa_sky_diffuse",
    "Poa_ground_diffuse",
    "TFeinman",
)

assert (*WEATHER_INPUT_COLUMNS, *WEATHER_DERIVED_COLUMNS) == WEATHER_CAPTURE_COLUMNS

type WeatherSource = Path | pd.DataFrame | WeatherSeries

_INT_BOUNDS: Final[dict[str, tuple[int, int]]] = {
    "Year": (1900, 2200),
    "Month": (1, 12),
    "Day": (1, 31),
    "Hour": (0, 23),
    "Minute": (0, 59),
}

# Exact physical domain bounds matching WeatherRecord in sunergy.contracts.
_FLOAT_BOUNDS: Final[dict[str, tuple[float | None, bool, float | None, bool]]] = {
    "temp_air": (-273.15, False, None, True),
    "temp_dew": (-273.15, False, None, True),
    "dhi": (0.0, True, None, True),
    "dni": (0.0, True, None, True),
    "ghi": (0.0, True, None, True),
    "albedo": (0.0, True, 1.0, True),
    "pressure": (0.0, False, None, True),
    "wind_direction": (0.0, True, 360.0, True),
    "wind_speed": (0.0, True, None, True),
    "Poa_global": (0.0, True, None, True),
    "Poa_direct": (0.0, True, None, True),
    "Poa_diffuse": (0.0, True, None, True),
    "Poa_sky_diffuse": (0.0, True, None, True),
    "Poa_ground_diffuse": (0.0, True, None, True),
    "TFeinman": (-273.15, False, None, True),
}


class WeatherValidationError(ValueError):
    """Raised when climate series inputs violate schema, domain, or Time index invariants."""


def weather_series_to_dataframe(series: WeatherSeries) -> pd.DataFrame:
    """Convert a validated WeatherSeries contract into a Time-indexed DataFrame."""
    rows = [record.model_dump() for record in series.records]
    frame = pd.DataFrame(rows)
    timestamps = pd.DatetimeIndex([record.Time for record in series.records], name="Time")
    frame = frame.drop(columns=["Time"]).set_index(timestamps)
    return frame.loc[:, list(WEATHER_CAPTURE_COLUMNS)]


def dataframe_to_weather_series(frame: pd.DataFrame) -> WeatherSeries:
    """Convert a Time-indexed S1-S3 DataFrame into a validated WeatherSeries contract."""
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.name != "Time":
        raise WeatherValidationError("DataFrame must have a DatetimeIndex named 'Time'")
    if frame.columns.has_duplicates:
        duplicates = sorted({str(col) for col in frame.columns[frame.columns.duplicated()]})
        raise WeatherValidationError(
            "Duplicate columns for WeatherSeries: " + ", ".join(duplicates)
        )
    missing = [col for col in WEATHER_CAPTURE_COLUMNS if col not in frame.columns]
    if missing:
        raise WeatherValidationError(
            "WeatherSeries requires all S1-S3 columns; missing: " + ", ".join(missing)
        )
    extra = [col for col in frame.columns if col not in WEATHER_CAPTURE_COLUMNS]
    if extra:
        raise WeatherValidationError(
            "Unexpected columns for WeatherSeries: " + ", ".join(str(col) for col in extra)
        )

    times = frame.index.to_pydatetime()
    column_lists: dict[str, list[Any]] = {
        col: frame[col].tolist() for col in WEATHER_CAPTURE_COLUMNS
    }
    records = [
        {
            "Time": times[idx],
            **{col: column_lists[col][idx] for col in WEATHER_CAPTURE_COLUMNS},
        }
        for idx in range(len(frame))
    ]
    return WeatherSeries.model_validate({"records": records})


def _parse_timestamp_value(raw: Any, row_idx: int) -> datetime:
    if raw is None or raw is pd.NaT:
        raise WeatherValidationError(f"Timestamp at row {row_idx} is missing")
    if isinstance(raw, float) and not isfinite(raw):
        raise WeatherValidationError(f"Timestamp at row {row_idx} is invalid: {raw!r}")
    if isinstance(raw, pd.Timestamp):
        if pd.isna(raw):
            raise WeatherValidationError(f"Timestamp at row {row_idx} is missing")
        parsed: datetime = raw.to_pydatetime()
    elif isinstance(raw, datetime):
        parsed = raw
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            raise WeatherValidationError(f"Timestamp at row {row_idx} is empty")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError as exc:
            raise WeatherValidationError(
                f"Timestamp at row {row_idx} is invalid: {raw!r}"
            ) from exc
    else:
        raise WeatherValidationError(
            f"Timestamp at row {row_idx} has unsupported value: {raw!r}"
        )

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise WeatherValidationError(
            f"Timestamp at row {row_idx} ({parsed.isoformat()!r}) must be timezone-aware"
        )
    return parsed


def _extract_raw_timestamps(frame: pd.DataFrame) -> tuple[list[Any], pd.DataFrame]:
    has_time_col = "Time" in frame.columns
    has_unnamed_col = "Unnamed: 0" in frame.columns
    has_datetime_index = isinstance(frame.index, pd.DatetimeIndex)

    if has_time_col and has_unnamed_col:
        raise WeatherValidationError("Ambiguous timestamp columns: both 'Time' and 'Unnamed: 0'")

    if has_time_col:
        raw_values = frame["Time"].tolist()
        if has_datetime_index:
            index_values = frame.index.to_pydatetime().tolist()
            for idx, (idx_val, col_val) in enumerate(zip(index_values, raw_values, strict=True)):
                if _parse_timestamp_value(idx_val, idx) != _parse_timestamp_value(col_val, idx):
                    raise WeatherValidationError(
                        f"Timestamp at row {idx} in index disagrees with 'Time' column"
                    )
        return raw_values, frame.drop(columns=["Time"])

    if has_datetime_index or frame.index.name == "Time":
        return frame.index.tolist(), frame

    if has_unnamed_col:
        return frame["Unnamed: 0"].tolist(), frame.drop(columns=["Unnamed: 0"])

    raise WeatherValidationError("Missing required 'Time' index or timestamp column")


def _load_source_frame(source: WeatherSource) -> pd.DataFrame:
    if isinstance(source, WeatherSeries):
        return weather_series_to_dataframe(source)
    if isinstance(source, Path):
        if not source.is_file():
            raise WeatherValidationError(f"Weather file does not exist: {source}")
        return pd.read_csv(source)
    if isinstance(source, pd.DataFrame):
        return source.copy()
    raise WeatherValidationError(f"Unsupported weather source type: {type(source).__name__}")


def _validate_and_normalize_timestamps(raw_values: list[Any]) -> tuple[list[datetime], tzinfo]:
    if not raw_values:
        raise WeatherValidationError("Weather input cannot be empty")

    parsed: list[datetime] = []
    seen: dict[datetime, int] = {}
    expected_offset: timedelta | None = None
    canonical_tz: tzinfo | None = None

    for idx, raw in enumerate(raw_values):
        dt = _parse_timestamp_value(raw, idx)
        offset = dt.utcoffset()
        assert offset is not None
        if expected_offset is None:
            expected_offset = offset
            canonical_tz = dt.tzinfo
        elif offset != expected_offset:
            raise WeatherValidationError(
                f"Timestamp at row {idx} ({dt.isoformat()}) has inconsistent UTC offset: "
                f"expected {expected_offset}, got {offset}"
            )
        if dt.second != 0 or dt.microsecond != 0:
            raise WeatherValidationError(
                f"Timestamp at row {idx} ({dt.isoformat()}) must align to whole minutes"
            )
        if dt in seen:
            raise WeatherValidationError(
                f"Timestamp at row {idx} ({dt.isoformat()}) is duplicate of row {seen[dt]}"
            )
        seen[dt] = idx
        parsed.append(dt)

    assert canonical_tz is not None
    return parsed, canonical_tz


def _validate_columns_and_domains(
    frame: pd.DataFrame,
    timestamps: list[datetime],
) -> pd.DataFrame:
    columns = tuple(str(col) for col in frame.columns)
    if len(columns) != len(set(columns)):
        seen_cols: set[str] = set()
        duplicates: list[str] = []
        for col in columns:
            if col in seen_cols:
                duplicates.append(col)
            seen_cols.add(col)
        raise WeatherValidationError(
            "Duplicate weather columns: " + ", ".join(sorted(set(duplicates)))
        )
    if set(columns) == set(WEATHER_INPUT_COLUMNS):
        ordered_cols = WEATHER_INPUT_COLUMNS
    elif set(columns) == set(WEATHER_CAPTURE_COLUMNS):
        ordered_cols = WEATHER_CAPTURE_COLUMNS
    else:
        missing_s1 = [col for col in WEATHER_INPUT_COLUMNS if col not in columns]
        if missing_s1:
            raise WeatherValidationError(
                "Missing required weather columns: " + ", ".join(missing_s1)
            )
        extra = [col for col in columns if col not in WEATHER_CAPTURE_COLUMNS]
        if extra:
            raise WeatherValidationError(
                "Unexpected or uncaptured weather columns: " + ", ".join(extra)
            )
        missing_derived = [col for col in WEATHER_DERIVED_COLUMNS if col not in columns]
        raise WeatherValidationError(
            "Partial S2/S3 derived columns; missing: " + ", ".join(missing_derived)
        )

    normalized = frame.loc[:, list(ordered_cols)].copy()
    for col in WEATHER_DATE_COLUMNS:
        series = normalized[col]
        if series.isna().any():
            first_bad = int(np.flatnonzero(series.isna().to_numpy())[0])
            raise WeatherValidationError(f"Missing integer value in {col!r} at row {first_bad}")
        if pd.api.types.is_bool_dtype(series.dtype) or not pd.api.types.is_integer_dtype(
            series.dtype
        ):
            raise WeatherValidationError(
                f"Column {col!r} must have integer dtype, got {series.dtype}"
            )
        low, high = _INT_BOUNDS[col]
        values = series.to_numpy(dtype=np.int64)
        out_of_range = np.flatnonzero((values < low) | (values > high))
        if len(out_of_range) > 0:
            bad_idx = int(out_of_range[0])
            raise WeatherValidationError(
                f"Column {col!r} out of range [{low}, {high}] at row {bad_idx}: "
                f"{int(values[bad_idx])}"
            )
        normalized[col] = values

    expected_parts = {
        "Year": np.array([dt.year for dt in timestamps], dtype=np.int64),
        "Month": np.array([dt.month for dt in timestamps], dtype=np.int64),
        "Day": np.array([dt.day for dt in timestamps], dtype=np.int64),
        "Hour": np.array([dt.hour for dt in timestamps], dtype=np.int64),
        "Minute": np.array([dt.minute for dt in timestamps], dtype=np.int64),
    }
    for col, expected_arr in expected_parts.items():
        actual_arr = normalized[col].to_numpy(dtype=np.int64)
        mismatches = np.flatnonzero(actual_arr != expected_arr)
        if len(mismatches) > 0:
            bad_idx = int(mismatches[0])
            raise WeatherValidationError(
                f"Time at row {bad_idx} ({timestamps[bad_idx].isoformat()}) does not match "
                f"column {col!r} ({int(actual_arr[bad_idx])})"
            )

    for col in ordered_cols:
        if col in WEATHER_DATE_COLUMNS:
            continue
        series = normalized[col]
        if pd.api.types.is_bool_dtype(series.dtype):
            raise WeatherValidationError(f"Column {col!r} must be numeric, not boolean")
        try:
            values = pd.to_numeric(series, errors="raise").to_numpy(dtype=np.float64)
        except (TypeError, ValueError) as exc:
            raise WeatherValidationError(f"Column {col!r} contains non-numeric values") from exc
        non_finite = np.flatnonzero(~np.isfinite(values))
        if len(non_finite) > 0:
            bad_idx = int(non_finite[0])
            raise WeatherValidationError(
                f"Non-finite value in {col!r} at row {bad_idx}: {values[bad_idx]!r}"
            )
        f_low, f_low_inc, f_high, f_high_inc = _FLOAT_BOUNDS[col]
        if f_low is not None:
            bad_low = np.flatnonzero(values < f_low if f_low_inc else values <= f_low)
            if len(bad_low) > 0:
                bad_idx = int(bad_low[0])
                op = ">=" if f_low_inc else ">"
                raise WeatherValidationError(
                    f"Column {col!r} violates {op} {f_low} at row {bad_idx}: {values[bad_idx]}"
                )
        if f_high is not None:
            bad_high = np.flatnonzero(values > f_high if f_high_inc else values >= f_high)
            if len(bad_high) > 0:
                bad_idx = int(bad_high[0])
                op = "<=" if f_high_inc else "<"
                raise WeatherValidationError(
                    f"Column {col!r} violates {op} {f_high} at row {bad_idx}: {values[bad_idx]}"
                )
        normalized[col] = values

    time_index = pd.DatetimeIndex(timestamps, name="Time")
    return normalized.set_index(time_index)


def _prepare_weather_frame(source: WeatherSource) -> tuple[pd.DataFrame, list[datetime]]:
    frame = _load_source_frame(source)
    raw_timestamps, body = _extract_raw_timestamps(frame)
    timestamps, _ = _validate_and_normalize_timestamps(raw_timestamps)
    normalized = _validate_columns_and_domains(body, timestamps)
    return normalized, timestamps


def _validate_tmy_timeline(timestamps: list[datetime]) -> None:
    expected_step = timedelta(minutes=TMY_INTERVAL_MINUTES)
    projected: list[datetime] = []

    for idx, dt in enumerate(timestamps):
        if dt.month == 2 and dt.day == 29:
            raise WeatherValidationError(
                f"TMY timestamp at row {idx} ({dt.isoformat()}) is leap day (Feb 29), "
                "which is not allowed"
            )
        projected.append(dt.replace(year=_CANONICAL_NON_LEAP_YEAR))

    month_years: dict[int, int] = {}
    for idx, (dt, proj) in enumerate(zip(timestamps, projected, strict=True)):
        recorded_year = month_years.get(dt.month)
        if recorded_year is None:
            month_years[dt.month] = dt.year
        elif recorded_year != dt.year:
            raise WeatherValidationError(
                f"TMY timestamp at row {idx} ({dt.isoformat()}) mixes source years in "
                f"month {dt.month}: expected {recorded_year}, got {dt.year}"
            )
        if idx > 0 and proj <= projected[idx - 1]:
            raise WeatherValidationError(
                f"TMY typical-year timestamp at row {idx} ({dt.isoformat()}) is non-monotonic "
                f"following row {idx - 1} ({timestamps[idx - 1].isoformat()})"
            )

    for idx in range(1, len(timestamps)):
        prev_dt = timestamps[idx - 1]
        dt = timestamps[idx]
        delta = projected[idx] - projected[idx - 1]
        if delta < expected_step:
            raise WeatherValidationError(
                f"TMY timestamp at row {idx} ({prev_dt.isoformat()} -> {dt.isoformat()}) "
                f"has {delta} step; requires fixed 60-minute resolution"
            )
        if delta > expected_step:
            expected_next = projected[idx - 1] + expected_step
            raise WeatherValidationError(
                f"TMY timestamp at row {idx} has temporal gap: expected month/day/time "
                f"{expected_next.strftime('%m-%d %H:%M')} after {prev_dt.isoformat()}, "
                f"got {dt.isoformat()} (missing {delta - expected_step})"
            )

    if len(timestamps) != TMY_EXPECTED_ROWS:
        raise WeatherValidationError(
            f"TMY requires {TMY_EXPECTED_ROWS} hourly records (full 365-day typical year); "
            f"got {len(timestamps)} records ({timestamps[0].isoformat()} to "
            f"{timestamps[-1].isoformat()})"
        )
    if (projected[0].month, projected[0].day, projected[0].hour) != (1, 1, 0) or (
        projected[-1].month,
        projected[-1].day,
        projected[-1].hour,
    ) != (12, 31, 23):
        raise WeatherValidationError(
            "TMY must span Jan 1 hour 00 through Dec 31 hour 23 "
            f"(got {timestamps[0].isoformat()} to {timestamps[-1].isoformat()})"
        )


def _validate_sy_timeline(
    timestamps: list[datetime],
    *,
    interval_minutes: int | None,
) -> None:
    if len(timestamps) < 2:
        if interval_minutes is None:
            raise WeatherValidationError(
                "SY requires at least 2 records to determine temporal resolution "
                f"{SY_ALLOWED_INTERVALS_MIN}"
            )
        return

    for idx in range(1, len(timestamps)):
        if timestamps[idx] <= timestamps[idx - 1]:
            raise WeatherValidationError(
                f"SY timestamp at row {idx} ({timestamps[idx].isoformat()}) is non-monotonic "
                f"following row {idx - 1} ({timestamps[idx - 1].isoformat()})"
            )

    first_delta = timestamps[1] - timestamps[0]

    if interval_minutes is None:
        step_seconds = first_delta.total_seconds()
        if step_seconds % 60 != 0 or int(step_seconds // 60) not in SY_ALLOWED_INTERVALS_MIN:
            raise WeatherValidationError(
                f"SY timestamps at row 0 ({timestamps[0].isoformat()}) and "
                f"row 1 ({timestamps[1].isoformat()}) have unsupported resolution "
                f"({first_delta}); expected one of {SY_ALLOWED_INTERVALS_MIN} minutes"
            )
        expected_step = first_delta
    else:
        expected_step = timedelta(minutes=interval_minutes)

    for idx in range(1, len(timestamps)):
        prev_dt = timestamps[idx - 1]
        dt = timestamps[idx]
        delta = dt - prev_dt
        if delta > expected_step:
            expected_next = prev_dt + expected_step
            raise WeatherValidationError(
                f"SY timestamp at row {idx} has temporal gap: expected {expected_next.isoformat()} "
                f"after {prev_dt.isoformat()}, got {dt.isoformat()} "
                f"(missing {delta - expected_step})"
            )
        if delta < expected_step:
            raise WeatherValidationError(
                f"SY timestamp at row {idx} has irregular cadence: expected {expected_step} step "
                f"after {prev_dt.isoformat()}, got {delta} to {dt.isoformat()}"
            )


def validate_tmy_weather(source: WeatherSource) -> pd.DataFrame:
    """Validate and normalize a TMY weather series (fixed 60-min, 8,760 typical-year rows).

    Preserves source meteorological years per month in Time and Year so Time.year == Year
    matches contracts.WeatherRecord and preserves S2 solar-position parity with g_2019_8760.csv.
    """
    normalized, timestamps = _prepare_weather_frame(source)
    _validate_tmy_timeline(timestamps)
    return normalized


def validate_sy_weather(
    source: WeatherSource,
    *,
    interval_minutes: int | None = None,
) -> pd.DataFrame:
    """Validate and normalize an SY weather series (1+ chronological years, 60/30/15/5-min).

    Unlike legacy/Primer_Funcion_Clima.py:152,166 (which passed leap_day=False without an
    executed SY fixture in tests/fixtures/), chronological SY requires continuous steps without
    unexplained gaps.
    """
    if interval_minutes is not None:
        if isinstance(interval_minutes, bool) or interval_minutes not in SY_ALLOWED_INTERVALS_MIN:
            raise WeatherValidationError(
                f"Unsupported SY resolution {interval_minutes!r} min; "
                f"expected one of {SY_ALLOWED_INTERVALS_MIN}"
            )
    normalized, timestamps = _prepare_weather_frame(source)
    _validate_sy_timeline(timestamps, interval_minutes=interval_minutes)
    return normalized
