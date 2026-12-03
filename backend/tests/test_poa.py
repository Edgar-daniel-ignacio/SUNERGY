"""Tests for S2 POA effective irradiance calculation (non-mutating, stateless, two modes)."""

import ast
import pickle
from datetime import timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.contracts import WeatherSeries
from sunergy.poa import (
    AUTOMATIC_SURFACE_AZIMUTH_DEG,
    POA_COLUMNS,
    PoaValidationError,
    calculate_poa,
    resolve_orientation,
)
from sunergy.weather import (
    WEATHER_INPUT_COLUMNS,
    dataframe_to_weather_series,
    validate_sy_weather,
    validate_tmy_weather,
)

ROOT = Path(__file__).resolve().parents[2]
TMY_RAW_CSV = ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"
MVP_G_CSV = ROOT / "tests/fixtures/legacy/mvp/g_2019_8760.csv"
TEMIXCO_LAT = 18.84045
TEMIXCO_LON = -99.23625
TZ_MINUS_6 = timezone(timedelta(hours=-6))


def _make_sy_weather_df(periods: int = 12, interval_minutes: int = 15) -> pd.DataFrame:
    index = pd.date_range(
        "2024-06-21 09:00:00-06:00",
        periods=periods,
        freq=f"{interval_minutes}min",
        name="Time",
    )
    raw = pd.DataFrame(
        {
            "Year": index.year.to_numpy(dtype=np.int64),
            "Month": index.month.to_numpy(dtype=np.int64),
            "Day": index.day.to_numpy(dtype=np.int64),
            "Hour": index.hour.to_numpy(dtype=np.int64),
            "Minute": index.minute.to_numpy(dtype=np.int64),
            "temp_air": np.full(periods, 25.0, dtype=np.float64),
            "temp_dew": np.full(periods, 10.0, dtype=np.float64),
            "dhi": np.full(periods, 120.0, dtype=np.float64),
            "dni": np.full(periods, 700.0, dtype=np.float64),
            "ghi": np.full(periods, 650.0, dtype=np.float64),
            "albedo": np.full(periods, 0.2, dtype=np.float64),
            "pressure": np.full(periods, 880.0, dtype=np.float64),
            "wind_direction": np.full(periods, 180.0, dtype=np.float64),
            "wind_speed": np.full(periods, 2.0, dtype=np.float64),
        },
        index=index,
    )
    return validate_sy_weather(raw, interval_minutes=interval_minutes)


def test_caller_dataframe_remains_byte_identical_with_distinct_id() -> None:
    weather_df = _make_sy_weather_df(periods=24, interval_minutes=60)
    before_id = id(weather_df)
    before_dtypes = weather_df.dtypes.to_dict()
    before_column_bytes = {col: weather_df[col].to_numpy().tobytes() for col in weather_df.columns}
    before_index_bytes = weather_df.index.asi8.tobytes()
    before_pickle = pickle.dumps(weather_df)
    before_csv = weather_df.to_csv()
    snapshot = weather_df.copy(deep=True)

    auto_result = calculate_poa(weather_df, TEMIXCO_LAT, TEMIXCO_LON)
    explicit_result = calculate_poa(
        weather_df,
        latitude=TEMIXCO_LAT,
        longitude=TEMIXCO_LON,
        tilt=30.0,
        azimuth=150.0,
    )

    assert id(auto_result) != before_id
    assert id(explicit_result) != before_id
    assert id(auto_result) != id(explicit_result)

    # Caller DataFrame retains exact schema, identity, dtypes, and byte representation.
    assert tuple(weather_df.columns) == WEATHER_INPUT_COLUMNS
    for col in POA_COLUMNS:
        assert col not in weather_df.columns
    assert weather_df.dtypes.to_dict() == before_dtypes
    pd.testing.assert_frame_equal(weather_df, snapshot, check_exact=True)
    assert weather_df.index.asi8.tobytes() == before_index_bytes
    for col, raw_bytes in before_column_bytes.items():
        assert weather_df[col].to_numpy().tobytes() == raw_bytes
    assert pickle.dumps(weather_df) == before_pickle
    assert weather_df.to_csv() == before_csv

    # Mutating returned frames must not share memory with caller DataFrame.
    auto_result.loc[auto_result.index[0], "dni"] = 0.0
    auto_result.loc[auto_result.index[0], "Poa_global"] = 9999.0
    assert weather_df.index.asi8.tobytes() == before_index_bytes
    for col, raw_bytes in before_column_bytes.items():
        assert weather_df[col].to_numpy().tobytes() == raw_bytes
    assert pickle.dumps(weather_df) == before_pickle
    assert weather_df.to_csv() == before_csv


