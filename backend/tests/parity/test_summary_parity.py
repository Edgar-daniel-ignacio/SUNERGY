"""S5 extrema (resume_df) and I-V condition (resume_IV) parity tests (F2-016).

Compares the full S0 -> S1 -> S2 -> S3 -> S4 -> S5 output generated strictly by the modern
backend (``build_preset_bundle`` -> ``validate_tmy_weather`` -> ``calculate_poa`` ->
``calculate_thermal_series`` -> ``calculate_electrical_series(..., combination="F")`` ->
``build_summary(..., combination="F", months=range(1, 13), drop_zeros=True)``) against the
frozen legacy S5 capture in ``tests/fixtures/legacy/s5/`` (``resume_df.csv``, ``resume_IV.csv``,
and ``meta.json``), plus exact 0/0 parity of isolated S5 over ``PE_2019_8760.csv``.

Denominator (100% of captured S5 outputs; 0 rows and 0 fields omitted):
- ``resume_df.csv``: 10 rows x 6 columns = 60 fields (30 string/timestamp fields:
  ``Parametros Electricos``, ``Valor_Operacional``, ``Fechas``; 30 numeric fields:
  ``Valores``, ``Temperaturas[C°]``, ``Irradiancia_Efectiva``).
- ``resume_IV.csv``: 5 rows x 8 columns = 40 fields (5 label fields in ``Condiciones``;
  35 float64 numeric fields across ``Geff``, ``Tcell``, ``Voc``, ``Isc``, ``Potencia``,
  ``Vm``, ``Im``).
- Total S5 parity denominator: 15 rows, 100 fields compared (0 omitted).

Tolerance provenance (``docs/tolerancias.md`` §S5):
- ``resume_df.csv``: ``atol=0.0, rtol=0.0`` across all 60 fields (rounded to 2 decimals;
  all values sit far from ``.xx5`` boundaries and match at 0.0).
- ``resume_IV.csv``:
  - ``Condiciones``: exact string and row-order equality (including B-05 ``Temperatura Minima``).
  - ``Geff``: ``atol=0.0, rtol=1e-13`` W/m2 (worst measured on S0->S5: row 3 ``Temperatura maxima``,
    ``abs=1.1368683772161603e-13`` W/m2, ``rel=1.159127758640222e-16`` from legacy ``g_`` CSV
    read without ``round_trip`` + CI S2 POA ULP margin).
  - ``Tcell``: ``atol=1e-12, rtol=1e-12`` degC (approved Faiman thermal manifest tolerance;
    worst measured ``0.0``).
  - ``Voc``, ``Isc``, ``Potencia``, ``Vm``, ``Im``: ``atol=0.0, rtol=1e-13`` (derived S4 ``PE_``
    tolerance for CI S2 POA ULP propagation; worst measured ``0.0`` on macOS arm64).
"""

import math
import socket
from pathlib import Path
from typing import Any, Final, NamedTuple

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.electrical import calculate_electrical_series
from sunergy.plate import build_preset_bundle
from sunergy.poa import calculate_poa
from sunergy.regression import (
    CaptureManifest,
    ComparisonOutput,
    ComparisonResult,
    QuantitySeries,
    QuantityTolerance,
    compare_outputs,
    verify_capture_artifacts,
)
from sunergy.summary import (
    CURVE_CONDITION_COLUMNS,
    EXTREMA_SINGLE_FAIMAN_COLUMNS,
    AnnualSummaryResult,
    build_summary,
)
from sunergy.thermal import FaimanParameters, calculate_thermal_series
from sunergy.weather import validate_tmy_weather

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
TMY_RAW_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/tmy/raw"
TMY_RAW_CSV: Final[Path] = TMY_RAW_DIR / "tmy.csv"
TMY_META_JSON: Final[Path] = TMY_RAW_DIR / "meta.json"
MVP_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/mvp"
MVP_PE_CSV: Final[Path] = MVP_DIR / "PE_2019_8760.csv"
MVP_META_JSON: Final[Path] = MVP_DIR / "meta.json"
S5_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/s5"
S5_RESUME_DF_CSV: Final[Path] = S5_DIR / "resume_df.csv"
S5_RESUME_IV_CSV: Final[Path] = S5_DIR / "resume_IV.csv"
S5_META_JSON: Final[Path] = S5_DIR / "meta.json"
THERMAL_MANIFEST_JSON: Final[Path] = ROOT / "tests/fixtures/legacy/thermal/captured/manifest.json"

