"""Independent legacy thermal captures plus boundary and physical checks.

Fixtures come from executing original source before the modern kernels existed.
Synthetic conditions are not weather/measurements; equality does not establish
empirical thermal or annual-chain validation.
"""

import ast
import hashlib
import importlib.util
import json
from copy import deepcopy
from math import exp
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest
from pydantic import ValidationError

from sunergy.regression import (
    CaptureManifest,
    ComparisonOutput,
    QuantitySeries,
    compare_outputs,
)
from sunergy.replay import compare_thermal_reference, replay_thermal_capture
from sunergy.thermal import (
    LEGACY_THERMAL_CHECKLIST_CODES,
    SANDIA_MOUNTING_TABLE,
    THERMAL_MODELS,
    THERMAL_MODELS_BY_PARAMETER_TYPE,
    THERMAL_MODELS_BY_PROFILE,
    THERMAL_OUTPUT_COLUMNS,
    FaimanParameters,
    NoctParameters,
    SandiaParameters,
    ThermalModelKey,
    ThermalPoint,
    ThermalValidationError,
    calculate_thermal,
    calculate_thermal_series,
    resolve_thermal_model,
)
from sunergy.thermal_contracts import (
    SandiaProfile,
    ThermalRequest,
    ThermalResponse,
    ThermalSelectionRequest,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/legacy/thermal"


def capture() -> tuple[dict[str, Any], dict[str, Any], CaptureManifest]:
    inputs = json.loads((FIXTURE / "captured/inputs.json").read_text("utf-8"))
    outputs = json.loads((FIXTURE / "captured/outputs.json").read_text("utf-8"))
    manifest = CaptureManifest.model_validate_json(
        (FIXTURE / "captured/manifest.json").read_text("utf-8")
    )
    return inputs, outputs, manifest


def request_for_case(inputs: dict[str, Any], case: dict[str, Any]) -> ThermalRequest:
    if case["profile_id"] == "legacy-faiman-v1":
        parameters = {
            "profile_id": case["profile_id"],
            "u0_w_m2_k": case["arguments"][0],
            "u1_w_m2_k_per_m_s": case["arguments"][1],
        }
    else:
        parameters = {
            "profile_id": case["profile_id"],
            "nominal_operating_temperature_c": case["arguments"][0],
        }
    return ThermalRequest.model_validate(
        {
            "parameters": parameters,
            "points": [
                {
                    "record_id": row[0],
                    "poa_global_w_m2": row[1],
                    "ambient_temperature_c": row[2],
                    "wind_speed_m_s": row[3],
                }
                for row in inputs["rows"]
            ],
        }
    )


def comparison(ids: list[str], values: list[float]) -> ComparisonOutput:
    return ComparisonOutput(
        identifiers=ids, quantities={"temperature": QuantitySeries(unit="degC", values=values)}
    )


def test_thermal_capture_provenance_and_wrapper_are_intact() -> None:
    inputs, outputs, manifest = capture()
    assert manifest.capture_id == "legacy-thermal-synthetic-v1"
    assert "synthetic" in manifest.time_convention
    assert (
        manifest.catalog_snapshot,
        manifest.weather_snapshot,
        manifest.measurement_snapshot,
    ) == (
        None,
        None,
        None,
    )
    artifacts = [
        *manifest.source_files,
        manifest.dependency_lock,
        *manifest.inputs,
        *manifest.outputs,
    ]
    for artifact in artifacts:
        assert hashlib.sha256((ROOT / artifact.path).read_bytes()).hexdigest() == artifact.sha256
    wrapper = manifest.model_solver_grid["wrapper"]
    assert isinstance(wrapper, dict) and isinstance(wrapper["path"], str)
    assert hashlib.sha256((ROOT / wrapper["path"]).read_bytes()).hexdigest() == wrapper["sha256"]
    assert inputs == json.loads((FIXTURE / "inputs.json").read_text("utf-8"))
    assert len(outputs["cases"]) == len(inputs["cases"]) == 4


@pytest.mark.parametrize("case_index", range(4))
def test_modern_temperatures_reproduce_independent_capture(case_index: int) -> None:
    inputs, outputs, manifest = capture()
    case = inputs["cases"][case_index]
    expected = outputs["cases"][case_index]
    assert expected["case_id"] == case["case_id"]
    assert expected["profile_id"] == case["profile_id"]
    assert expected["return"] is None
    assert expected["columns"] == ["Poa_global", "temp_air", "wind_speed", case["output_column"]]
    assert [row[:-1] for row in expected["records"]] == [row[1:] for row in inputs["rows"]]
    assert expected["missing_irradiance_failure"]["exception_type"] == "AttributeError"
    request = request_for_case(inputs, case)
    points, parameters = request.to_calculation_inputs()
    unchanged = deepcopy((points, parameters))
    result = calculate_thermal(points, parameters)
    assert (points, parameters) == unchanged
    response = ThermalResponse.from_result(result)
    assert response.legacy_output_column == case["output_column"]
    assert response.profile_id == case["profile_id"]
    assert response.unit == "degC"
    actual = comparison(list(response.identifiers), list(response.temperature_c))
    reference = comparison(expected["identifiers"], [row[-1] for row in expected["records"]])
    result_comparison = compare_outputs(reference, actual, manifest.tolerances)
    assert result_comparison.passed and result_comparison.problems == []
    assert result_comparison.tolerated_deviations == []


def test_thermal_replay_reports_tolerated_deviations_and_checks_capture(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    manifest_path = FIXTURE / "captured/manifest.json"
    _, outputs, manifest = capture()

    responses, exact = replay_thermal_capture(ROOT, manifest_path)
    assert len(responses) == 4
    assert exact.passed is True
    assert exact.problems == []
    assert exact.tolerated_deviations == []

    perturbed = [response.model_copy(deep=True) for response in responses]
    perturbed[0] = perturbed[0].model_copy(
        update={
            "temperature_c": (
                perturbed[0].temperature_c[0] + 5e-13,
                *perturbed[0].temperature_c[1:],
            )
        }
    )
    within = compare_thermal_reference(outputs, perturbed, manifest)
    assert within.passed is True
    assert within.problems == []
    assert len(within.tolerated_deviations) == 1
    deviation = within.tolerated_deviations[0]
    assert deviation.quantity == "case[0]/faiman-ui-parameters/temperature"
    assert deviation.record_id == "dark-calm"
    assert deviation.index == 0
    assert deviation.unit == "degC"

    spec = importlib.util.spec_from_file_location(
        "replay_backend_script", ROOT / "scripts/replay_backend.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "replay_thermal_capture", lambda root, path: (perturbed, within))

    report_path = tmp_path / "thermal_report.json"
    module.main(["--manifest", str(manifest_path), "--report", str(report_path)])
    captured = capsys.readouterr()
    assert "[tolerada]" in captured.err
    assert "case[0]/faiman-ui-parameters/temperature[0]" in captured.err
    parsed_stdout = json.loads(captured.out)
    parsed_report = json.loads(report_path.read_text("utf-8"))
    assert parsed_stdout == parsed_report
    assert parsed_report[0]["passed"] is True
    assert parsed_report[0]["verdict"] == "APTO"
    assert parsed_report[0]["differences"] == []
    assert len(parsed_report[0]["tolerated_deviations"]) == 1
    assert (
        parsed_report[0]["tolerated_deviations"][0]["quantity"]
        == "case[0]/faiman-ui-parameters/temperature"
    )


def test_temperature_or_record_order_discrepancy_fails_comparison() -> None:
    _, outputs, manifest = capture()
    case = outputs["cases"][0]
    reference = comparison(case["identifiers"], [row[-1] for row in case["records"]])
    perturbed = reference.model_copy(deep=True)
    perturbed.quantities["temperature"].values[2] += 0.01
    assert not compare_outputs(reference, perturbed, manifest.tolerances).passed
    perturbed = reference.model_copy(deep=True)
    perturbed.identifiers.reverse()
    assert (
        "identifiers/order differ"
        in compare_outputs(reference, perturbed, manifest.tolerances).problems
    )


def test_faiman_reference_conditions_and_wind_cooling() -> None:
    # Faiman T=Ta+E/(U0+U1*WS): 700/(25+10*1)=20 K, 700/25=28 K.
    # Formulation: pvlib official faiman documentation; equation checks are
    # separate from a second pvlib call and do not establish empirical accuracy.
    points = (
        ThermalPoint("dark", 0, 20, 1),
        ThermalPoint("calm", 700, 20, 0),
        ThermalPoint("wind", 700, 20, 1),
    )
    result = calculate_thermal(points, FaimanParameters(25, 10))
    assert result.temperature_c == (20, 48, 40)


def test_noct_reference_and_zero_irradiance_and_wind_independence() -> None:
    # At the legacy 800 W/m2, 20 degC reference, output equals supplied TNMOT.
    points = (
        ThermalPoint("dark", 0, -5, 0),
        ThermalPoint("reference", 800, 20, 1),
        ThermalPoint("wind-change", 800, 20, 7),
    )
    assert calculate_thermal(points, NoctParameters(43)).temperature_c == (-5, 43, 43)


@pytest.mark.parametrize(
    "change",
    [
        {"poa_global_w_m2": -1},
        {"wind_speed_m_s": -1},
        {"ambient_temperature_c": -273.15},
        {"ambient_temperature_c": float("nan")},
        {"poa_global_w_m2": float("inf")},
    ],
)
def test_point_boundary_rejects_unsupported_conditions(change: dict[str, float]) -> None:
    inputs, _, _ = capture()
    request = request_for_case(inputs, inputs["cases"][0]).model_dump()
    request["points"][0].update(change)
    with pytest.raises(ValidationError):
        ThermalRequest.model_validate(request)


def test_missing_parameters_records_and_unknown_sandia_profile_fail_explicitly() -> None:
    inputs, _, _ = capture()
    valid = request_for_case(inputs, inputs["cases"][0]).model_dump()
    missing = deepcopy(valid)
    del missing["points"][0]["poa_global_w_m2"]
    with pytest.raises(ValidationError):
        ThermalRequest.model_validate(missing)
    for parameters in (
        {"profile_id": "legacy-faiman-v1", "u0_w_m2_k": 0, "u1_w_m2_k_per_m_s": 6.84},
        {"profile_id": "legacy-faiman-v1", "u0_w_m2_k": 25},
        {"profile_id": "legacy-noct-v1", "nominal_operating_temperature_c": 20},
        {"profile_id": "legacy-sandia-v1"},
    ):
        with pytest.raises(ValidationError):
            ThermalRequest.model_validate({**valid, "parameters": parameters})
    for points in ([], [valid["points"][0], valid["points"][0]]):
        with pytest.raises(ValidationError):
            ThermalRequest.model_validate({**valid, "points": points})


def test_cross_field_heat_loss_overflow_and_nonfinite_result_fail() -> None:
    inputs, _, _ = capture()
    request = request_for_case(inputs, inputs["cases"][0]).model_dump()
    request["parameters"]["u1_w_m2_k_per_m_s"] = 1e308
    with pytest.raises(ValidationError, match="Combined heat-loss"):
        ThermalRequest.model_validate(request)
    with pytest.raises(ValueError, match="heat-loss"):
        calculate_thermal((ThermalPoint("wind", 800, 20, 2),), FaimanParameters(25, 1e308))
    with pytest.raises(ValueError, match="result"):
        calculate_thermal((ThermalPoint("hot", 1e308, 20, 1),), NoctParameters(1e308))


def test_direct_kernel_and_output_boundary_reject_incoherent_records() -> None:
    with pytest.raises(ValueError):
        ThermalPoint("invalid", -1, 20, 1)
    with pytest.raises(ValueError):
        FaimanParameters(0, 6.84)
    with pytest.raises(ValueError):
        NoctParameters(20)
    with pytest.raises(ValueError):
        calculate_thermal((), NoctParameters(43))
    repeated = ThermalPoint("repeated", 800, 20, 1)
    with pytest.raises(ValueError):
        calculate_thermal((repeated, repeated), NoctParameters(43))
    with pytest.raises(ValidationError):
        ThermalResponse(
            profile_id="legacy-noct-v1",
            legacy_output_column="TFeinman",
            identifiers=("point",),
            temperature_c=(43,),
        )
    with pytest.raises(ValidationError):
        ThermalResponse(
            profile_id="legacy-noct-v1",
            legacy_output_column="NOCT",
            identifiers=("point", "missing"),
            temperature_c=(43,),
        )


def _sample_poa_frame(rows: int = 5) -> pd.DataFrame:
    index = pd.date_range("2024-06-21 10:00:00-06:00", periods=rows, freq="60min", name="Time")
    return pd.DataFrame(
        {
            "Poa_global": np.linspace(0.0, 1000.0, rows, dtype=np.float64),
            "temp_air": np.linspace(15.0, 35.0, rows, dtype=np.float64),
            "wind_speed": np.linspace(0.5, 4.5, rows, dtype=np.float64),
        },
        index=index,
    )


def test_thermal_model_tables_bind_legacy_columns_profiles_and_sandia_selectors() -> None:
    assert tuple(THERMAL_MODELS) == ("faiman", "sandia", "noct")
    assert THERMAL_OUTPUT_COLUMNS == ("TFeinman", "Tsandia", "NOCT")
    assert {k: v.output_column for k, v in THERMAL_MODELS.items()} == {
        "faiman": "TFeinman",
        "sandia": "Tsandia",
        "noct": "NOCT",
    }
    assert set(THERMAL_MODELS_BY_PROFILE) == {
        "legacy-faiman-v1",
        "legacy-sandia-v1",
        "legacy-noct-v1",
    }
    assert set(THERMAL_MODELS_BY_PARAMETER_TYPE) == {
        FaimanParameters,
        SandiaParameters,
        NoctParameters,
    }
    assert dict(LEGACY_THERMAL_CHECKLIST_CODES) == {1: "faiman", 2: "sandia", 3: "noct"}
    assert resolve_thermal_model("sandia").output_column == "Tsandia"
    assert resolve_thermal_model("legacy-sandia-v1").model_key == "sandia"
    assert resolve_thermal_model(2).output_column == "Tsandia"
    bad_selectors: tuple[Any, ...] = (0, 4, True, "unknown")
    for bad_selector in bad_selectors:
        with pytest.raises(ThermalValidationError):
            resolve_thermal_model(bad_selector)

    assert tuple(SANDIA_MOUNTING_TABLE) == (1, 2, 3, 4)
    expected_sandia = {
        1: ("glass/glass open-rack", -3.47, -0.0594, 3.0),
        2: ("glass/glass close-roof", -2.98, -0.0471, 1.0),
        3: ("glass/polymer open/rack", -3.56, -0.0750, 3.0),
        4: ("glass/polymer insulated back", -2.81, -0.0455, 0.0),
    }
    for selector, (label, a, b, delta_t_c) in expected_sandia.items():
        spec = SANDIA_MOUNTING_TABLE[selector]
        assert (spec.label, spec.a, spec.b, spec.delta_t_c) == (label, a, b, delta_t_c)


@pytest.mark.parametrize("selector", [1, 2, 3, 4])
def test_sandia_selectors_one_to_four_through_request_contract(selector: int) -> None:
    request = ThermalRequest.model_validate(
        {
            "parameters": {
                "profile_id": "legacy-sandia-v1",
                "mounting_selector": selector,
            },
            "points": [
                {
                    "record_id": "dark",
                    "poa_global_w_m2": 0.0,
                    "ambient_temperature_c": 18.0,
                    "wind_speed_m_s": 1.0,
                },
                {
                    "record_id": "calm",
                    "poa_global_w_m2": 1000.0,
                    "ambient_temperature_c": 25.0,
                    "wind_speed_m_s": 0.0,
                },
                {
                    "record_id": "windy",
                    "poa_global_w_m2": 1000.0,
                    "ambient_temperature_c": 25.0,
                    "wind_speed_m_s": 4.0,
                },
            ],
        }
    )
    points, parameters = request.to_calculation_inputs()
    assert isinstance(parameters, SandiaParameters)
    result = calculate_thermal(points, parameters)
    response = ThermalResponse.from_result(result)
    assert response.profile_id == "legacy-sandia-v1"
    assert response.legacy_output_column == "Tsandia"
    assert response.unit == "degC"
    assert response.identifiers == ("dark", "calm", "windy")

    spec = SANDIA_MOUNTING_TABLE[selector]
    expected = tuple(
        pt.poa_global_w_m2 * exp(spec.a + spec.b * pt.wind_speed_m_s)
        + pt.ambient_temperature_c
        + (pt.poa_global_w_m2 / 1000.0) * spec.delta_t_c
        for pt in points
    )
    assert response.temperature_c[0] == pytest.approx(18.0, abs=0.0, rel=0.0)
    assert response.temperature_c[2] < response.temperature_c[1]
    assert response.temperature_c == pytest.approx(expected, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("bad_selector", [0, 5, 6, -1, True, False, 1.0, "1", None])
def test_sandia_rejects_out_of_domain_selectors(bad_selector: Any) -> None:
    with pytest.raises(ValidationError):
        SandiaProfile.model_validate(
            {"profile_id": "legacy-sandia-v1", "mounting_selector": bad_selector}
        )
    with pytest.raises(ThermalValidationError):
        SandiaParameters(bad_selector)


def test_sandia_rejects_mismatched_response_column_and_overflow() -> None:
    for wrong_column in ("TFeinman", "NOCT"):
        with pytest.raises(ValidationError):
            ThermalResponse(
                profile_id="legacy-sandia-v1",
                legacy_output_column=wrong_column,
                identifiers=("point",),
                temperature_c=(45.0,),
            )
    with pytest.raises(ThermalValidationError, match="result"):
        calculate_thermal((ThermalPoint("hot", 1e308, 1.797e308, 0.0),), SandiaParameters(1))


@pytest.mark.parametrize(
    "selected_keys",
    [
        ("faiman",),
        ("sandia",),
        ("noct",),
        ("faiman", "sandia"),
        ("faiman", "noct"),
        ("sandia", "noct"),
        ("faiman", "sandia", "noct"),
    ],
)
def test_thermal_selection_request_and_series_cover_all_seven_combinations(
    selected_keys: tuple[ThermalModelKey, ...],
) -> None:
    profile_payloads: dict[str, dict[str, Any]] = {
        "faiman": {"profile_id": "legacy-faiman-v1", "u0_w_m2_k": 25.0, "u1_w_m2_k_per_m_s": 6.84},
        "sandia": {"profile_id": "legacy-sandia-v1", "mounting_selector": 3},
        "noct": {"profile_id": "legacy-noct-v1", "nominal_operating_temperature_c": 43.0},
    }
    selection = ThermalSelectionRequest.model_validate(
        {"models": [profile_payloads[key] for key in selected_keys]}
    )
    params = selection.to_parameters()

    poa_df = _sample_poa_frame(rows=5)
    before_id = id(poa_df)
    before_bytes = {col: poa_df[col].to_numpy().tobytes() for col in poa_df.columns}
    before_index_bytes = poa_df.index.asi8.tobytes()
    snapshot = poa_df.copy(deep=True)

    result_df = calculate_thermal_series(poa_df, params)

    assert id(result_df) != before_id
    pd.testing.assert_frame_equal(poa_df, snapshot, check_exact=True)
    for col, raw_bytes in before_bytes.items():
        assert poa_df[col].to_numpy().tobytes() == raw_bytes
    assert poa_df.index.asi8.tobytes() == before_index_bytes

    expected_cols = {THERMAL_MODELS[key].output_column for key in selected_keys}
    unselected_cols = {"TFeinman", "Tsandia", "NOCT"} - expected_cols
    for col in expected_cols:
        assert col in result_df.columns
    for col in unselected_cols:
        assert col not in result_df.columns

    points = tuple(
        ThermalPoint(
            str(idx),
            float(row["Poa_global"]),
            float(row["temp_air"]),
            float(row["wind_speed"]),
        )
        for idx, row in poa_df.iterrows()
    )
    for param in params:
        point_result = calculate_thermal(points, param)
        np.testing.assert_allclose(
            result_df[point_result.legacy_output_column].to_numpy(dtype=np.float64),
            point_result.temperature_c,
            rtol=1e-12,
            atol=1e-12,
        )


def test_thermal_series_rejects_missing_or_invalid_data_and_selections() -> None:
    base = _sample_poa_frame(rows=4)
    noct_only = NoctParameters(43.0)

    # Missing required columns (including wind_speed for NOCT, matching legacy boundary)
    for missing_col in ("Poa_global", "temp_air", "wind_speed"):
        with pytest.raises(ThermalValidationError, match=missing_col):
            calculate_thermal_series(base.drop(columns=[missing_col]), noct_only)

    # Empty, non-DataFrame, and Time index invariants
    with pytest.raises(ThermalValidationError, match="empty"):
        calculate_thermal_series(base.iloc[0:0], noct_only)
    bad_frame: Any = {"Poa_global": [0.0]}
    with pytest.raises(ThermalValidationError, match="DataFrame"):
        calculate_thermal_series(bad_frame, noct_only)

    naive = base.copy()
    naive.index = naive.index.tz_localize(None)
    with pytest.raises(ThermalValidationError, match="timezone-aware"):
        calculate_thermal_series(naive, noct_only)

    unnamed = base.copy()
    unnamed.index.name = "timestamp"
    with pytest.raises(ThermalValidationError, match="named 'Time'"):
        calculate_thermal_series(unnamed, noct_only)

    dup_idx = base.iloc[[0, 0, 1, 2]].copy()
    with pytest.raises(ThermalValidationError, match="unique"):
        calculate_thermal_series(dup_idx, noct_only)

    dup_cols = pd.concat([base, base[["Poa_global"]]], axis=1)
    with pytest.raises(ThermalValidationError, match="Duplicate"):
        calculate_thermal_series(dup_cols, noct_only)

    # Domain, type, and finiteness rejections
    neg_poa = base.copy()
    neg_poa.iloc[0, neg_poa.columns.get_loc("Poa_global")] = -0.1
    with pytest.raises(ThermalValidationError, match="Poa_global"):
        calculate_thermal_series(neg_poa, noct_only)

    neg_wind = base.copy()
    neg_wind.iloc[1, neg_wind.columns.get_loc("wind_speed")] = -0.5
    with pytest.raises(ThermalValidationError, match="wind_speed"):
        calculate_thermal_series(neg_wind, SandiaParameters(1))

    cold_air = base.copy()
    cold_air.iloc[0, cold_air.columns.get_loc("temp_air")] = -273.15
    with pytest.raises(ThermalValidationError, match="temp_air"):
        calculate_thermal_series(cold_air, noct_only)

    nan_poa = base.copy()
    nan_poa.iloc[2, nan_poa.columns.get_loc("Poa_global")] = float("nan")
    with pytest.raises(ThermalValidationError, match="Non-finite"):
        calculate_thermal_series(nan_poa, noct_only)

    bool_wind = base.copy()
    bool_wind["wind_speed"] = [True, False, True, False]
    with pytest.raises(ThermalValidationError, match="boolean"):
        calculate_thermal_series(bool_wind, noct_only)

    obj_bool_wind = base.copy()
    obj_bool_wind["wind_speed"] = pd.Series([True, 1.0, 2.0, 3.0], index=base.index, dtype=object)
    with pytest.raises(ThermalValidationError, match="boolean"):
        calculate_thermal_series(obj_bool_wind, noct_only)

    str_poa = base.copy()
    str_poa["Poa_global"] = ["bad", "100", "200", "300"]
    with pytest.raises(ThermalValidationError, match="non-numeric"):
        calculate_thermal_series(str_poa, noct_only)

    # Selection and overflow rejections
    with pytest.raises(ThermalValidationError, match="At least one"):
        calculate_thermal_series(base, ())
    with pytest.raises(ThermalValidationError, match="Duplicate"):
        calculate_thermal_series(base, (NoctParameters(43.0), NoctParameters(47.0)))
    with pytest.raises(ThermalValidationError, match="sequence of parameters"):
        calculate_thermal_series(base, "invalid")  # type: ignore[arg-type]
    with pytest.raises(ThermalValidationError, match="Unknown"):
        calculate_thermal_series(base, ("invalid",))  # type: ignore[arg-type]
    with pytest.raises(ThermalValidationError, match="heat-loss"):
        calculate_thermal_series(base, FaimanParameters(25.0, 1e308))
    hot_df = base.copy()
    hot_df.iloc[0, hot_df.columns.get_loc("Poa_global")] = 1e308
    with pytest.raises(ThermalValidationError, match="result"):
        calculate_thermal_series(hot_df, NoctParameters(1e308))

    with pytest.raises(ValidationError):
        ThermalSelectionRequest.model_validate({"models": []})
    with pytest.raises(ValidationError):
        ThermalSelectionRequest.model_validate(
            {
                "models": [
                    {"profile_id": "legacy-noct-v1", "nominal_operating_temperature_c": 43.0},
                    {"profile_id": "legacy-noct-v1", "nominal_operating_temperature_c": 45.0},
                ]
            }
        )
    with pytest.raises(ValidationError):
        ThermalSelectionRequest.model_validate({"models": [{"profile_id": "legacy-sandia-v1"}]})


def test_thermal_series_matches_mvp_faiman_column_when_fed_poa_output() -> None:
    mvp_g = ROOT / "tests/fixtures/legacy/mvp/g_2019_8760.csv"
    frame = pd.read_csv(mvp_g, index_col=0, float_precision="round_trip")
    frame.index = pd.to_datetime(frame.index)
    frame.index.name = "Time"
    expected_tfeinman = frame["TFeinman"].to_numpy(dtype=np.float64)
    poa_only = frame.drop(columns=["TFeinman"])

    out = calculate_thermal_series(poa_only, FaimanParameters(25.0, 6.84))
    np.testing.assert_allclose(
        out["TFeinman"].to_numpy(dtype=np.float64),
        expected_tfeinman,
        rtol=1e-12,
        atol=1e-12,
    )


def test_thermal_engine_is_isolated_from_dash_plotly_and_mutable_globals() -> None:
    source = (ROOT / "backend/src/sunergy/thermal.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])

    forbidden = {"dash", "plotly", "fastapi", "pydantic", "legacy"}
    assert imported.isdisjoint(forbidden)

    for stmt in tree.body:
        if isinstance(stmt, ast.AnnAssign):
            assert isinstance(stmt.annotation, ast.Subscript)
            assert isinstance(stmt.annotation.value, ast.Name)
            assert stmt.annotation.value.id == "Final"
        else:
            assert not isinstance(stmt, ast.Assign)
