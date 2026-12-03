"""Unit and contract tests for S5 extrema summary and curve conditions (F2-015)."""

import ast
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.contracts import Placa
from sunergy.electrical import (
    ELECTRICAL_COMBINATIONS,
    ElectricalCombinationKey,
    calculate_electrical_series,
)
from sunergy.plate import build_manual_plate, build_preset_plate
from sunergy.summary import (
    ALL_SUMMARY_OUTPUT_COLUMNS,
    CURVE_CONDITION_COLUMNS,
    EXTREMA_COLUMNS,
    EXTREMA_MODEL_ORDER,
    EXTREMA_SINGLE_FAIMAN_COLUMNS,
    LEGACY_CURVE_MODEL_ORDER,
    AnnualSummaryResult,
    ModuleSummary,
    SummaryValidationError,
    build_summary,
    filter_summary,
)
from sunergy.thermal import ThermalModelKey

ROOT = Path(__file__).resolve().parents[2]
SUMMARY_MODULE_PATH = ROOT / "backend/src/sunergy/summary.py"
MVP_PE_CSV = ROOT / "tests/fixtures/legacy/mvp/PE_2019_8760.csv"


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


def _multi_month_s3_frame() -> pd.DataFrame:
    june = pd.date_range("2024-06-21 10:00:00-06:00", periods=4, freq="60min", name="Time")
    dec = pd.date_range("2024-12-21 10:00:00-06:00", periods=4, freq="60min", name="Time")
    index = june.append(dec)
    index.name = "Time"
    poa = np.array([400.0, 900.0, 750.0, 0.0, 300.0, 650.0, 500.0, 0.0], dtype=np.float64)
    temp_air = np.array([24.0, 29.0, 34.0, 15.0, 12.0, 18.0, 21.0, 8.0], dtype=np.float64)
    return pd.DataFrame(
        {
            "Poa_global": poa,
            "Year": index.year.to_numpy(dtype=np.int64),
            "Month": index.month.to_numpy(dtype=np.int64),
            "TFeinman": temp_air + 0.03 * poa,
            "Tsandia": temp_air - 0.5 + 0.033 * poa,
            "NOCT": temp_air + 0.5 + 0.02875 * poa,
        },
        index=index,
    )