MVP_LATITUDE_DEG: Final[float] = 18.84045
MVP_LONGITUDE_DEG: Final[float] = -99.23625
MVP_TILT_DEG: Final[float] = 18.84045
MVP_AZIMUTH_DEG: Final[float] = 180.0
MVP_FILTERED_ROWS: Final[int] = 4407

RESUME_DF_EXPECTED_ROWS: Final[int] = 10
RESUME_DF_EXPECTED_COLUMNS: Final[tuple[str, ...]] = EXTREMA_SINGLE_FAIMAN_COLUMNS
RESUME_DF_STRING_COLUMNS: Final[tuple[str, ...]] = (
    "Parametros Electricos",
    "Valor_Operacional",
    "Fechas",
)
RESUME_DF_NUMERIC_COLUMNS: Final[tuple[str, ...]] = (
    "Valores",
    "Temperaturas[C°]",
    "Irradiancia_Efectiva",
)
RESUME_DF_UNITS: Final[dict[str, str]] = {
    "Valores": "native",
    "Temperaturas[C°]": "degC",
    "Irradiancia_Efectiva": "W/m2",
}
RESUME_DF_EXPECTED_LABELS: Final[tuple[str, ...]] = (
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
)

RESUME_IV_EXPECTED_ROWS: Final[int] = 5
RESUME_IV_EXPECTED_COLUMNS: Final[tuple[str, ...]] = CURVE_CONDITION_COLUMNS
RESUME_IV_STRING_COLUMNS: Final[tuple[str, ...]] = ("Condiciones",)
RESUME_IV_NUMERIC_COLUMNS: Final[tuple[str, ...]] = (
    "Geff",
    "Tcell",
    "Voc",
    "Isc",
    "Potencia",
    "Vm",
    "Im",
)
RESUME_IV_UNITS: Final[dict[str, str]] = {
    "Geff": "W/m2",
    "Tcell": "degC",
    "Voc": "V",
    "Isc": "A",
    "Potencia": "W",
    "Vm": "V",
    "Im": "A",
}
RESUME_IV_EXPECTED_LABELS: Final[tuple[str, ...]] = (
    "Potencia Maxima",
    "Temperatura Minima",
    "Corriente maxima",
    "Temperatura maxima",
    "Irradiancia maxima",
)

S5_POA_RTOL: Final[float] = 1e-13
S5_ELEC_RTOL: Final[float] = 1e-13
FAIMAN_ATOL_DEGC: Final[float] = 1e-12
FAIMAN_RTOL: Final[float] = 1e-12


class SummaryDeviationReport(NamedTuple):
    table: str
    column: str
    unit: str
    atol: float
    rtol: float
    max_abs_dev: float
    max_rel_dev: float
    worst_row: int
    worst_label: str
    cand_at_worst: float
    ref_at_worst: float
    mismatch_count: int
    non_finite_count: int
    passed: bool


def _load_approved_faiman_tolerance() -> QuantityTolerance:
    manifest = CaptureManifest.model_validate_json(THERMAL_MANIFEST_JSON.read_bytes())
    verify_capture_artifacts(ROOT, manifest)
    tol = manifest.tolerances["temperature"]
    assert tol.unit == "degC"
    assert tol.absolute == FAIMAN_ATOL_DEGC
    assert tol.relative == FAIMAN_RTOL
    return tol


def _load_legacy_s5_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    resume_df = pd.read_csv(S5_RESUME_DF_CSV, float_precision="round_trip")
    resume_iv = pd.read_csv(S5_RESUME_IV_CSV, float_precision="round_trip")
    return resume_df, resume_iv


def _build_resume_df_tolerances(*, exact: bool = True) -> dict[str, QuantityTolerance]:
    assert exact
    return {
        col: QuantityTolerance(
            unit=RESUME_DF_UNITS[col],
            absolute=0.0,
            relative=0.0,
            rationale="Exact 2-decimal rounded equality matching legacy resume_df.round(2)",
        )
        for col in RESUME_DF_NUMERIC_COLUMNS
    }


