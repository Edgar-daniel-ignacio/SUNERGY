"""Executable contract and missing-data failure checks for thermal models (F2-011).

Covers Faiman (`TFeinman`), Sandia (`Tsandia`), and NOCT (`NOCT`) execution through
both series and point/request contracts. Sandia and NOCT legacy annual parity remain
pending; no Sandia or NOCT capture is fabricated here.
"""

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest
from pydantic import ValidationError

from sunergy.application import request_thermal
from sunergy.thermal import (
    LEGACY_THERMAL_CHECKLIST_CODES,
    SANDIA_MOUNTING_TABLE,
    THERMAL_MODELS,
    THERMAL_MODELS_BY_PARAMETER_TYPE,
    THERMAL_MODELS_BY_PROFILE,
    THERMAL_OUTPUT_COLUMNS,
    THERMAL_REQUIRED_COLUMNS,
    FaimanParameters,
    NoctParameters,
    SandiaParameters,
    ThermalModelKey,
    ThermalOutputColumn,
    ThermalParameters,
    ThermalPoint,
    ThermalProfileId,
    ThermalValidationError,
    calculate_thermal,
    calculate_thermal_series,
    resolve_thermal_model,
)
from sunergy.thermal_contracts import (
    FaimanProfile,
    NoctProfile,
    SandiaProfile,
    ThermalRequest,
    ThermalResponse,
    ThermalSelectionRequest,
)

ROOT = Path(__file__).resolve().parents[2]
MVP_G_CAPTURE = ROOT / "tests/fixtures/legacy/mvp/g_2019_8760.csv"

_PROFILE_PAYLOADS: dict[ThermalModelKey, dict[str, Any]] = {
    "faiman": {
        "profile_id": "legacy-faiman-v1",
        "u0_w_m2_k": 25.0,
        "u1_w_m2_k_per_m_s": 6.84,
    },
    "sandia": {
        "profile_id": "legacy-sandia-v1",
        "mounting_selector": 1,
    },
    "noct": {
        "profile_id": "legacy-noct-v1",
        "nominal_operating_temperature_c": 43.0,
    },
}


def _poa_frame(rows: int = 4) -> pd.DataFrame:
    index = pd.date_range("2024-06-21 10:00:00+00:00", periods=rows, freq="60min", name="Time")
    return pd.DataFrame(
        {
            "Poa_global": np.linspace(0.0, 900.0, rows, dtype=np.float64),
            "temp_air": np.linspace(18.0, 30.0, rows, dtype=np.float64),
            "wind_speed": np.linspace(0.5, 3.5, rows, dtype=np.float64),
        },
        index=index,
    )


def _make_parameters(model_key: ThermalModelKey) -> ThermalParameters:
    if model_key == "faiman":
        return FaimanParameters(25.0, 6.84)
    if model_key == "sandia":
        return SandiaParameters(1)
    return NoctParameters(43.0)


@pytest.mark.parametrize(
    ("model_key", "profile_id", "output_column", "checklist_code"),
    [
        ("faiman", "legacy-faiman-v1", "TFeinman", 1),
        ("sandia", "legacy-sandia-v1", "Tsandia", 2),
        ("noct", "legacy-noct-v1", "NOCT", 3),
    ],
)
def test_each_thermal_model_binds_to_its_column_and_profile_contract(
    model_key: ThermalModelKey,
    profile_id: ThermalProfileId,
    output_column: ThermalOutputColumn,
    checklist_code: int,
) -> None:
    spec_by_key = THERMAL_MODELS[model_key]
    spec_by_profile = THERMAL_MODELS_BY_PROFILE[profile_id]
    param = _make_parameters(model_key)
    spec_by_param = THERMAL_MODELS_BY_PARAMETER_TYPE[type(param)]

    assert spec_by_key is spec_by_profile is spec_by_param
    assert resolve_thermal_model(model_key) is spec_by_key
    assert resolve_thermal_model(profile_id) is spec_by_key
    assert resolve_thermal_model(checklist_code) is spec_by_key
    assert LEGACY_THERMAL_CHECKLIST_CODES[checklist_code] == model_key
    assert spec_by_key.output_column == output_column
    assert output_column in THERMAL_OUTPUT_COLUMNS


