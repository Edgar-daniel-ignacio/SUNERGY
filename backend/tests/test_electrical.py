"""Unit and contract tests for S4 annual electrical series (F2-012)."""

import ast
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib
import pytest

from sunergy.contracts import ANNUAL_CAPTURE_COLUMNS, AnnualSeries, Placa
from sunergy.electrical import (
    ALL_ELECTRICAL_OUTPUT_COLUMNS,
    CANONICAL_MODEL_ORDER,
    ELECTRICAL_BASE_COLUMNS,
    ELECTRICAL_COMBINATIONS,
    ELECTRICAL_COMBINATIONS_BY_CHECKLIST,
    ELECTRICAL_COMBINATIONS_BY_MODELS,
    ELECTRICAL_MODELS,
    AnnualElectricalResult,
    ElectricalCalculationError,
    ElectricalCombinationKey,
    ElectricalCombinationSpec,
    ElectricalValidationError,
    ModuleAnnualElectricalSeries,
    calculate_electrical_series,
    dataframe_to_annual_series,
    detect_available_combination,
    filter_electrical_series,
    filter_module_electrical_series,
    resolve_combination,
    validate_electrical_frame,
)
from sunergy.plate import build_manual_plate, build_preset_plate
from sunergy.thermal import ThermalModelKey

ROOT = Path(__file__).resolve().parents[2]
ELECTRICAL_MODULE_PATH = ROOT / "backend/src/sunergy/electrical.py"
MVP_G_CSV = ROOT / "tests/fixtures/legacy/mvp/g_2019_8760.csv"

EXPECTED_COMBINATION_CONTRACTS: dict[
    ElectricalCombinationKey, tuple[tuple[int, ...], tuple[str, ...], tuple[str, ...]]
] = {
    "F": (
        (1,),
        ("TFeinman",),
        (
            "Poa_global",
            "Year",
            "Month",
            "Gamma_F",
            "Isc0_F",
            "Voc_F",
            "Imax_F",
            "Vmax_F",
            "Pmax_F",
            "T_Feinman",
            "AF",
        ),
    ),
    "S": (
        (2,),
        ("Tsandia",),
        (
            "Poa_global",
            "Year",
            "Month",
            "Gamma_S",
            "Isc0_S",
            "Voc_S",
            "Imax_S",
            "Vmax_S",
            "Pmax_S",
            "T_Sandia",
            "AS",
        ),
    ),
    "N": (
        (3,),
        ("NOCT",),
        (
            "Poa_global",
            "Year",
            "Month",
            "Gamma_NOCT",
            "Isc0_NOCT",
            "Voc_NOCT",
            "Imax_NOCT",
            "Vmax_NOCT",
            "Pmax_NOCT",
            "T_NOCT",
            "ANOCT",
        ),
    ),
    "F+S": (
        (1, 2),
        ("TFeinman", "Tsandia"),
        (
            "Poa_global",
            "Year",
            "Month",
            "Gamma_F",
            "Isc0_F",
            "Voc_F",
            "Imax_F",
            "Vmax_F",
            "Pmax_F",
            "T_Feinman",
            "AF",
            "Gamma_S",
            "Isc0_S",
            "Voc_S",
            "Imax_S",
            "Vmax_S",
            "Pmax_S",
            "T_Sandia",
            "AS",
        ),
    ),
    "F+N": (
        (1, 3),
        ("NOCT", "TFeinman"),
        (
            "Poa_global",
            "Year",
            "Month",
            "Gamma_NOCT",
            "Isc0_NOCT",
            "Voc_NOCT",
            "Imax_NOCT",
            "Vmax_NOCT",
            "Pmax_NOCT",
            "T_NOCT",
            "ANOCT",
            "Gamma_F",
            "Isc0_F",
            "Voc_F",
            "Imax_F",
            "Vmax_F",
            "Pmax_F",
            "T_Feinman",
            "AF",
        ),
    ),
    "S+N": (
        (2, 3),
        ("NOCT", "Tsandia"),
        (
            "Poa_global",
            "Year",
            "Month",
            "Gamma_NOCT",
            "Isc0_NOCT",
            "Voc_NOCT",
            "Imax_NOCT",
            "Vmax_NOCT",
            "Pmax_NOCT",
            "T_NOCT",
            "ANOCT",
            "Gamma_S",
            "Isc0_S",
            "Voc_S",
            "Imax_S",
            "Vmax_S",
            "Pmax_S",
            "T_Sandia",
            "AS",
        ),
    ),
    "F+S+N": (
        (1, 2, 3),
        ("NOCT", "TFeinman", "Tsandia"),
        (
            "Poa_global",
            "Year",
            "Month",
            "Gamma_NOCT",
            "Isc0_NOCT",
            "Voc_NOCT",
            "Imax_NOCT",
            "Vmax_NOCT",
            "Pmax_NOCT",
            "T_NOCT",
            "ANOCT",
            "Gamma_F",
            "Isc0_F",
            "Voc_F",
            "Imax_F",
            "Vmax_F",
            "Pmax_F",
            "T_Feinman",
            "AF",
            "Gamma_S",
            "Isc0_S",
            "Voc_S",
            "Imax_S",
            "Vmax_S",
            "Pmax_S",
            "T_Sandia",
            "AS",
        ),
    ),
}