def test_caller_dataframe_with_existing_poa_columns_remains_unchanged() -> None:
    weather_with_poa = calculate_poa(
        _make_sy_weather_df(periods=8, interval_minutes=60),
        TEMIXCO_LAT,
        TEMIXCO_LON,
    )
    before_id = id(weather_with_poa)
    before_pickle = pickle.dumps(weather_with_poa)
    snapshot = weather_with_poa.copy(deep=True)

    recalculated = calculate_poa(
        weather_with_poa,
        latitude=TEMIXCO_LAT,
        longitude=TEMIXCO_LON,
        tilt=45.0,
        azimuth=90.0,
    )

    assert id(recalculated) != before_id
    pd.testing.assert_frame_equal(weather_with_poa, snapshot, check_exact=True)
    assert pickle.dumps(weather_with_poa) == before_pickle
    assert not np.allclose(recalculated["Poa_global"], weather_with_poa["Poa_global"])


def test_automatic_orientation_matches_explicit_latitude_and_south() -> None:
    weather_df = _make_sy_weather_df(periods=24, interval_minutes=60)
    assert resolve_orientation(TEMIXCO_LAT) == (TEMIXCO_LAT, AUTOMATIC_SURFACE_AZIMUTH_DEG)
    assert resolve_orientation(TEMIXCO_LAT, tilt=25.0, azimuth=90.0) == (25.0, 90.0)

    auto_result = calculate_poa(weather_df, TEMIXCO_LAT, TEMIXCO_LON)
    explicit_equiv = calculate_poa(
        weather_df,
        TEMIXCO_LAT,
        TEMIXCO_LON,
        tilt=TEMIXCO_LAT,
        azimuth=180.0,
    )

    pd.testing.assert_frame_equal(auto_result, explicit_equiv, check_exact=True)


def test_explicit_orientation_and_coordinates_affect_poa() -> None:
    weather_df = _make_sy_weather_df(periods=12, interval_minutes=30)

    auto_temixco = calculate_poa(weather_df, TEMIXCO_LAT, TEMIXCO_LON)
    east_vertical = calculate_poa(weather_df, TEMIXCO_LAT, TEMIXCO_LON, tilt=90.0, azimuth=90.0)
    same_orient_other_site = calculate_poa(
        weather_df,
        latitude=40.0,
        longitude=-105.0,
        tilt=TEMIXCO_LAT,
        azimuth=180.0,
    )

    assert not np.allclose(auto_temixco["Poa_global"], east_vertical["Poa_global"])
    assert not np.allclose(auto_temixco["Poa_global"], same_orient_other_site["Poa_global"])


def test_repeated_calls_carry_no_hidden_state() -> None:
    weather_df = _make_sy_weather_df(periods=16, interval_minutes=30)

    first_auto = calculate_poa(weather_df, TEMIXCO_LAT, TEMIXCO_LON)
    _ = calculate_poa(weather_df, 35.0, -100.0, tilt=45.0, azimuth=210.0)
    second_auto = calculate_poa(weather_df, TEMIXCO_LAT, TEMIXCO_LON)

    pd.testing.assert_frame_equal(first_auto, second_auto, check_exact=True)