def _reference_legacy_extrema_and_curves(
    frame: pd.DataFrame,
    combo_key: ElectricalCombinationKey,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Independent reference matching legacy resume_df / resume_IV semantics."""
    lt = frame.replace(0, np.nan).dropna(how="any")
    col_map: dict[ThermalModelKey, tuple[str, str, str, str, str, str]] = {
        "faiman": ("Pmax_F", "Imax_F", "Vmax_F", "Isc0_F", "Voc_F", "T_Feinman"),
        "sandia": ("Pmax_S", "Imax_S", "Vmax_S", "Isc0_S", "Voc_S", "T_Sandia"),
        "noct": ("Pmax_NOCT", "Imax_NOCT", "Vmax_NOCT", "Isc0_NOCT", "Voc_NOCT", "T_NOCT"),
    }
    extrema_labels: dict[ThermalModelKey, list[str]] = {
        "faiman": [
            "Potencia _maxima F",
            "Potencia_minima F",
            "Corriente Maxima F",
            "Corriente Minima F",
            "Voltaje Maximo F",
            "Voltaje Minimo F",
            "Corriente maxima de Corto Circuito F",
            "Corriente minima de Corto Circuito F",
            "Voltaje maximo de Corto Circuito F",
            "Voltaje minimo de Corto Circuito F",
        ],
        "sandia": [
            "Potencia _maximaS",
            "Potencia_minima S",
            "Corriente Maxima S",
            "Corriente Minima S",
            "Voltaje Maximo S",
            "Voltaje Minimo S",
            "Corriente maxima de Corto Circuito S",
            "Corriente minima de Corto Circuito S",
            "Voltaje maximo de Corto Circuito S",
            "Voltaje minimo de Corto Circuito S",
        ],
        "noct": [
            "Potencia _maximaNOCT",
            "Potencia_minima NOCT",
            "Corriente Maxima NOCT",
            "Corriente Minima NOCT",
            "Voltaje Maximo NOCT",
            "Voltaje Minimo NOCT",
            "Corriente maxima de Corto Circuito NOCT",
            "Corriente minima de Corto Circuito NOCT",
            "Voltaje maximo de Corto Circuito NOCT",
            "Voltaje minimo de Corto Circuito NOCT",
        ],
    }

    spec = ELECTRICAL_COMBINATIONS[combo_key]
    extrema_blocks: list[pd.DataFrame] = []
    for model_key in EXTREMA_MODEL_ORDER:
        if model_key not in spec.models:
            continue
        p_col, i_col, v_col, isc_col, voc_col, t_col = col_map[model_key]
        p_max_id = lt[p_col].idxmax()
        p_min_id = lt[p_col].idxmin()
        i_max_id = lt[i_col].idxmax()
        i_min_id = lt[i_col].idxmin()
        v_max_id = lt[v_col].idxmax()
        v_min_id = lt[v_col].idxmin()
        isc_max_id = lt[isc_col].idxmax()
        isc_min_id = lt[isc_col].idxmin()
        voc_max_id = lt[voc_col].idxmax()
        voc_min_id = lt[voc_col].idxmin()
        voc_val_col = v_col if model_key == "faiman" else voc_col
        ids = [
            p_max_id,
            p_min_id,
            i_max_id,
            i_min_id,
            v_max_id,
            v_min_id,
            isc_max_id,
            isc_min_id,
            voc_max_id,
            voc_min_id,
        ]
        vals = [
            lt.loc[p_max_id, p_col],
            lt.loc[p_min_id, p_col],
            lt.loc[i_max_id, i_col],
            lt.loc[i_min_id, i_col],
            lt.loc[v_max_id, v_col],
            lt.loc[v_min_id, v_col],
            lt.loc[isc_max_id, isc_col],
            lt.loc[isc_min_id, isc_col],
            lt.loc[voc_max_id, voc_val_col],
            lt.loc[voc_min_id, voc_val_col],
        ]
        ops = [
            f"I={lt.loc[p_max_id, i_col]:.2f},V={lt.loc[p_max_id, v_col]:.2f}",
            f"I={lt.loc[p_min_id, i_col]:.2f},V={lt.loc[p_min_id, v_col]:.2f}",
            f"V={lt.loc[i_max_id, v_col]:.2f},P={lt.loc[i_max_id, p_col]:.2f}",
            f"V={lt.loc[i_min_id, v_col]:.2f},P={lt.loc[i_min_id, p_col]:.2f}",
            f"I={lt.loc[v_max_id, i_col]:.2f},P={lt.loc[v_max_id, p_col]:.2f}",
            f"I={lt.loc[v_min_id, i_col]:.2f},P={lt.loc[v_min_id, p_col]:.2f}",
            f"Voc={lt.loc[isc_max_id, voc_col]:.2f}",
            f"Voc={lt.loc[isc_min_id, voc_col]:.2f}",
            f"Isc={lt.loc[voc_max_id, isc_col]:.2f}",
            f"Isc={lt.loc[voc_min_id, isc_col]:.2f}",
        ]
        block = pd.DataFrame(
            {
                "Valores": vals,
                "Valores_operacionales": ops,
                "Temperaturas[C°]": [lt.loc[idx, t_col] for idx in ids],
                "Irradiancia_Efectiva": [lt.loc[idx, "Poa_global"] for idx in ids],
                "Fechas": ids,
            },
            index=extrema_labels[model_key],
        )
        extrema_blocks.append(block.round(2))

    extrema_df = pd.concat(extrema_blocks, axis=0).reset_index()
    extrema_df.columns = list(
        EXTREMA_SINGLE_FAIMAN_COLUMNS if combo_key == "F" else EXTREMA_COLUMNS
    )

    curve_blocks: list[pd.DataFrame] = []
    single = len(spec.models) == 1
    for model_key in LEGACY_CURVE_MODEL_ORDER[combo_key]:
        p_col, i_col, v_col, isc_col, voc_col, t_col = col_map[model_key]
        if single:
            cond_ids = [
                lt[p_col].idxmax(),
                lt[v_col].idxmax(),
                lt[i_col].idxmax(),
                lt[t_col].idxmax(),
                lt["Poa_global"].idxmax(),
            ]
            cond_labels = [
                "Potencia Maxima",
                "Temperatura minima" if model_key == "noct" else "Temperatura Minima",
                "Corriente maxima",
                "Temperatura maxima",
                "Irradiancia maxima",
            ]
        else:
            cond_ids = [lt[p_col].idxmax(), lt[v_col].idxmax(), lt[t_col].idxmax()]
            name = {"faiman": "Feinman", "sandia": "Sandia", "noct": "NOCT"}[model_key]
            mid = (
                "Temperatura minima Sandia "
                if (combo_key == "F+S" and model_key == "sandia")
                else f"Temperatura minima {name}"
            )
            cond_labels = [
                f"Potencia Maxima {name}",
                mid,
                f"Temperatura maxima {name}",
            ]
        curve_blocks.append(
            pd.DataFrame(
                {
                    "Geff": [lt.loc[idx, "Poa_global"] for idx in cond_ids],
                    "Tcell": [lt.loc[idx, t_col] for idx in cond_ids],
                    "Voc": [lt.loc[idx, voc_col] for idx in cond_ids],
                    "Isc": [lt.loc[idx, isc_col] for idx in cond_ids],
                    "Potencia": [lt.loc[idx, p_col] for idx in cond_ids],
                    "Vm": [lt.loc[idx, v_col] for idx in cond_ids],
                    "Im": [lt.loc[idx, i_col] for idx in cond_ids],
                },
                index=cond_labels,
            )
        )
    curve_df = pd.concat(curve_blocks, axis=0).reset_index()
    curve_df.columns = list(CURVE_CONDITION_COLUMNS)
    return extrema_df, curve_df


@pytest.mark.parametrize("combo_key", ["F", "S", "N", "F+S", "F+N", "S+N", "F+S+N"])
def test_all_seven_combinations_match_legacy_structure_labels_and_b07_safe(
    combo_key: ElectricalCombinationKey,
) -> None:
    s3 = _multi_month_s3_frame()
    s4 = calculate_electrical_series(s3, build_preset_plate(), combination=combo_key)
    summary = build_summary(s4)

    expected_extrema, expected_curve = _reference_legacy_extrema_and_curves(
        s4.primary.frame, combo_key
    )
    pd.testing.assert_frame_equal(summary.extrema_primary, expected_extrema, check_exact=True)
    pd.testing.assert_frame_equal(summary.resume, expected_curve, check_exact=True)
    assert summary.secondary is None
    assert summary.extrema_secondary is None
    assert summary.resume2 is None

    expected_extrema_rows = 10 * len(ELECTRICAL_COMBINATIONS[combo_key].models)
    expected_curve_rows = (
        5
        if len(ELECTRICAL_COMBINATIONS[combo_key].models) == 1
        else 3 * len(ELECTRICAL_COMBINATIONS[combo_key].models)
    )
    assert len(summary.extrema_primary) == expected_extrema_rows
    assert len(summary.resume) == expected_curve_rows


def test_built_once_and_filtered_by_active_model_without_recomputation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s3 = _multi_month_s3_frame()
    s4 = calculate_electrical_series(s3, build_preset_plate(), combination="F+S+N")
    master = build_summary(s4)

    def _forbid_recompute(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Filtering must not recompute extrema or curve conditions")

    monkeypatch.setattr("sunergy.summary._build_model_extrema", _forbid_recompute)
    monkeypatch.setattr("sunergy.summary._build_model_curve_conditions", _forbid_recompute)
    monkeypatch.setattr(np, "argmax", _forbid_recompute)
    monkeypatch.setattr(np, "argmin", _forbid_recompute)

    for combo_key in ("F", "S", "N", "F+S", "F+N", "S+N", "F+S+N"):
        filtered = master.filter(combo_key)
        direct_s4 = s4.filter(combo_key)
        expected_extrema, expected_curve = _reference_legacy_extrema_and_curves(
            direct_s4.primary.frame, combo_key
        )
        pd.testing.assert_frame_equal(filtered.extrema_primary, expected_extrema, check_exact=True)
        pd.testing.assert_frame_equal(filtered.resume, expected_curve, check_exact=True)
        assert filtered.assembled_combination == ELECTRICAL_COMBINATIONS["F+S+N"]
        assert filtered.active_combination == ELECTRICAL_COMBINATIONS[combo_key]

    # Switching from one filtered subset to another stays pure projection over master table.
    only_f = filter_summary(master, "F")
    switched_to_s = only_f.filter("S")
    assert switched_to_s.active_combination == ELECTRICAL_COMBINATIONS["S"]
    assert list(switched_to_s.extrema_primary["Parametros Electricos"])[0] == "Potencia _maximaS"


def test_two_modules_resume_and_resume2_isolated_and_filterable() -> None:
    s3 = _multi_month_s3_frame()
    plate1 = build_preset_plate()
    plate2 = _second_module_plate()
    s4 = calculate_electrical_series(s3, (plate1, plate2), combination="F+S+N")

    summary = build_summary(s4)
    assert summary.module_count == 2
    assert summary.primary.module_slot == 1
    assert summary.primary.legacy_prefix == "PE"
    assert summary.primary.placa == plate1
    assert summary.secondary is not None
    assert summary.secondary.module_slot == 2
    assert summary.secondary.legacy_prefix == "PE2"
    assert summary.secondary.placa == plate2
    assert summary.extrema_secondary is not None
    assert summary.resume2 is not None

    # Module 2 uses its own S4 frame (no legacy B-02 mixup with module 1).
    assert summary.extrema_secondary["Valores"].iloc[0] > summary.extrema_primary["Valores"].iloc[0]
    assert summary.resume2["Potencia"].iloc[0] > summary.resume["Potencia"].iloc[0]

    filtered = summary.filter("F+S")
    assert filtered.module_count == 2
    assert filtered.secondary is not None
    assert filtered.extrema_secondary is not None
    assert filtered.resume2 is not None
    exp_d2, exp_r2 = _reference_legacy_extrema_and_curves(
        s4.secondary.frame,  # type: ignore[union-attr]
        "F+S",
    )
    pd.testing.assert_frame_equal(filtered.extrema_secondary, exp_d2, check_exact=True)
    pd.testing.assert_frame_equal(filtered.resume2, exp_r2, check_exact=True)

    # Also accepts direct 2-DataFrame sequence.
    from_frames = build_summary([s4.primary.frame, s4.secondary.frame], combination="F")  # type: ignore[union-attr]
    assert from_frames.module_count == 2
    assert from_frames.resume2 is not None
    assert len(from_frames.resume) == 5
    assert len(from_frames.resume2) == 5


def test_no_input_mutation_and_s5_feedback_rejected() -> None:
    s3 = _sample_s3_frame()
    s4 = calculate_electrical_series(s3, build_preset_plate(), combination="F")
    snapshot = s4.primary.frame.copy(deep=True)

    summary = build_summary(s4)
    pd.testing.assert_frame_equal(s4.primary.frame, snapshot, check_exact=True)

    # Mutating returned DataFrames must not affect subsequent reads on ModuleSummary.
    ext = summary.extrema_primary
    ext.loc[0, "Valores"] = -999.0
    assert summary.extrema_primary.loc[0, "Valores"] != -999.0

    # Feeding S5 outputs back into S5 must fail explicitly.
    with pytest.raises(SummaryValidationError, match="feedback prohibited"):
        build_summary(summary.extrema_primary)
    with pytest.raises(SummaryValidationError, match="feedback prohibited"):
        build_summary(summary.resume)

    tainted = s4.primary.frame.copy()
    tainted["Geff"] = 1000.0
    with pytest.raises(SummaryValidationError, match="feedback prohibited"):
        build_summary(tainted)

    # Feeding raw S3 weather/thermal frame (lacking S4 columns) must fail explicitly.
    with pytest.raises(SummaryValidationError, match="S4"):
        build_summary(s3)


def test_edge_cases_ties_single_row_months_zeros_and_missing_models() -> None:
    s3 = _multi_month_s3_frame()
    s4 = calculate_electrical_series(s3, build_preset_plate(), combination="F")

    # Month filtering restricts extrema to selected month without mutating input.
    dec_summary = build_summary(s4, months=[12])
    assert dec_summary.primary.row_count_used == 3
    assert all(ts.month == 12 for ts in dec_summary.extrema_primary["Fechas"])

    # Nighttime zeros are dropped by default (min power > 0); drop_zeros=False keeps zeros.
    assert dec_summary.extrema_primary["Valores"].iloc[1] > 0.0
    with_zeros = build_summary(s4, months=[12], drop_zeros=False)
    assert with_zeros.primary.row_count_used == 4
    assert with_zeros.extrema_primary["Valores"].iloc[1] == 0.0

    # Ties pick the first occurrence in chronological order (matching idxmax/idxmin).
    tied_frame = s4.primary.frame.iloc[[0, 1, 2, 2]].copy(deep=True)
    tied_frame.index = pd.date_range(
        "2024-06-21 10:00:00-06:00", periods=4, freq="60min", name="Time"
    )
    tied_frame.iloc[0] = tied_frame.iloc[1]  # rows 0 & 1 tie at max; rows 2 & 3 tie at min
    tied_frame.loc[:, "Year"] = tied_frame.index.year.to_numpy(dtype=np.int64)
    tied_frame.loc[:, "Month"] = tied_frame.index.month.to_numpy(dtype=np.int64)
    tied_summary = build_summary(tied_frame)
    assert tied_summary.extrema_primary["Fechas"].iloc[0] == tied_frame.index[0]
    assert tied_summary.extrema_primary["Fechas"].iloc[1] == tied_frame.index[2]
    assert tied_summary.primary.curve_condition_rows[0].timestamp == tied_frame.index[0]

    # Single valid non-zero row works cleanly (all max/min point to that row).
    one_row_summary = build_summary(s4.primary.frame.iloc[[0]])
    assert one_row_summary.primary.row_count_used == 1
    assert len(one_row_summary.extrema_primary) == 10
    assert len(one_row_summary.resume) == 5

    # Filtering to a model absent from assembled_combination fails explicitly.
    with pytest.raises(SummaryValidationError, match="missing assembled models"):
        one_row_summary.filter("S")


@pytest.mark.parametrize(
    ("kwargs", "pattern"),
    [
        ({"months": []}, "months cannot be empty"),
        ({"months": [0]}, "out of range"),
        ({"months": [13]}, "out of range"),
        ({"months": [True]}, "int"),
        ({"months": [7]}, "No valid non-zero rows"),
        ({"drop_zeros": "yes"}, "bool"),
    ],
)
def test_invalid_filter_arguments_raise_summary_validation_error(
    kwargs: dict[str, Any],
    pattern: str,
) -> None:
    s4 = calculate_electrical_series(_sample_s3_frame(models=("faiman",)), build_preset_plate())
    with pytest.raises(SummaryValidationError, match=pattern):
        build_summary(s4, **kwargs)


def test_rejects_invalid_module_counts_and_mismatched_combinations() -> None:
    s3 = _sample_s3_frame(models=("faiman", "sandia"))
    s4_f = calculate_electrical_series(s3, build_preset_plate(), combination="F")
    s4_s = calculate_electrical_series(s3, _second_module_plate(), combination="S")

    with pytest.raises(SummaryValidationError, match="1 or 2"):
        build_summary([])
    with pytest.raises(SummaryValidationError, match="1 or 2"):
        build_summary([s4_f.primary, s4_f.primary, s4_f.primary])
    with pytest.raises(SummaryValidationError, match="share the same S4 combination"):
        build_summary([s4_f.primary, s4_s.primary])
    with pytest.raises(SummaryValidationError, match="does not match"):
        build_summary([s4_f.primary.frame, s4_s.primary.frame])
    with pytest.raises(SummaryValidationError, match="No valid non-zero rows"):
        all_zero = s3.copy()
        all_zero["Poa_global"] = 0.0
        build_summary(calculate_electrical_series(all_zero, build_preset_plate(), combination="F"))


def test_mvp_fixture_summary_smoke_and_legacy_b04_b05() -> None:
    raw = pd.read_csv(MVP_PE_CSV, index_col=0, float_precision="round_trip")
    parsed_index = pd.to_datetime(raw.index, format="ISO8601")
    raw.index = pd.DatetimeIndex(parsed_index, name="Time")

    summary = build_summary(raw)
    assert summary.primary.row_count_used == 4407
    assert tuple(summary.extrema_primary.columns) == EXTREMA_SINGLE_FAIMAN_COLUMNS
    assert tuple(summary.resume.columns) == CURVE_CONDITION_COLUMNS

    expected_extrema, expected_curve = _reference_legacy_extrema_and_curves(raw, "F")
    pd.testing.assert_frame_equal(summary.extrema_primary, expected_extrema, check_exact=True)
    pd.testing.assert_frame_equal(summary.resume, expected_curve, check_exact=True)

    # Verify B-04 (Voc rows report Vmax_F) and B-05 (Vmax condition labeled "Temperatura Minima").
    voc_max_row = summary.extrema_primary.iloc[8]
    assert voc_max_row["Parametros Electricos"] == "Voltaje maximo de Corto Circuito F"
    assert voc_max_row["Valores"] == round(float(raw.loc[voc_max_row["Fechas"], "Vmax_F"]), 2)
    assert summary.resume["Condiciones"].iloc[1] == "Temperatura Minima"


def test_summary_module_import_boundaries_and_single_kernel() -> None:
    source = SUMMARY_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    imported_roots: set[str] = set()
    func_names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])
        elif isinstance(node, ast.FunctionDef):
            func_names.append(node.name)

    assert imported_roots.isdisjoint({"dash", "plotly", "legacy", "CurvaIV", "fastapi"})
    assert ALL_SUMMARY_OUTPUT_COLUMNS.issuperset(
        {"Parametros Electricos", "Valor_Operacional", "Valores_operacionales", "Condiciones"}
    )
    assert func_names.count("_build_model_extrema") == 1
    assert func_names.count("_build_model_curve_conditions") == 1
    assert isinstance(
        build_summary(
            calculate_electrical_series(_sample_s3_frame(), build_preset_plate())
        ).primary,
        ModuleSummary,
    )
    assert isinstance(
        build_summary(calculate_electrical_series(_sample_s3_frame(), build_preset_plate())),
        AnnualSummaryResult,
    )