def _build_resume_iv_tolerances(
    faiman_tol: QuantityTolerance,
    *,
    exact: bool = False,
) -> dict[str, QuantityTolerance]:
    if exact:
        return {
            col: QuantityTolerance(
                unit=RESUME_IV_UNITS[col],
                absolute=0.0,
                relative=0.0,
                rationale="Exact IEEE-754 float64 equality from frozen PE_2019_8760.csv",
            )
            for col in RESUME_IV_NUMERIC_COLUMNS
        }
    tolerances: dict[str, QuantityTolerance] = {
        "Geff": QuantityTolerance(
            unit=RESUME_IV_UNITS["Geff"],
            absolute=0.0,
            relative=S5_POA_RTOL,
            rationale=(
                "Derived S5 Geff tolerance (docs/tolerancias.md §S5): worst measured on S0->S5 "
                "is 1.1591e-16 relative (1.1369e-13 W/m2 at Temperatura maxima) from legacy g_ "
                "CSV read without round_trip + CI S2 POA ULP margin; rtol=1e-13, atol=0.0"
            ),
        ),
        "Tcell": faiman_tol,
    }
    for col in ("Voc", "Isc", "Potencia", "Vm", "Im"):
        tolerances[col] = QuantityTolerance(
            unit=RESUME_IV_UNITS[col],
            absolute=0.0,
            relative=S5_ELEC_RTOL,
            rationale=(
                "Derived S5 electrical tolerance (docs/tolerancias.md §S5): reuses S4 PE_ "
                "rtol=1e-13, atol=0.0 for CI S2 POA ULP propagation; worst measured 0.0 on macOS"
            ),
        )
    return {col: tolerances[col] for col in RESUME_IV_NUMERIC_COLUMNS}


def _compute_modern_s5() -> tuple[pd.DataFrame, AnnualSummaryResult]:
    """Run full S0 -> S1 -> S2 -> S3 -> S4 -> S5 from frozen raw TMY using modern code."""
    preset = build_preset_bundle()
    assert preset.faiman.to_parameters() == FaimanParameters(25.0, 6.84)

    weather = validate_tmy_weather(TMY_RAW_CSV)
    poa = calculate_poa(
        weather,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=MVP_TILT_DEG,
        azimuth=MVP_AZIMUTH_DEG,
    )
    g_frame = calculate_thermal_series(poa, preset.faiman.to_parameters())
    pe_result = calculate_electrical_series(g_frame, preset.placa, combination="F")
    summary = build_summary(
        pe_result,
        combination="F",
        months=tuple(range(1, 13)),
        drop_zeros=True,
    )
    return pe_result.primary.frame, summary


def _compute_isolated_s5_from_pe() -> AnnualSummaryResult:
    """Run modern S5 directly on frozen PE_2019_8760.csv (round-trip IEEE-754 float64)."""
    pe_frame = pd.read_csv(MVP_PE_CSV, index_col=0, float_precision="round_trip")
    parsed_index = pd.to_datetime(pe_frame.index, format="ISO8601")
    pe_frame.index = pd.DatetimeIndex(parsed_index, name="Time")
    return build_summary(
        pe_frame,
        combination="F",
        months=tuple(range(1, 13)),
        drop_zeros=True,
    )