@pytest.mark.parametrize(
    ("model_key", "expected_column"),
    [
        ("faiman", "TFeinman"),
        ("sandia", "Tsandia"),
        ("noct", "NOCT"),
    ],
)
def test_each_model_executes_series_via_selection_contract_without_mutation(
    model_key: ThermalModelKey,
    expected_column: ThermalOutputColumn,
) -> None:
    selection = ThermalSelectionRequest.model_validate({"models": [_PROFILE_PAYLOADS[model_key]]})
    params = selection.to_parameters()

    poa_df = _poa_frame(rows=6)
    snapshot = poa_df.copy(deep=True)

    result_df = calculate_thermal_series(poa_df, params)

    assert result_df is not poa_df
    pd.testing.assert_frame_equal(poa_df, snapshot, check_exact=True)
    pd.testing.assert_index_equal(result_df.index, poa_df.index, exact=True)
    assert expected_column in result_df.columns
    for other_col in set(THERMAL_OUTPUT_COLUMNS) - {expected_column}:
        assert other_col not in result_df.columns

    series = result_df[expected_column].to_numpy(dtype=np.float64)
    assert series.shape == (len(poa_df),)
    assert np.isfinite(series).all()
    assert (series > -273.15).all()

    points = tuple(
        ThermalPoint(
            str(idx),
            float(row["Poa_global"]),
            float(row["temp_air"]),
            float(row["wind_speed"]),
        )
        for idx, row in poa_df.iterrows()
    )
    point_result = calculate_thermal(points, params[0])
    assert point_result.legacy_output_column == expected_column
    np.testing.assert_allclose(series, point_result.temperature_c, rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("selector", [1, 2, 3, 4])
def test_sandia_selectors_produce_tsandia_through_request_and_series_contracts(
    selector: int,
) -> None:
    assert selector in SANDIA_MOUNTING_TABLE
    request = ThermalRequest.model_validate(
        {
            "parameters": {"profile_id": "legacy-sandia-v1", "mounting_selector": selector},
            "points": [
                {
                    "record_id": "dark",
                    "poa_global_w_m2": 0.0,
                    "ambient_temperature_c": 20.0,
                    "wind_speed_m_s": 1.0,
                },
                {
                    "record_id": "calm",
                    "poa_global_w_m2": 1000.0,
                    "ambient_temperature_c": 25.0,
                    "wind_speed_m_s": 0.0,
                },
                {
                    "record_id": "breezy",
                    "poa_global_w_m2": 1000.0,
                    "ambient_temperature_c": 25.0,
                    "wind_speed_m_s": 5.0,
                },
            ],
        }
    )
    response = request_thermal(request)
    assert isinstance(response, ThermalResponse)
    assert response.profile_id == "legacy-sandia-v1"
    assert response.legacy_output_column == "Tsandia"
    assert response.unit == "degC"
    assert response.identifiers == ("dark", "calm", "breezy")
    assert response.temperature_c[0] == pytest.approx(20.0, abs=1e-12)
    assert response.temperature_c[1] > response.temperature_c[2] > 25.0

    series_df = calculate_thermal_series(_poa_frame(rows=3), SandiaParameters(selector))
    assert "Tsandia" in series_df.columns
    assert np.isfinite(series_df["Tsandia"].to_numpy(dtype=np.float64)).all()


def test_noct_produces_noct_column_through_request_and_combined_series_contracts() -> None:
    request = ThermalRequest.model_validate(
        {
            "parameters": {"profile_id": "legacy-noct-v1", "nominal_operating_temperature_c": 45.0},
            "points": [
                {
                    "record_id": "dark",
                    "poa_global_w_m2": 0.0,
                    "ambient_temperature_c": 10.0,
                    "wind_speed_m_s": 0.5,
                },
                {
                    "record_id": "ref-calm",
                    "poa_global_w_m2": 800.0,
                    "ambient_temperature_c": 20.0,
                    "wind_speed_m_s": 0.0,
                },
                {
                    "record_id": "ref-windy",
                    "poa_global_w_m2": 800.0,
                    "ambient_temperature_c": 20.0,
                    "wind_speed_m_s": 8.0,
                },
            ],
        }
    )
    response = request_thermal(request)
    assert response.profile_id == "legacy-noct-v1"
    assert response.legacy_output_column == "NOCT"
    assert response.unit == "degC"
    assert response.temperature_c == pytest.approx((10.0, 45.0, 45.0), abs=1e-12)

    combined = ThermalSelectionRequest.model_validate(
        {"models": [_PROFILE_PAYLOADS["sandia"], _PROFILE_PAYLOADS["noct"]]}
    )
    combined_df = calculate_thermal_series(_poa_frame(rows=4), combined.to_parameters())
    assert "Tsandia" in combined_df.columns
    assert "NOCT" in combined_df.columns
    assert "TFeinman" not in combined_df.columns


def test_sandia_and_noct_execute_on_full_poa_capture_while_parity_remains_pending() -> None:
    frame = pd.read_csv(MVP_G_CAPTURE, index_col=0, float_precision="round_trip")
    frame.index = pd.to_datetime(frame.index)
    frame.index.name = "Time"

    # Paridad pendiente: la captura MVP real contiene TFeinman pero no Tsandia ni NOCT.
    assert "TFeinman" in frame.columns
    assert "Tsandia" not in frame.columns
    assert "NOCT" not in frame.columns

    poa_input = frame.drop(columns=["TFeinman"])
    out = calculate_thermal_series(
        poa_input,
        (SandiaParameters(1), NoctParameters(43.0)),
    )
    assert len(out) == 8760
    pd.testing.assert_index_equal(out.index, poa_input.index, exact=True)
    for col in ("Tsandia", "NOCT"):
        assert col in out.columns
        values = out[col].to_numpy(dtype=np.float64)
        assert np.isfinite(values).all()
        assert (values > -273.15).all()
    assert "TFeinman" not in out.columns


@pytest.mark.parametrize("model_key", ["faiman", "sandia", "noct"])
@pytest.mark.parametrize("missing_column", THERMAL_REQUIRED_COLUMNS)
def test_series_fails_explicitly_when_required_weather_column_is_missing(
    model_key: ThermalModelKey,
    missing_column: str,
) -> None:
    df = _poa_frame(rows=3).drop(columns=[missing_column])
    with pytest.raises(ThermalValidationError, match=missing_column):
        calculate_thermal_series(df, _make_parameters(model_key))


@pytest.mark.parametrize("model_key", ["faiman", "sandia", "noct"])
@pytest.mark.parametrize("target_column", THERMAL_REQUIRED_COLUMNS)
@pytest.mark.parametrize("missing_cell", [float("nan"), None, pd.NA, ""])
def test_series_fails_explicitly_when_required_cell_value_is_missing(
    model_key: ThermalModelKey,
    target_column: str,
    missing_cell: object,
) -> None:
    df = _poa_frame(rows=3)
    if missing_cell is pd.NA:
        df[target_column] = pd.Series(
            [df[target_column].iloc[0], pd.NA, df[target_column].iloc[2]],
            index=df.index,
            dtype="Float64",
        )
    else:
        col_values: list[Any] = df[target_column].tolist()
        col_values[1] = missing_cell
        df[target_column] = col_values

    with pytest.raises(ThermalValidationError):
        calculate_thermal_series(df, _make_parameters(model_key))


@pytest.mark.parametrize("model_key", ["faiman", "sandia", "noct"])
def test_series_fails_explicitly_on_missing_or_invalid_time_index_and_empty_frame(
    model_key: ThermalModelKey,
) -> None:
    params = _make_parameters(model_key)
    base = _poa_frame(rows=3)

    with pytest.raises(ThermalValidationError, match="empty"):
        calculate_thermal_series(base.iloc[0:0], params)

    nat_index_df = base.copy()
    nat_index_df.index = pd.DatetimeIndex(
        [base.index[0], pd.NaT, base.index[2]],
        name="Time",
    )
    with pytest.raises(ThermalValidationError, match="missing timestamps"):
        calculate_thermal_series(nat_index_df, params)

    naive_df = base.copy()
    naive_df.index = naive_df.index.tz_localize(None)
    with pytest.raises(ThermalValidationError, match="timezone-aware"):
        calculate_thermal_series(naive_df, params)

    wrong_name_df = base.copy()
    wrong_name_df.index.name = None
    with pytest.raises(ThermalValidationError, match="named 'Time'"):
        calculate_thermal_series(wrong_name_df, params)

    none_frame: Any = None
    with pytest.raises(ThermalValidationError, match="DataFrame"):
        calculate_thermal_series(none_frame, params)


def test_missing_parameters_and_out_of_domain_selectors_fail_explicitly() -> None:
    base = _poa_frame(rows=2)

    with pytest.raises(ThermalValidationError, match="At least one"):
        calculate_thermal_series(base, ())
    none_params: Any = None
    with pytest.raises(ThermalValidationError, match="parameters"):
        calculate_thermal_series(base, none_params)

    with pytest.raises(ValidationError):
        ThermalSelectionRequest.model_validate({"models": []})
    with pytest.raises(ValidationError):
        SandiaProfile.model_validate({"profile_id": "legacy-sandia-v1"})
    with pytest.raises(ValidationError):
        NoctProfile.model_validate({"profile_id": "legacy-noct-v1"})
    with pytest.raises(ValidationError):
        FaimanProfile.model_validate({"profile_id": "legacy-faiman-v1", "u0_w_m2_k": 25.0})

    for bad_selector in (0, 5, 6, -1, True, 1.0, "1", None):
        with pytest.raises(ValidationError):
            SandiaProfile.model_validate(
                {"profile_id": "legacy-sandia-v1", "mounting_selector": bad_selector}
            )
        with pytest.raises(ThermalValidationError):
            SandiaParameters(bad_selector)  # type: ignore[arg-type]

    for bad_noct in (20.0, 15.0, float("nan"), float("inf"), None):
        with pytest.raises(ValidationError):
            NoctProfile.model_validate(
                {"profile_id": "legacy-noct-v1", "nominal_operating_temperature_c": bad_noct}
            )
        with pytest.raises(ThermalValidationError):
            NoctParameters(bad_noct)  # type: ignore[arg-type]


@pytest.mark.parametrize("model_key", ["faiman", "sandia", "noct"])
@pytest.mark.parametrize(
    "missing_point_field",
    ["record_id", "poa_global_w_m2", "ambient_temperature_c", "wind_speed_m_s"],
)
def test_point_contract_fails_explicitly_when_point_datum_is_missing(
    model_key: ThermalModelKey,
    missing_point_field: str,
) -> None:
    point_payload: dict[str, Any] = {
        "record_id": "pt-1",
        "poa_global_w_m2": 800.0,
        "ambient_temperature_c": 20.0,
        "wind_speed_m_s": 1.0,
    }
    del point_payload[missing_point_field]

    with pytest.raises(ValidationError):
        ThermalRequest.model_validate(
            {"parameters": _PROFILE_PAYLOADS[model_key], "points": [point_payload]}
        )

    with pytest.raises(ThermalValidationError):
        calculate_thermal((), _make_parameters(model_key))
    with pytest.raises(ThermalValidationError):
        ThermalPoint("   ", 800.0, 20.0, 1.0)