def _second_module_plate() -> Placa:
    return build_manual_plate(
        {
            "p_max_w": 570.0,
            "v_mp_v": 38.5,
            "i_mp_a": 14.79,
            "v_oc_v": 45.8,
            "i_sc_a": 15.85,
            "alpha_sc_percent_per_c": 0.04,
            "beta_voc_percent_per_c": -0.25,
            "gamma_pmp_percent_per_c": -0.34,
            "cells_in_series": 66,
            "temp_ref_c": 27.5,
            "cell_type": "monoSi",
            "noct_c": 44.0,
        }
    )


def _sample_s3_frame(
    *,
    models: tuple[ThermalModelKey, ...] = ("faiman", "sandia", "noct"),
    periods: int = 8,
) -> pd.DataFrame:
    index = pd.date_range("2024-06-21 04:30:00-06:00", periods=periods, freq="60min", name="Time")
    poa = np.array([0.0, 0.0, 120.0, 450.0, 780.0, 960.0, 620.0, 0.0][:periods], dtype=np.float64)
    data: dict[str, Any] = {
        "Poa_global": poa,
        "Year": index.year.to_numpy(dtype=np.int64),
        "Month": index.month.to_numpy(dtype=np.int64),
    }
    if "faiman" in models:
        data["TFeinman"] = 18.0 + 0.03 * poa
    if "sandia" in models:
        data["Tsandia"] = 17.5 + 0.033 * poa
    if "noct" in models:
        data["NOCT"] = 18.5 + 0.02875 * poa
    return pd.DataFrame(data, index=index)


def test_seven_combination_contracts_and_legacy_column_order() -> None:
    assert len(ELECTRICAL_COMBINATIONS) == 7
    assert tuple(ELECTRICAL_COMBINATIONS) == ("F", "S", "N", "F+S", "F+N", "S+N", "F+S+N")
    assert ("Time",) + ELECTRICAL_COMBINATIONS["F"].output_columns == ANNUAL_CAPTURE_COLUMNS

    for key, (
        expected_codes,
        expected_thermal,
        expected_cols,
    ) in EXPECTED_COMBINATION_CONTRACTS.items():
        spec = ELECTRICAL_COMBINATIONS[key]
        assert spec.key == key
        assert spec.checklist_codes == expected_codes
        assert spec.required_thermal_columns == expected_thermal
        assert spec.output_columns == expected_cols
        assert ELECTRICAL_COMBINATIONS_BY_CHECKLIST[expected_codes] is spec
        assert ELECTRICAL_COMBINATIONS_BY_MODELS[frozenset(spec.models)] is spec
        assert tuple(m for m in CANONICAL_MODEL_ORDER if m in spec.models) == spec.models
        assert len(spec.output_columns) == len(ELECTRICAL_BASE_COLUMNS) + 8 * len(spec.models)


@pytest.mark.parametrize(
    ("selector", "expected_key"),
    [
        ("F", "F"),
        ("S", "S"),
        ("N", "N"),
        ("F+S", "F+S"),
        ("F+N", "F+N"),
        ("S+N", "S+N"),
        ("F+S+N", "F+S+N"),
        ([1], "F"),
        ([2], "S"),
        ([3], "N"),
        ([1, 2], "F+S"),
        ([3, 1], "F+N"),
        ([2, 3], "S+N"),
        ([3, 1, 2], "F+S+N"),
        (["faiman"], "F"),
        (["legacy-sandia-v1", "legacy-noct-v1"], "S+N"),
        (["N", "F", "S"], "F+S+N"),
    ],
)
def test_resolve_combination_accepts_all_canonical_and_sequence_forms(
    selector: Any,
    expected_key: ElectricalCombinationKey,
) -> None:
    resolved = resolve_combination(selector)
    assert resolved is ELECTRICAL_COMBINATIONS[expected_key]
    assert resolve_combination(resolved) is resolved