def test_tmy_fixture_reproduces_legacy_poa_columns_without_mutating_input() -> None:
    tmy_df = validate_tmy_weather(TMY_RAW_CSV)
    snapshot = tmy_df.copy(deep=True)
    before_id = id(tmy_df)

    result = calculate_poa(tmy_df, TEMIXCO_LAT, TEMIXCO_LON)
    assert id(result) != before_id
    pd.testing.assert_frame_equal(tmy_df, snapshot, check_exact=True)
    assert tuple(result.columns) == (*WEATHER_INPUT_COLUMNS, *POA_COLUMNS)
    assert len(result) == len(tmy_df)
    assert result.index.equals(tmy_df.index)

    for col in POA_COLUMNS:
        values = result[col].to_numpy()
        assert np.isfinite(values).all()
        assert (values >= 0.0).all()

    np.testing.assert_allclose(
        result["Poa_diffuse"].to_numpy(),
        result["Poa_sky_diffuse"].to_numpy() + result["Poa_ground_diffuse"].to_numpy(),
        rtol=1e-12,
        atol=1e-12,
    )
    np.testing.assert_allclose(
        result["Poa_global"].to_numpy(),
        result["Poa_direct"].to_numpy() + result["Poa_diffuse"].to_numpy(),
        rtol=1e-12,
        atol=1e-12,
    )

    ref_df = validate_tmy_weather(MVP_G_CSV)
    for col in POA_COLUMNS:
        np.testing.assert_allclose(
            result[col].to_numpy(),
            ref_df[col].to_numpy(),
            rtol=1e-12,
            atol=1e-12,
        )


def test_accepts_non_legacy_row_count_and_weather_series_contract() -> None:
    sy_10_rows = _make_sy_weather_df(periods=10, interval_minutes=5)
    sy_result = calculate_poa(sy_10_rows, TEMIXCO_LAT, TEMIXCO_LON)
    assert len(sy_result) == 10
    assert tuple(sy_result.columns) == (*WEATHER_INPUT_COLUMNS, *POA_COLUMNS)

    mvp_df = validate_tmy_weather(MVP_G_CSV)
    series: WeatherSeries = dataframe_to_weather_series(mvp_df)
    series_result = calculate_poa(series, TEMIXCO_LAT, TEMIXCO_LON)
    assert isinstance(series_result, pd.DataFrame)
    assert tuple(series_result.columns) == tuple(mvp_df.columns)
    for col in POA_COLUMNS:
        np.testing.assert_allclose(
            series_result[col].to_numpy(),
            mvp_df[col].to_numpy(),
            rtol=1e-12,
            atol=1e-12,
        )


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"latitude": -90.1, "longitude": 0.0}, "latitude"),
        ({"latitude": 90.1, "longitude": 0.0}, "latitude"),
        ({"latitude": float("nan"), "longitude": 0.0}, "latitude"),
        ({"latitude": True, "longitude": 0.0}, "latitude"),
        ({"latitude": 0.0, "longitude": -180.1}, "longitude"),
        ({"latitude": 0.0, "longitude": 180.1}, "longitude"),
        ({"latitude": 0.0, "longitude": float("inf")}, "longitude"),
        ({"latitude": 18.0, "longitude": -99.0, "tilt": 20.0}, "both tilt and azimuth"),
        ({"latitude": 18.0, "longitude": -99.0, "azimuth": 180.0}, "both tilt and azimuth"),
        ({"latitude": 18.0, "longitude": -99.0, "tilt": -0.1, "azimuth": 180.0}, "tilt"),
        ({"latitude": 18.0, "longitude": -99.0, "tilt": 180.1, "azimuth": 180.0}, "tilt"),
        ({"latitude": 18.0, "longitude": -99.0, "tilt": 20.0, "azimuth": -0.1}, "azimuth"),
        ({"latitude": 18.0, "longitude": -99.0, "tilt": 20.0, "azimuth": 360.1}, "azimuth"),
    ],
)
def test_rejects_invalid_coordinates_and_orientation(kwargs: dict[str, Any], match: str) -> None:
    weather_df = _make_sy_weather_df(periods=4, interval_minutes=60)
    with pytest.raises(PoaValidationError, match=match):
        calculate_poa(weather_df, **kwargs)


