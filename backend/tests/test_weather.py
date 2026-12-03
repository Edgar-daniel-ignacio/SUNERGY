"""Tests for S1 weather normalization and validation (TMY and SY modes)."""

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.contracts import WEATHER_CAPTURE_COLUMNS, WeatherSeries
from sunergy.weather import (
    SY_ALLOWED_INTERVALS_MIN,
    TMY_EXPECTED_ROWS,
    WEATHER_INPUT_COLUMNS,
    WeatherValidationError,
    dataframe_to_weather_series,
    validate_sy_weather,
    validate_tmy_weather,
    weather_series_to_dataframe,
)

ROOT = Path(__file__).resolve().parents[2]
TMY_RAW_CSV = ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"
MVP_G_CSV = ROOT / "tests/fixtures/legacy/mvp/g_2019_8760.csv"
TZ_MINUS_6 = timezone(timedelta(hours=-6))


def _make_sy_frame(
    start: str,
    periods: int,
    interval_minutes: int,
    *,
    with_derived: bool = False,
) -> pd.DataFrame:
    index = pd.date_range(start=start, periods=periods, freq=f"{interval_minutes}min")
    data: dict[str, Any] = {
        "Time": index,
        "Year": index.year.to_numpy(dtype=np.int64),
        "Month": index.month.to_numpy(dtype=np.int64),
        "Day": index.day.to_numpy(dtype=np.int64),
        "Hour": index.hour.to_numpy(dtype=np.int64),
        "Minute": index.minute.to_numpy(dtype=np.int64),
        "temp_air": np.full(periods, 22.0, dtype=np.float64),
        "temp_dew": np.full(periods, 8.0, dtype=np.float64),
        "dhi": np.full(periods, 100.0, dtype=np.float64),
        "dni": np.full(periods, 600.0, dtype=np.float64),
        "ghi": np.full(periods, 550.0, dtype=np.float64),
        "albedo": np.full(periods, 0.16, dtype=np.float64),
        "pressure": np.full(periods, 880.0, dtype=np.float64),
        "wind_direction": np.full(periods, 180.0, dtype=np.float64),
        "wind_speed": np.full(periods, 1.5, dtype=np.float64),
    }
    if with_derived:
        data.update(
            {
                "Poa_global": np.full(periods, 600.0, dtype=np.float64),
                "Poa_direct": np.full(periods, 480.0, dtype=np.float64),
                "Poa_diffuse": np.full(periods, 120.0, dtype=np.float64),
                "Poa_sky_diffuse": np.full(periods, 110.0, dtype=np.float64),
                "Poa_ground_diffuse": np.full(periods, 10.0, dtype=np.float64),
                "TFeinman": np.full(periods, 34.0, dtype=np.float64),
            }
        )
    return pd.DataFrame(data)


def test_tmy_validates_real_raw_fixture_without_mutation() -> None:
    assert TMY_RAW_CSV.is_file()
    normalized = validate_tmy_weather(TMY_RAW_CSV)

    assert len(normalized) == TMY_EXPECTED_ROWS
    assert tuple(normalized.columns) == WEATHER_INPUT_COLUMNS
    assert isinstance(normalized.index, pd.DatetimeIndex)
    assert normalized.index.name == "Time"
    assert normalized.index.tz is not None
    assert normalized.index.is_unique
    assert not normalized.index.hasnans
    assert normalized["Year"].iloc[0] == 2019
    assert normalized["Year"].iloc[744] == 2011
    assert normalized["Year"].iloc[-1] == 2024
    assert normalized.index[0].year == 2019
    assert normalized.index[744].year == 2011
    assert normalized.index[-1].year == 2024

    raw_df = pd.read_csv(TMY_RAW_CSV)
    snapshot = raw_df.copy(deep=True)
    from_df = validate_tmy_weather(raw_df)
    pd.testing.assert_frame_equal(raw_df, snapshot)
    pd.testing.assert_frame_equal(from_df, normalized)

    # S1 raw fixture lacks Poa_*/TFeinman and must fail explicitly instead of fabricating them.
    with pytest.raises(WeatherValidationError, match="Poa_global"):
        dataframe_to_weather_series(normalized)