def _evaluate_numeric_columns(
    *,
    table_name: str,
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    columns: tuple[str, ...],
    label_column: str,
    tolerances: dict[str, QuantityTolerance],
) -> tuple[ComparisonResult, list[SummaryDeviationReport]]:
    row_ids = [f"row{idx}:{lbl}" for idx, lbl in enumerate(reference[label_column].astype(str))]
    cand_ids = [f"row{idx}:{lbl}" for idx, lbl in enumerate(candidate[label_column].astype(str))]

    ref_output = ComparisonOutput(
        identifiers=row_ids,
        quantities={
            col: QuantitySeries(
                unit=tolerances[col].unit,
                values=reference[col].astype(float).tolist(),
            )
            for col in columns
        },
    )
    cand_output = ComparisonOutput(
        identifiers=cand_ids,
        quantities={
            col: QuantitySeries(
                unit=tolerances[col].unit,
                values=candidate[col].astype(float).tolist(),
            )
            for col in columns
        },
    )
    comparison = compare_outputs(ref_output, cand_output, tolerances)

    reports: list[SummaryDeviationReport] = []
    for col in columns:
        tol = tolerances[col]
        ref_arr = reference[col].to_numpy(dtype=np.float64)
        cand_arr = candidate[col].to_numpy(dtype=np.float64)
        non_finite_mask = ~(np.isfinite(ref_arr) & np.isfinite(cand_arr))
        non_finite_count = int(non_finite_mask.sum())
        if non_finite_count > 0:
            worst_row = int(np.flatnonzero(non_finite_mask)[0])
            reports.append(
                SummaryDeviationReport(
                    table=table_name,
                    column=col,
                    unit=tol.unit,
                    atol=tol.absolute,
                    rtol=tol.relative,
                    max_abs_dev=float("nan"),
                    max_rel_dev=float("nan"),
                    worst_row=worst_row,
                    worst_label=str(reference[label_column].iloc[worst_row]),
                    cand_at_worst=float(cand_arr[worst_row]),
                    ref_at_worst=float(ref_arr[worst_row]),
                    mismatch_count=non_finite_count,
                    non_finite_count=non_finite_count,
                    passed=False,
                )
            )
            continue

        abs_diff = np.abs(cand_arr - ref_arr)
        limits = tol.absolute + tol.relative * np.abs(ref_arr)
        exceeds = abs_diff > limits
        worst_row = int(np.argmax(abs_diff))
        ref_val = float(ref_arr[worst_row])
        max_abs = float(abs_diff[worst_row])
        max_rel = max_abs / abs(ref_val) if ref_val != 0.0 else 0.0
        mismatch_count = int(exceeds.sum())
        reports.append(
            SummaryDeviationReport(
                table=table_name,
                column=col,
                unit=tol.unit,
                atol=tol.absolute,
                rtol=tol.relative,
                max_abs_dev=max_abs,
                max_rel_dev=max_rel,
                worst_row=worst_row,
                worst_label=str(reference[label_column].iloc[worst_row]),
                cand_at_worst=float(cand_arr[worst_row]),
                ref_at_worst=ref_val,
                mismatch_count=mismatch_count,
                non_finite_count=0,
                passed=mismatch_count == 0,
            )
        )
    return comparison, reports


def _compare_resume_df(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
) -> tuple[list[str], ComparisonResult | None, list[SummaryDeviationReport]]:
    problems: list[str] = []
    if len(candidate) != len(reference) or len(reference) != RESUME_DF_EXPECTED_ROWS:
        problems.append(
            f"resume_df row count mismatch: cand={len(candidate)}, ref={len(reference)}"
        )
    if tuple(candidate.columns) != tuple(reference.columns):
        problems.append(
            f"resume_df columns mismatch: cand={tuple(candidate.columns)!r} != "
            f"ref={tuple(reference.columns)!r}"
        )
    if tuple(reference.columns) != RESUME_DF_EXPECTED_COLUMNS:
        problems.append(f"resume_df reference columns unexpected: {tuple(reference.columns)!r}")
    if problems:
        return problems, None, []

    cand_str = candidate.copy()
    cand_str["Fechas"] = cand_str["Fechas"].astype(str)
    for col in RESUME_DF_STRING_COLUMNS:
        ref_vals = [str(v) for v in reference[col].tolist()]
        cand_vals = [str(v) for v in cand_str[col].tolist()]
        for idx, (exp, act) in enumerate(zip(ref_vals, cand_vals, strict=True)):
            if exp != act:
                problems.append(f"resume_df.{col}[{idx}]: {act!r} != reference {exp!r}")

    if problems:
        return problems, None, []

    tolerances = _build_resume_df_tolerances(exact=True)
    comparison, reports = _evaluate_numeric_columns(
        table_name="resume_df",
        reference=reference,
        candidate=candidate,
        columns=RESUME_DF_NUMERIC_COLUMNS,
        label_column="Parametros Electricos",
        tolerances=tolerances,
    )
    problems.extend(comparison.problems)
    return problems, comparison, reports