def test_rejects_invalid_weather_inputs_without_mutating() -> None:
    base = _make_sy_weather_df(periods=4, interval_minutes=60)

    # Empty DataFrame
    with pytest.raises(PoaValidationError, match="empty"):
        calculate_poa(base.iloc[0:0], TEMIXCO_LAT, TEMIXCO_LON)

    # Naive DatetimeIndex
    naive = base.copy()
    naive.index = naive.index.tz_localize(None)
    with pytest.raises(PoaValidationError, match="timezone-aware"):
        calculate_poa(naive, TEMIXCO_LAT, TEMIXCO_LON)

    # Wrong index name
    bad_name = base.copy()
    bad_name.index.name = "timestamp"
    with pytest.raises(PoaValidationError, match="named 'Time'"):
        calculate_poa(bad_name, TEMIXCO_LAT, TEMIXCO_LON)

    # Duplicate timestamps
    dup_idx = base.iloc[[0, 0, 1, 2]].copy()
    with pytest.raises(PoaValidationError, match="unique"):
        calculate_poa(dup_idx, TEMIXCO_LAT, TEMIXCO_LON)

    # Missing required irradiance column
    missing_col = base.drop(columns=["dni"])
    with pytest.raises(PoaValidationError, match="Missing required POA weather columns: dni"):
        calculate_poa(missing_col, TEMIXCO_LAT, TEMIXCO_LON)

    # Negative irradiance
    neg_ghi = base.copy()
    neg_ghi.iloc[1, neg_ghi.columns.get_loc("ghi")] = -1.0
    with pytest.raises(PoaValidationError, match="ghi"):
        calculate_poa(neg_ghi, TEMIXCO_LAT, TEMIXCO_LON)

    # Albedo out of [0, 1]
    bad_albedo = base.copy()
    bad_albedo.iloc[2, bad_albedo.columns.get_loc("albedo")] = 1.2
    with pytest.raises(PoaValidationError, match="albedo"):
        calculate_poa(bad_albedo, TEMIXCO_LAT, TEMIXCO_LON)

    # Non-finite irradiance
    nan_dni = base.copy()
    nan_dni.iloc[0, nan_dni.columns.get_loc("dni")] = float("nan")
    with pytest.raises(PoaValidationError, match="Non-finite"):
        calculate_poa(nan_dni, TEMIXCO_LAT, TEMIXCO_LON)

    # Unsupported weather container type
    bad_input: Any = {"bad": base}
    with pytest.raises(PoaValidationError, match="Unsupported weather input type"):
        calculate_poa(bad_input, TEMIXCO_LAT, TEMIXCO_LON)


def test_poa_module_is_isolated_from_legacy_and_global_state() -> None:
    source = (ROOT / "backend/src/sunergy/poa.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])

    forbidden_imports = {
        "legacy",
        "Primer_Funcion_Clima",
        "Posicion_Solar",
        "timezonefinder",
        "warnings",
        "dash",
        "plotly",
        "fastapi",
    }
    assert imported.isdisjoint(forbidden_imports)

    # Ensure no module-level mutable assignments (only Final constants / private tuple tables).
    for stmt in tree.body:
        if isinstance(stmt, ast.AnnAssign):
            assert isinstance(stmt.annotation, ast.Subscript)
            assert isinstance(stmt.annotation.value, ast.Name)
            assert stmt.annotation.value.id == "Final"
        else:
            assert not isinstance(stmt, ast.Assign)