def test_tmy_validates_mvp_g_capture_and_roundtrips_weather_series() -> None:
    assert MVP_G_CSV.is_file()
    normalized = validate_tmy_weather(MVP_G_CSV)

    assert len(normalized) == TMY_EXPECTED_ROWS
    assert tuple(normalized.columns) == WEATHER_CAPTURE_COLUMNS
    assert normalized.index.name == "Time"

    series = dataframe_to_weather_series(normalized)
    assert isinstance(series, WeatherSeries)
    assert len(series.records) == TMY_EXPECTED_ROWS

    roundtrip_df = weather_series_to_dataframe(series)
    revalidated = validate_tmy_weather(roundtrip_df)
    assert tuple(revalidated.columns) == WEATHER_CAPTURE_COLUMNS
    assert revalidated.index.equals(normalized.index)


def test_tmy_rejects_gap_duplicate_subhour_leap_day_and_mixed_month_year() -> None:
    raw_df = pd.read_csv(TMY_RAW_CSV)

    # Gap at row 100 (missing 1 hour)
    with_gap = raw_df.drop(index=100).reset_index(drop=True)
    with pytest.raises(WeatherValidationError, match=r"row 100.*temporal gap.*missing 1:00:00"):
        validate_tmy_weather(with_gap)

    # Duplicate timestamp at row 10
    with_dup = pd.concat([raw_df.iloc[:10], raw_df.iloc[9:10], raw_df.iloc[10:]], ignore_index=True)
    with pytest.raises(WeatherValidationError, match=r"row 10.*duplicate.*row 9"):
        validate_tmy_weather(with_dup)

    # Sub-hourly 30-min step in TMY (must fix 60 min)
    subhour = raw_df.copy()
    subhour.loc[1, "Time"] = "2019-01-01T01:00:00-06:00"
    subhour.loc[1, "Minute"] = 0
    with pytest.raises(WeatherValidationError, match=r"row 1.*fixed 60-minute"):
        validate_tmy_weather(subhour)

    # Non-monotonic typical-year order (swap Jan and Feb)
    jan = raw_df.iloc[:744]
    feb = raw_df.iloc[744:1416]
    rest = raw_df.iloc[1416:]
    swapped = pd.concat([feb, jan, rest], ignore_index=True)
    with pytest.raises(WeatherValidationError, match=r"TMY.*row 672.*non-monotonic"):
        validate_tmy_weather(swapped)

    # Mixed source years within a single month
    mixed_year = raw_df.copy()
    mixed_year.loc[10, "Time"] = "2020-01-01T10:30:00-06:00"
    mixed_year.loc[10, "Year"] = 2020
    with pytest.raises(WeatherValidationError, match=r"row 10.*mixes source years in month 1"):
        validate_tmy_weather(mixed_year)

    # Truncated TMY (only 11 months)
    truncated = raw_df.iloc[:8016].copy()
    with pytest.raises(WeatherValidationError, match=r"8760.*got 8016"):
        validate_tmy_weather(truncated)

    # Leap day Feb 29 forbidden in TMY
    feb_row = raw_df.iloc[1415:1416].copy()
    feb_row["Time"] = "2012-02-29T00:30:00-06:00"
    feb_row["Year"] = 2012
    feb_row["Month"] = 2
    feb_row["Day"] = 29
    feb_row["Hour"] = 0
    feb_row["Minute"] = 30
    with_leap = pd.concat([raw_df.iloc[:1416], feb_row, raw_df.iloc[1416:]], ignore_index=True)
    with pytest.raises(WeatherValidationError, match=r"row 1416.*Feb 29"):
        validate_tmy_weather(with_leap)


def test_sy_rejects_tmy_non_monotonic_year_jump() -> None:
    with pytest.raises(WeatherValidationError, match=r"SY timestamp at row 744.*non-monotonic"):
        validate_sy_weather(TMY_RAW_CSV)