def _compare_resume_iv(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    tolerances: dict[str, QuantityTolerance],
) -> tuple[list[str], ComparisonResult | None, list[SummaryDeviationReport]]:
    problems: list[str] = []
    if len(candidate) != len(reference) or len(reference) != RESUME_IV_EXPECTED_ROWS:
        problems.append(
            f"resume_IV row count mismatch: cand={len(candidate)}, ref={len(reference)}"
        )
    if tuple(candidate.columns) != tuple(reference.columns):
        problems.append(
            f"resume_IV columns mismatch: cand={tuple(candidate.columns)!r} != "
            f"ref={tuple(reference.columns)!r}"
        )
    if tuple(reference.columns) != RESUME_IV_EXPECTED_COLUMNS:
        problems.append(f"resume_IV reference columns unexpected: {tuple(reference.columns)!r}")
    if problems:
        return problems, None, []

    ref_labels = [str(v) for v in reference["Condiciones"].tolist()]
    cand_labels = [str(v) for v in candidate["Condiciones"].tolist()]
    for idx, (exp, act) in enumerate(zip(ref_labels, cand_labels, strict=True)):
        if exp != act:
            problems.append(f"resume_IV.Condiciones[{idx}]: {act!r} != reference {exp!r}")
    if problems:
        return problems, None, []

    comparison, reports = _evaluate_numeric_columns(
        table_name="resume_IV",
        reference=reference,
        candidate=candidate,
        columns=RESUME_IV_NUMERIC_COLUMNS,
        label_column="Condiciones",
        tolerances=tolerances,
    )
    problems.extend(comparison.problems)
    return problems, comparison, reports