@pytest.mark.parametrize(
    "bad_selector",
    [
        "",
        "X",
        "F+S+N+F",
        [],
        [True],
        [1, 1],
        ["faiman", "F"],
        [4],
        ["unknown"],
        b"F",
        123,
        ElectricalCombinationSpec(
            key="F",
            models=("faiman",),
            checklist_codes=(1,),
            required_thermal_columns=("TFeinman",),
            output_columns=("Poa_global",),
            legacy_functions=("PE",),
        ),
    ],
)
def test_resolve_combination_rejects_invalid_selectors(bad_selector: Any) -> None:
    with pytest.raises(ElectricalValidationError):
        resolve_combination(bad_selector)


@pytest.mark.parametrize("combination_key", list(EXPECTED_COMBINATION_CONTRACTS))
def test_calculate_electrical_series_single_module_all_seven_combinations(
    combination_key: ElectricalCombinationKey,
) -> None:
    weather = _sample_s3_frame()
    plate = build_preset_plate()
    result = calculate_electrical_series(weather, plate, combination=combination_key)

    assert isinstance(result, AnnualElectricalResult)
    assert result.combination is ELECTRICAL_COMBINATIONS[combination_key]
    assert result.module_count == 1
    assert result.secondary is None
    assert result.primary.module_slot == 1
    assert result.primary.legacy_prefix == "PE"
    assert result.primary.placa == plate

    frame = result.primary.frame
    assert validate_electrical_frame(frame, combination_key) is result.combination
    assert tuple(frame.columns) == result.combination.output_columns
    assert frame.index.equals(weather.index)

    night_mask = weather["Poa_global"] == 0.0
    day_mask = weather["Poa_global"] > 0.0
    for model_key in result.combination.models:
        mspec = ELECTRICAL_MODELS[model_key]
        assert (frame.loc[night_mask, mspec.isc_column] == 0.0).all()
        assert (frame.loc[night_mask, mspec.voc_column] == 0.0).all()
        assert (frame.loc[night_mask, mspec.imax_column] == 0.0).all()
        assert (frame.loc[night_mask, mspec.vmax_column] == 0.0).all()
        assert (frame.loc[night_mask, mspec.pmax_column] == 0.0).all()
        assert (frame[mspec.gamma_column] > 0.0).all()
        assert (frame[mspec.ideality_column] > 0.0).all()
        assert (frame.loc[day_mask, mspec.pmax_column] > 0.0).all()
        np.testing.assert_allclose(
            frame[mspec.pmax_column].to_numpy(),
            (frame[mspec.imax_column] * frame[mspec.vmax_column]).to_numpy(),
            rtol=0.0,
            atol=0.0,
        )


@pytest.mark.parametrize("combination_key", list(EXPECTED_COMBINATION_CONTRACTS))
def test_calculate_electrical_series_two_modules_isolated_for_all_seven_combinations(
    combination_key: ElectricalCombinationKey,
) -> None:
    weather = _sample_s3_frame()
    plate_1 = build_preset_plate()
    plate_2 = _second_module_plate()
    result = calculate_electrical_series(weather, (plate_1, plate_2), combination=combination_key)

    assert result.module_count == 2
    assert result.primary.module_slot == 1
    assert result.primary.legacy_prefix == "PE"
    assert result.primary.placa == plate_1
    assert result.secondary is not None
    assert result.secondary.module_slot == 2
    assert result.secondary.legacy_prefix == "PE2"
    assert result.secondary.placa == plate_2
    assert result.primary.fit_parameters != result.secondary.fit_parameters

    assert validate_electrical_frame(result.primary.frame, combination_key) is result.combination
    assert validate_electrical_frame(result.secondary.frame, combination_key) is result.combination

    for model_key in result.combination.models:
        mspec = ELECTRICAL_MODELS[model_key]
        assert not np.allclose(
            result.primary.frame[mspec.pmax_column].to_numpy(),
            result.secondary.frame[mspec.pmax_column].to_numpy(),
        )
        assert not np.allclose(
            result.primary.frame[mspec.ideality_column].to_numpy(),
            result.secondary.frame[mspec.ideality_column].to_numpy(),
        )