@pytest.mark.parametrize("interval_minutes", SY_ALLOWED_INTERVALS_MIN)
def test_sy_accepts_multi_year_series_at_supported_resolutions(interval_minutes: int) -> None:
    # Span across 2019 -> 2020 -> 2021 boundary (or full multi-day multi-year slices)
    steps_per_day = (24 * 60) // interval_minutes
    periods = 4 * steps_per_day  # 2 days at end of 2019 + 2 days into 2020
    sy_df = _make_sy_frame(
        "2019-12-30T00:00:00-06:00", periods=periods, interval_minutes=interval_minutes
    )

    inferred = validate_sy_weather(sy_df)
    explicit = validate_sy_weather(sy_df, interval_minutes=interval_minutes)

    pd.testing.assert_frame_equal(inferred, explicit)
    assert isinstance(inferred.index, pd.DatetimeIndex)
    assert inferred.index.name == "Time"
    assert inferred.index.is_monotonic_increasing
    assert inferred.index.is_unique
    assert set(inferred["Year"].unique()) == {2019, 2020}
    assert (inferred.index.to_series().diff().dropna() == timedelta(minutes=interval_minutes)).all()


def test_sy_accepts_full_multi_year_hourly_and_weather_series_roundtrip() -> None:
    # Full 2-year hourly series (2019 + leap 2020 = 365*24 + 366*24 = 17544 rows)
    two_years = _make_sy_frame(
        "2019-01-01T00:30:00-06:00",
        periods=17544,
        interval_minutes=60,
        with_derived=True,
    )
    validated = validate_sy_weather(two_years, interval_minutes=60)
    assert len(validated) == 17544
    assert validated.index.is_monotonic_increasing

    # Validate via WeatherSeries contract path on a multi-year slice
    slice_df = two_years.iloc[8755:8765].copy()
    slice_validated = validate_sy_weather(slice_df)
    series = dataframe_to_weather_series(slice_validated)
    revalidated = validate_sy_weather(series, interval_minutes=60)
    assert revalidated.index.equals(slice_validated.index)


def test_sy_rejects_unsupported_resolutions_gaps_duplicates_and_order_errors() -> None:
    # Unsupported requested resolution
    sy_60 = _make_sy_frame("2019-12-31T22:00:00-06:00", periods=6, interval_minutes=60)
    with pytest.raises(WeatherValidationError, match=r"Unsupported SY resolution 10"):
        validate_sy_weather(sy_60, interval_minutes=10)
    with pytest.raises(WeatherValidationError, match=r"Unsupported SY resolution True"):
        validate_sy_weather(sy_60, interval_minutes=True)

    # Unsupported inferred resolution (10-min steps)
    sy_10 = _make_sy_frame("2019-12-31T23:30:00-06:00", periods=6, interval_minutes=10)
    with pytest.raises(
        WeatherValidationError, match=r"row 0.*row 1.*unsupported resolution"
    ):
        validate_sy_weather(sy_10)

    # Explicit resolution mismatch
    sy_30 = _make_sy_frame("2019-12-31T22:00:00-06:00", periods=6, interval_minutes=30)
    with pytest.raises(WeatherValidationError, match=r"SY timestamp at row 1.*irregular cadence"):
        validate_sy_weather(sy_30, interval_minutes=60)

    # Temporal gap in middle
    sy_gap = sy_60.drop(index=3).reset_index(drop=True)
    with pytest.raises(
        WeatherValidationError, match=r"SY timestamp at row 3.*temporal gap.*missing 1:00:00"
    ):
        validate_sy_weather(sy_gap)

    # Leap-day discontinuity (e.g. leap_day=False skipping 2020-02-29) fails explicitly as a gap
    before_leap = _make_sy_frame("2020-02-28T22:00:00-06:00", periods=2, interval_minutes=60)
    after_leap = _make_sy_frame("2020-03-01T00:00:00-06:00", periods=2, interval_minutes=60)
    leap_skipped = pd.concat([before_leap, after_leap], ignore_index=True)
    with pytest.raises(
        WeatherValidationError, match=r"SY timestamp at row 2.*temporal gap.*missing 1 day"
    ):
        validate_sy_weather(leap_skipped)

    # Duplicate timestamp
    sy_dup = pd.concat([sy_60.iloc[:3], sy_60.iloc[2:3], sy_60.iloc[3:]], ignore_index=True)
    with pytest.raises(WeatherValidationError, match=r"row 3.*duplicate.*row 2"):
        validate_sy_weather(sy_dup)

    # Non-monotonic timestamp
    sy_reordered = pd.concat(
        [sy_60.iloc[:2], sy_60.iloc[3:4], sy_60.iloc[2:3], sy_60.iloc[4:]], ignore_index=True
    )
    with pytest.raises(WeatherValidationError, match=r"SY timestamp at row 3.*non-monotonic"):
        validate_sy_weather(sy_reordered)