def test_summary_parity_against_s5_capture(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify full S0->S5 and isolated S4->S5 parity against tests/fixtures/legacy/s5/."""

    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline S5 parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    tmy_manifest = CaptureManifest.model_validate_json(TMY_META_JSON.read_bytes())
    mvp_manifest = CaptureManifest.model_validate_json(MVP_META_JSON.read_bytes())
    s5_manifest = CaptureManifest.model_validate_json(S5_META_JSON.read_bytes())
    verify_capture_artifacts(ROOT, tmy_manifest)
    verify_capture_artifacts(ROOT, mvp_manifest)
    verify_capture_artifacts(ROOT, s5_manifest)
    faiman_tol = _load_approved_faiman_tolerance()

    assert s5_manifest.model_solver_grid["filtered_rows"] == MVP_FILTERED_ROWS
    assert s5_manifest.model_solver_grid["output_shapes"] == {
        "resume_df.csv": {
            "rows": RESUME_DF_EXPECTED_ROWS,
            "columns": list(RESUME_DF_EXPECTED_COLUMNS),
        },
        "resume_IV.csv": {
            "rows": RESUME_IV_EXPECTED_ROWS,
            "columns": list(RESUME_IV_EXPECTED_COLUMNS),
        },
    }

    ref_df, ref_iv = _load_legacy_s5_tables()
    pe_frame, modern_summary = _compute_modern_s5()
    assert modern_summary.primary.row_count_used == MVP_FILTERED_ROWS
    assert modern_summary.secondary is None

    cand_df = modern_summary.extrema_primary
    cand_iv = modern_summary.resume

    # Explicit denominator checks: 100% of rows and fields in both captured CSVs (0 omitted).
    assert list(cand_df["Parametros Electricos"]) == list(RESUME_DF_EXPECTED_LABELS)
    assert list(cand_iv["Condiciones"]) == list(RESUME_IV_EXPECTED_LABELS)
    df_cells = len(ref_df) * len(ref_df.columns)
    iv_cells = len(ref_iv) * len(ref_iv.columns)
    assert df_cells == 60
    assert iv_cells == 40

    # Verify legacy B-04 and B-05 semantics are faithfully reproduced, not "corrected".
    voc_max_row = cand_df.iloc[8]
    voc_min_row = cand_df.iloc[9]
    assert voc_max_row["Parametros Electricos"] == "Voltaje maximo de Corto Circuito F"
    assert voc_min_row["Parametros Electricos"] == "Voltaje minimo de Corto Circuito F"
    assert voc_max_row["Valores"] == round(float(pe_frame.loc[voc_max_row["Fechas"], "Vmax_F"]), 2)
    assert voc_min_row["Valores"] == round(float(pe_frame.loc[voc_min_row["Fechas"], "Vmax_F"]), 2)
    assert cand_iv["Condiciones"].iloc[1] == "Temperatura Minima"
    assert modern_summary.primary.curve_condition_rows[1].condition_kind == "vmax"

    df_problems, df_comp, df_reports = _compare_resume_df(ref_df, cand_df)
    iv_tolerances = _build_resume_iv_tolerances(faiman_tol, exact=False)
    iv_problems, iv_comp, iv_reports = _compare_resume_iv(ref_iv, cand_iv, iv_tolerances)

    print(
        f"\nDenominador S5 (F2-016): resume_df.csv = {len(cand_df)}/{len(ref_df)} filas x "
        f"{len(cand_df.columns)}/{len(ref_df.columns)} columnas ({df_cells}/{df_cells} campos; "
        f"0 omitidos) | resume_IV.csv = {len(cand_iv)}/{len(ref_iv)} filas x "
        f"{len(cand_iv.columns)}/{len(ref_iv.columns)} columnas ({iv_cells}/{iv_cells} campos; "
        f"0 omitidos) | Total = {len(ref_df) + len(ref_iv)} filas, {df_cells + iv_cells} campos"
    )
    for rep in [*df_reports, *iv_reports]:
        status = "PASS" if rep.passed else "FAIL"
        print(
            f"  - [{rep.table}] {rep.column:20s} [{rep.unit:6s}] {status} | "
            f"atol={rep.atol:g} rtol={rep.rtol:g} | "
            f"max_abs={rep.max_abs_dev:.17g} max_rel={rep.max_rel_dev:.17g} "
            f"worst_row={rep.worst_row} ({rep.worst_label}) mismatches={rep.mismatch_count}"
        )

    assert not df_problems and df_comp is not None and df_comp.passed, df_problems
    assert df_comp.tolerated_deviations == []
    assert not iv_problems and iv_comp is not None and iv_comp.passed, iv_problems
    assert all(rep.passed for rep in [*df_reports, *iv_reports])

    # Isolated S5 over frozen PE_2019_8760.csv (round-trip) must match at exact 0/0 everywhere.
    iso_summary = _compute_isolated_s5_from_pe()
    assert iso_summary.primary.row_count_used == MVP_FILTERED_ROWS
    iso_df_problems, iso_df_comp, _ = _compare_resume_df(ref_df, iso_summary.extrema_primary)
    iso_iv_problems, iso_iv_comp, _ = _compare_resume_iv(
        ref_iv,
        iso_summary.resume,
        _build_resume_iv_tolerances(faiman_tol, exact=True),
    )
    assert not iso_df_problems and iso_df_comp is not None and iso_df_comp.passed
    assert iso_df_comp.tolerated_deviations == []
    assert not iso_iv_problems and iso_iv_comp is not None and iso_iv_comp.passed
    assert iso_iv_comp.tolerated_deviations == []


def test_summary_parity_comparator_rejects_excess_order_and_label_drift() -> None:
    """Prove parity fails if numeric drift exceeds tolerance or order/labels are altered."""
    ref_df, ref_iv = _load_legacy_s5_tables()
    _, modern_summary = _compute_modern_s5()
    faiman_tol = _load_approved_faiman_tolerance()
    iv_tolerances = _build_resume_iv_tolerances(faiman_tol, exact=False)

    base_df = modern_summary.extrema_primary
    base_iv = modern_summary.resume

    # 1) Geff drift within rtol=1e-13 passes and is recorded in tolerated_deviations.
    within_iv = base_iv.copy(deep=True)
    within_iv.loc[0, "Geff"] = float(ref_iv.loc[0, "Geff"]) * (1.0 + 5.0e-15)
    within_problems, within_comp, _ = _compare_resume_iv(ref_iv, within_iv, iv_tolerances)
    assert not within_problems
    assert within_comp is not None and within_comp.passed
    assert any(
        dev.quantity == "Geff" and dev.index == 0 for dev in within_comp.tolerated_deviations
    )

    # 2) Geff drift above rtol=1e-13 fails and pinpoints the violated row.
    excess_geff_iv = base_iv.copy(deep=True)
    ref_geff_0 = float(ref_iv.loc[0, "Geff"])
    excess_geff_iv.loc[0, "Geff"] = float(base_iv.loc[0, "Geff"]) + ref_geff_0 * 2.0 * S5_POA_RTOL
    geff_problems, geff_comp, geff_reports = _compare_resume_iv(
        ref_iv, excess_geff_iv, iv_tolerances
    )
    assert geff_problems and geff_comp is not None and not geff_comp.passed
    geff_rep = next(rep for rep in geff_reports if rep.column == "Geff")
    assert not geff_rep.passed
    assert geff_rep.worst_row == 0
    assert geff_rep.mismatch_count == 1
    assert math.isclose(
        geff_rep.max_abs_dev,
        ref_geff_0 * 2.0 * S5_POA_RTOL,
        rel_tol=1e-6,
        abs_tol=1e-12,
    )

    # 3) Tcell drift above thermal manifest limit (atol=1e-12 + rtol=1e-12 * |Tcell|) fails.
    excess_tcell_iv = base_iv.copy(deep=True)
    excess_tcell_iv.loc[1, "Tcell"] = float(ref_iv.loc[1, "Tcell"]) + 3.0e-11
    tcell_problems, tcell_comp, tcell_reports = _compare_resume_iv(
        ref_iv, excess_tcell_iv, iv_tolerances
    )
    assert tcell_problems and tcell_comp is not None and not tcell_comp.passed
    assert not next(rep for rep in tcell_reports if rep.column == "Tcell").passed

    # 4) Electrical drift above rtol=1e-13 fails on each electrical column in resume_IV.
    for col in ("Voc", "Isc", "Potencia", "Vm", "Im"):
        bad_iv = base_iv.copy(deep=True)
        bad_iv.loc[2, col] = (
            float(base_iv.loc[2, col]) + float(ref_iv.loc[2, col]) * 2.0 * S5_ELEC_RTOL
        )
        probs, comp, reps = _compare_resume_iv(ref_iv, bad_iv, iv_tolerances)
        assert probs and comp is not None and not comp.passed
        assert not next(rep for rep in reps if rep.column == col).passed

    # 5) Numeric perturbation on resume_df above exact 0/0 fails.
    bad_num_df = base_df.copy(deep=True)
    bad_num_df.loc[0, "Valores"] = float(base_df.loc[0, "Valores"]) + 0.01
    num_problems, num_comp, num_reports = _compare_resume_df(ref_df, bad_num_df)
    assert num_problems and num_comp is not None and not num_comp.passed
    assert not next(rep for rep in num_reports if rep.column == "Valores").passed

    # 6) Row order permutation fails even with identical row contents.
    swapped_df = base_df.iloc[[1, 0, *range(2, len(base_df))]].reset_index(drop=True)
    swap_df_problems, _, _ = _compare_resume_df(ref_df, swapped_df)
    assert swap_df_problems

    swapped_iv = base_iv.iloc[[1, 0, *range(2, len(base_iv))]].reset_index(drop=True)
    swap_iv_problems, _, _ = _compare_resume_iv(ref_iv, swapped_iv, iv_tolerances)
    assert swap_iv_problems

    # 7) "Correcting" erroneous legacy labels/columns or altering Valor_Operacional/Fechas fails.
    fixed_label_df = base_df.copy(deep=True)
    fixed_label_df.loc[0, "Parametros Electricos"] = "Potencia Maxima F"
    assert _compare_resume_df(ref_df, fixed_label_df)[0]

    renamed_col_df = base_df.copy(deep=True)
    renamed_col_df = renamed_col_df.rename(columns={"Valor_Operacional": "Valores_operacionales"})
    assert _compare_resume_df(ref_df, renamed_col_df)[0]

    bad_op_df = base_df.copy(deep=True)
    bad_op_df.loc[0, "Valor_Operacional"] = "I=0.00,V=0.00"
    assert _compare_resume_df(ref_df, bad_op_df)[0]

    bad_ts_df = base_df.copy(deep=True)
    bad_ts_df.loc[0, "Fechas"] = bad_ts_df.loc[1, "Fechas"]
    assert _compare_resume_df(ref_df, bad_ts_df)[0]

    fixed_label_iv = base_iv.copy(deep=True)
    fixed_label_iv.loc[1, "Condiciones"] = "Voltaje Maximo"
    assert _compare_resume_iv(ref_iv, fixed_label_iv, iv_tolerances)[0]