def test_build_once_and_filter_covers_all_seven_combinations_without_recalculation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    weather = _sample_s3_frame()
    plates = (build_preset_plate(), _second_module_plate())

    direct_results = {
        key: calculate_electrical_series(weather, plates, combination=key)
        for key in ELECTRICAL_COMBINATIONS
    }
    full_result = direct_results["F+S+N"]

    def _forbid_call(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Filtering must not recalculate CEC/SAM or De Soto")

    monkeypatch.setattr(pvlib.ivtools.sdm, "fit_cec_sam", _forbid_call)
    monkeypatch.setattr(pvlib.pvsystem, "calcparams_desoto", _forbid_call)

    for key, expected in direct_results.items():
        filtered = full_result.filter(key)
        assert filtered is not full_result
        assert filtered.combination is ELECTRICAL_COMBINATIONS[key]
        assert filtered.module_count == 2
        assert filtered.primary.fit_parameters == expected.primary.fit_parameters
        assert filtered.secondary is not None and expected.secondary is not None
        assert filtered.secondary.fit_parameters == expected.secondary.fit_parameters
        pd.testing.assert_frame_equal(
            filtered.primary.frame, expected.primary.frame, check_exact=True
        )
        pd.testing.assert_frame_equal(
            filtered.secondary.frame, expected.secondary.frame, check_exact=True
        )
        # Filter helper also works at single-module level.
        mod_filtered = filter_module_electrical_series(full_result.primary, key)
        pd.testing.assert_frame_equal(mod_filtered.frame, expected.primary.frame, check_exact=True)


def test_filter_rejects_uncovered_models_and_returns_isolated_copy() -> None:
    weather = _sample_s3_frame(models=("faiman", "sandia"))
    base = calculate_electrical_series(weather, build_preset_plate(), combination="F+S")

    with pytest.raises(ElectricalValidationError, match="missing assembled models: noct"):
        base.filter("N")
    with pytest.raises(ElectricalValidationError, match="missing assembled models: noct"):
        filter_electrical_series(base, "F+S+N")

    only_f = base.filter("F")
    before = base.primary.frame["Pmax_F"].copy()
    only_f.primary.frame.loc[:, "Pmax_F"] = -999.0
    pd.testing.assert_series_equal(base.primary.frame["Pmax_F"], before, check_exact=True)


def test_input_not_mutated_and_s4_feedback_rejected() -> None:
    weather = _sample_s3_frame()
    snapshot = weather.copy(deep=True)
    result = calculate_electrical_series(weather, build_preset_plate(), combination="F+S+N")

    pd.testing.assert_frame_equal(weather, snapshot, check_exact=True)
    for forbidden_col in ("AF", "AS", "ANOCT"):
        assert forbidden_col not in weather.columns

    # Feeding S4 output directly back into S4 must fail explicitly.
    with pytest.raises(ElectricalValidationError, match="feedback prohibited"):
        calculate_electrical_series(result.primary.frame, build_preset_plate(), combination="F")

    # Even a weather frame tainted with any S4 column (e.g. AF or Pmax_S) must be rejected.
    tainted = weather.copy()
    tainted["AF"] = 1.5
    with pytest.raises(ElectricalValidationError, match="feedback prohibited"):
        calculate_electrical_series(tainted, build_preset_plate(), combination="F")


def test_b08_missing_noct_safety_and_auto_detection() -> None:
    weather_fs = _sample_s3_frame(models=("faiman", "sandia"))
    assert detect_available_combination(weather_fs) is ELECTRICAL_COMBINATIONS["F+S"]

    auto_res = calculate_electrical_series(weather_fs, build_preset_plate())
    assert auto_res.combination is ELECTRICAL_COMBINATIONS["F+S"]

    for noct_key in ("N", "F+N", "S+N", "F+S+N"):
        with pytest.raises(ElectricalValidationError, match="NOCT"):
            calculate_electrical_series(weather_fs, build_preset_plate(), combination=noct_key)


@pytest.mark.parametrize(
    ("mutator", "pattern"),
    [
        (lambda df: df.iloc[0:0], "empty"),
        (lambda df: df.reset_index(drop=True), "DatetimeIndex named 'Time'"),
        (lambda df: df.tz_localize(None), "timezone-aware"),
        (lambda df: df.drop(columns=["Poa_global"]), "Missing required S4 base columns"),
        (lambda df: df.drop(columns=["Year"]), "Missing required S4 base columns"),
        (lambda df: df.drop(columns=["TFeinman"]), "requires missing thermal columns"),
        (lambda df: df.assign(Year=2025), "does not match"),
        (lambda df: df.assign(Month=13), "out of range"),
        (lambda df: df.assign(Poa_global=-1.0), "Poa_global"),
        (lambda df: df.assign(TFeinman=-273.15), "TFeinman"),
        (lambda df: df.assign(Poa_global=np.nan), "Non-finite"),
        (lambda df: df.assign(TFeinman=True), "not boolean"),
    ],
)
def test_calculate_electrical_series_rejects_invalid_frames(
    mutator: Any,
    pattern: str,
) -> None:
    weather = _sample_s3_frame()
    bad_df = mutator(weather.copy())
    with pytest.raises(ElectricalValidationError, match=pattern):
        calculate_electrical_series(bad_df, build_preset_plate(), combination="F")


def test_calculate_electrical_series_rejects_invalid_plate_counts_and_types() -> None:
    weather = _sample_s3_frame(models=("faiman",))
    plate = build_preset_plate()
    with pytest.raises(ElectricalValidationError, match="1 or 2"):
        calculate_electrical_series(weather, [], combination="F")
    with pytest.raises(ElectricalValidationError, match="1 or 2"):
        calculate_electrical_series(weather, (plate, plate, plate), combination="F")
    with pytest.raises(ElectricalValidationError, match="Placa"):
        calculate_electrical_series(weather, ["not-a-plate"], combination="F")  # type: ignore[list-item]


def test_validate_electrical_frame_rejects_corrupted_outputs() -> None:
    weather = _sample_s3_frame(models=("faiman",))
    frame = calculate_electrical_series(
        weather, build_preset_plate(), combination="F"
    ).primary.frame

    wrong_order = frame.loc[:, list(reversed(frame.columns))]
    with pytest.raises(ElectricalValidationError, match="must equal"):
        validate_electrical_frame(wrong_order, "F")

    bad_gamma = frame.copy()
    bad_gamma["Gamma_F"] = 0.0
    with pytest.raises(ElectricalValidationError, match="Gamma_F"):
        validate_electrical_frame(bad_gamma, "F")

    bad_af = frame.copy()
    bad_af["AF"] = -1.0
    with pytest.raises(ElectricalValidationError, match="AF"):
        validate_electrical_frame(bad_af, "F")


def test_fit_failure_raises_electrical_calculation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    weather = _sample_s3_frame(models=("faiman",))

    def _boom(**kwargs: Any) -> Any:
        del kwargs
        raise RuntimeError("solver failed")

    monkeypatch.setattr(pvlib.ivtools.sdm, "fit_cec_sam", _boom)
    with pytest.raises(ElectricalCalculationError, match="CEC/SAM fit failed"):
        calculate_electrical_series(weather, build_preset_plate(), combination="F")


def test_mvp_fixture_smoke_and_annual_series_contract() -> None:
    raw = pd.read_csv(MVP_G_CSV, index_col=0, float_precision="round_trip")
    parsed_index = pd.to_datetime(raw.index, format="ISO8601")
    raw.index = pd.DatetimeIndex(parsed_index, name="Time")

    result = calculate_electrical_series(raw, build_preset_plate(), combination="F")
    frame = result.primary.frame
    assert len(frame) == 8760
    assert ("Time",) + tuple(frame.columns) == ANNUAL_CAPTURE_COLUMNS

    contract = dataframe_to_annual_series(frame.iloc[:24])
    assert isinstance(contract, AnnualSeries)
    assert len(contract.records) == 24
    assert contract.records[0].Pmax_F == 0.0
    assert contract.records[12].Pmax_F > 0.0


def test_electrical_module_import_boundaries_and_single_assembly_point() -> None:
    source = ELECTRICAL_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    imported_roots: set[str] = set()
    call_names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                call_names.append(node.func.attr)
            elif isinstance(node.func, ast.Name):
                call_names.append(node.func.id)

    assert imported_roots.isdisjoint({"dash", "plotly", "legacy", "CurvaIV", "fastapi"})
    assert ALL_ELECTRICAL_OUTPUT_COLUMNS.issuperset(
        {"AF", "AS", "ANOCT", "Pmax_F", "Pmax_S", "Pmax_NOCT"}
    )
    assert call_names.count("fit_cec_sam") == 1
    assert call_names.count("calcparams_desoto") == 1
    assert isinstance(
        calculate_electrical_series(_sample_s3_frame(), build_preset_plate()).primary,
        ModuleAnnualElectricalSeries,
    )