def test_shared_boundary_and_domain_rejections() -> None:
    base = _make_sy_frame("2019-01-01T00:00:00-06:00", periods=4, interval_minutes=60)

    # Naive timestamp
    naive = base.copy()
    naive["Time"] = [dt.tz_localize(None) for dt in naive["Time"]]
    with pytest.raises(WeatherValidationError, match=r"row 0.*timezone-aware"):
        validate_sy_weather(naive)

    # Mixed UTC offset
    mixed_tz = base.copy()
    mixed_tz["Time"] = [ts.isoformat() for ts in mixed_tz["Time"]]
    mixed_tz.loc[2, "Time"] = "2019-01-01T02:00:00+00:00"
    with pytest.raises(WeatherValidationError, match=r"row 2.*inconsistent UTC offset"):
        validate_sy_weather(mixed_tz)

    # Missing required column
    no_ghi = base.drop(columns=["ghi"])
    with pytest.raises(WeatherValidationError, match="ghi"):
        validate_sy_weather(no_ghi)

    # Extra uncaptured column
    with_sandia = base.copy()
    with_sandia["Tsandia"] = 35.0
    with pytest.raises(WeatherValidationError, match="Tsandia"):
        validate_sy_weather(with_sandia)

    # Duplicate column
    dup_col = pd.concat([base, base[["ghi"]]], axis=1)
    with pytest.raises(WeatherValidationError, match=r"Duplicate weather columns.*ghi"):
        validate_sy_weather(dup_col)

    # Component mismatch with Time
    bad_hour = base.copy()
    bad_hour.loc[1, "Hour"] = 9
    with pytest.raises(
        WeatherValidationError, match=r"Time at row 1.*does not match column 'Hour'"
    ):
        validate_sy_weather(bad_hour)

    # Physical domain violation
    bad_ghi = base.copy()
    bad_ghi.loc[2, "ghi"] = -0.5
    with pytest.raises(WeatherValidationError, match=r"'ghi' violates >= 0\.0 at row 2"):
        validate_sy_weather(bad_ghi)

    # Non-finite value
    nan_temp = base.copy()
    nan_temp.loc[1, "temp_air"] = float("nan")
    with pytest.raises(WeatherValidationError, match=r"Non-finite value in 'temp_air' at row 1"):
        validate_sy_weather(nan_temp)

    # Non-integer Year dtype
    float_year = base.copy()
    float_year["Year"] = float_year["Year"].astype(float)
    with pytest.raises(WeatherValidationError, match=r"Column 'Year' must have integer dtype"):
        validate_sy_weather(float_year)

    # Unparseable timestamp
    bad_ts = base.copy()
    bad_ts["Time"] = [ts.isoformat() for ts in bad_ts["Time"]]
    bad_ts.loc[3, "Time"] = "not-a-timestamp"
    with pytest.raises(WeatherValidationError, match=r"row 3.*is invalid"):
        validate_sy_weather(bad_ts)

    # Nonzero seconds
    bad_sec = base.copy()
    bad_sec["Time"] = [ts.isoformat() for ts in bad_sec["Time"]]
    bad_sec.loc[1, "Time"] = datetime(2019, 1, 1, 1, 0, 5, tzinfo=TZ_MINUS_6).isoformat()
    with pytest.raises(WeatherValidationError, match=r"row 1.*whole minutes"):
        validate_sy_weather(bad_sec)


def test_weather_module_does_not_import_dash_or_plotly() -> None:
    source = (ROOT / "backend/src/sunergy/weather.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])
    assert "dash" not in imported
    assert "plotly" not in imported
