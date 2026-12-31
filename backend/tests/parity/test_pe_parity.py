"""S4 annual electrical (PE_) parity tests against legacy MVP capture (F2-013).

Compares the full S0 -> S1 -> S2 -> S3 -> S4 output generated strictly by the modern backend
(`build_preset_bundle` -> `validate_tmy_weather` -> `calculate_poa` -> `calculate_thermal_series`
-> `calculate_electrical_series(..., combination="F")`) column-by-column against
`tests/fixtures/legacy/mvp/PE_2019_8760.csv` (8,760 hourly rows, all 11 named columns plus
`Time` index; 0 columns omitted).

Comparator choice (`ROADMAP.md` §Método de trabajo #4):
- Uses `sunergy.regression.compare_outputs` instead of
  `.agents/skills/code-refactoring/scripts/artifact_compare.py`, because `artifact_compare.py`
  compares disk artifacts in `bytes`/`json` mode whereas column-wise numerical parity with
  per-magnitude `atol`/`rtol` belongs to `sunergy.regression`.

Tolerance provenance and derived margins (`docs/tolerancias.md`):
- `Year`, `Month`: `atol=0.0, rtol=0.0` (exact integer calendar equality).
- `Poa_global`: `atol=0.0, rtol=1e-13` W/m2 (documented S2 POA tolerance in `docs/tolerancias.md`,
  covering cross-platform float64 ULP noise and legacy `pd.read_csv(g_)` without `round_trip`).
- `T_Feinman`: `atol=1e-12, rtol=1e-12` degC (approved manifest tolerance from
  `tests/fixtures/legacy/thermal/captured/manifest.json` and `docs/tolerancias.md` §S3).
- S4 electrical columns: `atol=0.0` throughout. `Gamma_F`, `AF`, `Voc_F`, `Vmax_F`, and `Pmax_F`
  use `rtol=1e-9` (~1.95x the Ubuntu CI worst case of `5.13e-10`). `Isc0_F` and `Imax_F` retain
  `rtol=1e-13`. Cause: platform-dependent `a_ref_v` from `fit_cec_sam` (a 5.13e-10 shift reproduces
  the CI deviations; `Isc0_F`/`Imax_F` do not use the fit). See `docs/tolerancias.md` §S4 `PE_`.
"""

import math
import socket
from pathlib import Path
from typing import Any, Final, NamedTuple

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.contracts import ANNUAL_CAPTURE_COLUMNS
from sunergy.electrical import (
    ELECTRICAL_COMBINATIONS,
    calculate_electrical_series,
    dataframe_to_annual_series,
)
from sunergy.plate import ManualPlateInput, build_manual_plate, build_preset_bundle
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
from sunergy.thermal import FaimanParameters, calculate_thermal_series
from sunergy.weather import TMY_EXPECTED_ROWS, validate_tmy_weather

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
TMY_RAW_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/tmy/raw"
TMY_RAW_CSV: Final[Path] = TMY_RAW_DIR / "tmy.csv"
TMY_META_JSON: Final[Path] = TMY_RAW_DIR / "meta.json"
MVP_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/mvp"
MVP_PE_CSV: Final[Path] = MVP_DIR / "PE_2019_8760.csv"
MVP_META_JSON: Final[Path] = MVP_DIR / "meta.json"
THERMAL_MANIFEST_JSON: Final[Path] = ROOT / "tests/fixtures/legacy/thermal/captured/manifest.json"

MVP_LATITUDE_DEG: Final[float] = 18.84045
MVP_LONGITUDE_DEG: Final[float] = -99.23625
MVP_TILT_DEG: Final[float] = 18.84045
MVP_AZIMUTH_DEG: Final[float] = 180.0

POA_ATOL_WM2: Final[float] = 0.0
POA_RTOL: Final[float] = 1e-13
FAIMAN_ATOL_DEGC: Final[float] = 1e-12
FAIMAN_RTOL: Final[float] = 1e-12
PE_ATOL_EXACT_ZERO: Final[float] = 0.0
PE_RTOL: Final[float] = 1e-9
PE_CURRENT_RTOL: Final[float] = 1e-13
PE_CI_COLUMNS: Final[frozenset[str]] = frozenset({"Gamma_F", "AF", "Voc_F", "Vmax_F", "Pmax_F"})

PE_NAMED_COLUMNS: Final[tuple[str, ...]] = ELECTRICAL_COMBINATIONS["F"].output_columns
assert ("Time",) + PE_NAMED_COLUMNS == ANNUAL_CAPTURE_COLUMNS

PE_COLUMN_UNITS: Final[dict[str, str]] = {
    "Poa_global": "W/m2",
    "Year": "year",
    "Month": "month",
    "Gamma_F": "V2",
    "Isc0_F": "A",
    "Voc_F": "V",
    "Imax_F": "A",
    "Vmax_F": "V",
    "Pmax_F": "W",
    "T_Feinman": "degC",
    "AF": "V",
}
assert tuple(PE_COLUMN_UNITS) == PE_NAMED_COLUMNS

S4_ELECTRICAL_COLUMNS: Final[tuple[str, ...]] = (
    "Gamma_F",
    "Isc0_F",
    "Voc_F",
    "Imax_F",
    "Vmax_F",
    "Pmax_F",
    "AF",
)
PE_ZERO_MASK_COLUMNS: Final[tuple[str, ...]] = (
    "Poa_global",
    "Isc0_F",
    "Voc_F",
    "Imax_F",
    "Vmax_F",
    "Pmax_F",
)

OMITTED_COLUMNS_REASONS: Final[dict[str, str]] = {}


class PeDeviationReport(NamedTuple):
    column: str
    stage: str
    unit: str
    atol: float
    rtol: float
    max_abs_dev: float
    mean_abs_dev: float
    worst_row: int
    worst_time: str
    cand_at_worst: float
    ref_at_worst: float
    mismatch_count: int
    non_finite_count: int
    zero_count_match: bool
    passed: bool


def _load_legacy_pe_reference(path: Path) -> pd.DataFrame:
    """Read PE_2019_8760.csv preserving exact IEEE-754 float64 round-trip values."""
    frame = pd.read_csv(path, index_col=0, float_precision="round_trip")
    parsed_index = pd.to_datetime(frame.index, format="ISO8601")
    if not isinstance(parsed_index, pd.DatetimeIndex):
        raise AssertionError(
            f"Expected DatetimeIndex from {path}, got {type(parsed_index).__name__}"
        )
    frame.index = pd.DatetimeIndex(parsed_index, name="Time")
    return frame


def _load_approved_faiman_tolerance() -> QuantityTolerance:
    manifest = CaptureManifest.model_validate_json(THERMAL_MANIFEST_JSON.read_bytes())
    verify_capture_artifacts(ROOT, manifest)
    tol = manifest.tolerances["temperature"]
    assert tol.unit == "degC"
    assert tol.absolute == FAIMAN_ATOL_DEGC
    assert tol.relative == FAIMAN_RTOL
    return tol


def _build_pe_tolerances(faiman_tol: QuantityTolerance) -> dict[str, QuantityTolerance]:
    tolerances: dict[str, QuantityTolerance] = {
        "Poa_global": QuantityTolerance(
            unit=PE_COLUMN_UNITS["Poa_global"],
            absolute=POA_ATOL_WM2,
            relative=POA_RTOL,
            rationale="S2 POA CI float64 tolerance in docs/tolerancias.md (rtol=1e-13, atol=0.0)",
        ),
        "Year": QuantityTolerance(
            unit=PE_COLUMN_UNITS["Year"],
            absolute=0.0,
            relative=0.0,
            rationale="Exact integer calendar Year equality against PE_2019_8760.csv",
        ),
        "Month": QuantityTolerance(
            unit=PE_COLUMN_UNITS["Month"],
            absolute=0.0,
            relative=0.0,
            rationale="Exact integer calendar Month equality against PE_2019_8760.csv",
        ),
        "T_Feinman": faiman_tol,
    }
    for col in S4_ELECTRICAL_COLUMNS:
        measured_in_ci = col in PE_CI_COLUMNS
        tolerances[col] = QuantityTolerance(
            unit=PE_COLUMN_UNITS[col],
            absolute=PE_ATOL_EXACT_ZERO,
            relative=PE_RTOL if measured_in_ci else PE_CURRENT_RTOL,
            rationale=(
                "S4 PE_ tolerance from Ubuntu CI measurements (docs/tolerancias.md §S4 PE_)"
                if measured_in_ci
                else "S4 PE_ current tolerance from macOS arm64 (docs/tolerancias.md §S4 PE_)"
            ),
        )
    return {col: tolerances[col] for col in PE_NAMED_COLUMNS}


def _stage_for_column(col: str) -> str:
    if col == "Poa_global":
        return "S2"
    if col == "T_Feinman":
        return "S3"
    if col in ("Year", "Month") or col in S4_ELECTRICAL_COLUMNS:
        return "S4"
    raise AssertionError(f"Unexpected PE column {col!r}")


def _evaluate_pe_columns(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    columns: tuple[str, ...],
    tolerances: dict[str, QuantityTolerance],
) -> tuple[ComparisonResult, list[PeDeviationReport]]:
    ref_ids = [ts.isoformat() for ts in reference.index]
    cand_ids = [ts.isoformat() for ts in candidate.index]

    ref_output = ComparisonOutput(
        identifiers=ref_ids,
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

    reports: list[PeDeviationReport] = []
    for col in columns:
        tol = tolerances[col]
        ref_arr = reference[col].to_numpy(dtype=np.float64)
        cand_arr = candidate[col].to_numpy(dtype=np.float64)
        non_finite_mask = ~(np.isfinite(ref_arr) & np.isfinite(cand_arr))
        non_finite_count = int(non_finite_mask.sum())
        zero_count_match = bool(np.array_equal(ref_arr == 0.0, cand_arr == 0.0))

        if non_finite_count > 0:
            worst_row = int(np.flatnonzero(non_finite_mask)[0])
            reports.append(
                PeDeviationReport(
                    column=col,
                    stage=_stage_for_column(col),
                    unit=tol.unit,
                    atol=tol.absolute,
                    rtol=tol.relative,
                    max_abs_dev=float("nan"),
                    mean_abs_dev=float("nan"),
                    worst_row=worst_row,
                    worst_time=ref_ids[worst_row],
                    cand_at_worst=float(cand_arr[worst_row]),
                    ref_at_worst=float(ref_arr[worst_row]),
                    mismatch_count=non_finite_count,
                    non_finite_count=non_finite_count,
                    zero_count_match=zero_count_match,
                    passed=False,
                )
            )
            continue

        abs_diff = np.abs(cand_arr - ref_arr)
        limits = tol.absolute + tol.relative * np.abs(ref_arr)
        exceeds = abs_diff > limits
        worst_row = int(np.argmax(abs_diff))
        mismatch_count = int(exceeds.sum())
        reports.append(
            PeDeviationReport(
                column=col,
                stage=_stage_for_column(col),
                unit=tol.unit,
                atol=tol.absolute,
                rtol=tol.relative,
                max_abs_dev=float(abs_diff[worst_row]),
                mean_abs_dev=float(abs_diff.mean()),
                worst_row=worst_row,
                worst_time=ref_ids[worst_row],
                cand_at_worst=float(cand_arr[worst_row]),
                ref_at_worst=float(ref_arr[worst_row]),
                mismatch_count=mismatch_count,
                non_finite_count=0,
                zero_count_match=zero_count_match,
                passed=mismatch_count == 0 and zero_count_match,
            )
        )
    return comparison, reports


def _compute_modern_pe() -> pd.DataFrame:
    """Run S0 -> S1 -> S2 -> S3 -> S4 purely from modern code and frozen raw TMY input."""
    preset = build_preset_bundle()
    faiman_params = preset.faiman.to_parameters()
    assert faiman_params == FaimanParameters(25.0, 6.84)

    weather_input = validate_tmy_weather(TMY_RAW_CSV)
    poa_frame = calculate_poa(
        weather_input,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=MVP_TILT_DEG,
        azimuth=MVP_AZIMUTH_DEG,
    )
    g_frame = calculate_thermal_series(poa_frame, faiman_params)
    g_snapshot = g_frame.copy(deep=True)
    pe_result = calculate_electrical_series(g_frame, preset.placa, combination="F")
    pd.testing.assert_frame_equal(g_frame, g_snapshot, check_exact=True)
    assert pe_result.combination.key == "F"
    assert pe_result.module_count == 1
    return pe_result.primary.frame


def test_pe_parity_against_mvp_capture(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline PE_ parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    tmy_manifest = CaptureManifest.model_validate_json(TMY_META_JSON.read_bytes())
    mvp_manifest = CaptureManifest.model_validate_json(MVP_META_JSON.read_bytes())
    verify_capture_artifacts(ROOT, tmy_manifest)
    verify_capture_artifacts(ROOT, mvp_manifest)
    faiman_tol = _load_approved_faiman_tolerance()

    candidate = _compute_modern_pe()
    reference = _load_legacy_pe_reference(MVP_PE_CSV)

    assert len(candidate) == TMY_EXPECTED_ROWS
    assert len(reference) == TMY_EXPECTED_ROWS
    assert candidate.index.equals(reference.index)
    assert tuple(candidate.columns) == PE_NAMED_COLUMNS
    assert tuple(reference.columns) == PE_NAMED_COLUMNS

    # Verify the modern candidate frame also satisfies the F1-003 AnnualSeries boundary contract.
    annual_series = dataframe_to_annual_series(candidate)
    assert len(annual_series.records) == TMY_EXPECTED_ROWS

    # Denominator declaration: 100% of named columns and Time index of PE_2019_8760.csv.
    ref_named_columns = tuple(str(col) for col in reference.columns)
    compared_columns = PE_NAMED_COLUMNS
    omitted_columns = tuple(col for col in ref_named_columns if col not in compared_columns)
    assert omitted_columns == ()
    assert set(omitted_columns) == set(OMITTED_COLUMNS_REASONS)
    assert set(compared_columns) == set(ref_named_columns)

    tolerances = _build_pe_tolerances(faiman_tol)
    comparison, reports = _evaluate_pe_columns(
        reference=reference,
        candidate=candidate,
        columns=compared_columns,
        tolerances=tolerances,
    )

    total_named_cols = len(ref_named_columns)
    total_csv_fields = total_named_cols + 1  # +1 for 'Time' index column
    print(
        f"\nDenominador PE_2019_8760.csv (F2-013): {len(compared_columns)}/{total_named_cols} "
        f"columnas nombradas comparadas (+ índice Time = {len(compared_columns) + 1}/"
        f"{total_csv_fields} campos CSV; {len(reference)} filas x {len(compared_columns)} "
        f"columnas = {len(reference) * len(compared_columns)} celdas) | "
        f"{len(omitted_columns)}/{total_named_cols} columnas omitidas"
    )
    print(
        "Columnas omitidas: 0/11 en PE_2019_8760.csv (Sandia *_S, NOCT *_NOCT y módulo 2 PE2_* "
        "no existen en la captura MVP Faiman de 1 módulo)."
    )
    print(
        "Tolerancias aplicadas (docs/tolerancias.md): Year/Month 0/0 | Poa_global atol=0, "
        f"rtol=1e-13 | T_Feinman atol={faiman_tol.absolute:g}, rtol={faiman_tol.relative:g} degC | "
        f"S4 PE_ atol={PE_ATOL_EXACT_ZERO:g}, rtol={PE_RTOL:g} en 5 columnas y "
        f"rtol={PE_CURRENT_RTOL:g} en Isc0_F e Imax_F"
    )
    print("Tabla de desviaciones por columna (8760 filas):")
    for rep in reports:
        status = "PASS" if rep.passed else "FAIL"
        print(
            f"  - [{rep.stage}] {rep.column:12s} [{rep.unit:4s}] {status} | "
            f"atol={rep.atol:g} rtol={rep.rtol:g} | "
            f"max={rep.max_abs_dev:.17g} mean={rep.mean_abs_dev:.17g} "
            f"worst_row={rep.worst_row} ({rep.worst_time}) "
            f"mismatches={rep.mismatch_count} non_finite={rep.non_finite_count} "
            f"zero_mask_eq={rep.zero_count_match}"
        )

    by_col = {rep.column: rep for rep in reports}
    for zero_col in PE_ZERO_MASK_COLUMNS:
        assert by_col[zero_col].zero_count_match

    failing = [rep for rep in reports if not rep.passed]
    assert not failing and comparison.passed, (
        "Full PE_ parity failed:\n"
        + "\n".join(
            f"{rep.column}: max={rep.max_abs_dev!r}, mean={rep.mean_abs_dev!r}, "
            f"worst_row={rep.worst_row} ({rep.worst_time}), "
            f"cand={rep.cand_at_worst!r}, ref={rep.ref_at_worst!r}, "
            f"mismatches={rep.mismatch_count}, non_finite={rep.non_finite_count}, "
            f"zero_mask_eq={rep.zero_count_match}"
            for rep in failing
        )
        + (
            "\ncompare_outputs problems: " + "; ".join(comparison.problems)
            if comparison.problems
            else ""
        )
    )


@pytest.mark.parametrize(
    ("column", "row", "absolute_deviation", "reference"),
    [
        ("Gamma_F", 156, 2.701e-11, 0.05264148728294258),
        ("AF", 156, 9.228e-10, 1.7982271808065526),
        ("Voc_F", 426, 5.363e-9, 27.957670595304855),
        ("Vmax_F", 426, 4.306e-9, 22.44659249539147),
        ("Pmax_F", 2848, 1.960e-9, 81.62115716920579),
    ],
)
def test_pe_rtol_covers_measured_ubuntu_deviation(
    column: str, row: int, absolute_deviation: float, reference: float
) -> None:
    """Check the reported CI observations against the active S4 tolerance."""
    tolerance = _build_pe_tolerances(_load_approved_faiman_tolerance())[column]
    relative_deviation = absolute_deviation / abs(reference)
    assert relative_deviation <= tolerance.relative, (
        f"{column}[{row}] Ubuntu CI relative deviation {relative_deviation:.3e} "
        f"exceeds rtol={tolerance.relative:g}"
    )


def test_pe_parity_comparator_tolerates_within_bound_and_rejects_excess() -> None:
    """Verify S4 tolerances accept in-bound drift, reject excess, and reject bad inputs."""
    reference = _load_legacy_pe_reference(MVP_PE_CSV)
    tolerances = _build_pe_tolerances(_load_approved_faiman_tolerance())

    peak_row = int(reference["Pmax_F"].to_numpy(dtype=np.float64).argmax())
    pmax_col = reference.columns.get_loc("Pmax_F")
    temp_col = reference.columns.get_loc("T_Feinman")
    peak_pmax = float(reference.iloc[peak_row, pmax_col])
    temperature = float(reference.iloc[10, temp_col])
    pmax_tol = tolerances["Pmax_F"]
    temp_tol = tolerances["T_Feinman"]
    pmax_limit = pmax_tol.absolute + pmax_tol.relative * abs(peak_pmax)
    temp_limit = temp_tol.absolute + temp_tol.relative * abs(temperature)

    # 1) Perturbations strictly within derived tolerances pass and are recorded.
    within_bound = reference.copy(deep=True)
    within_bound.iloc[peak_row, pmax_col] = peak_pmax + 0.5 * pmax_limit
    within_bound.iloc[10, temp_col] = temperature + 0.5 * temp_limit
    within_comp, within_reports = _evaluate_pe_columns(
        reference=reference,
        candidate=within_bound,
        columns=PE_NAMED_COLUMNS,
        tolerances=tolerances,
    )
    assert within_comp.passed
    assert all(rep.passed for rep in within_reports)
    assert any(
        dev.quantity == "Pmax_F" and dev.index == peak_row
        for dev in within_comp.tolerated_deviations
    )
    assert any(
        dev.quantity == "T_Feinman" and dev.index == 10 for dev in within_comp.tolerated_deviations
    )

    # 2) Perturbation above the Pmax_F limit fails and pinpoints worst_row.
    above_bound = reference.copy(deep=True)
    above_bound.iloc[peak_row, pmax_col] = peak_pmax + 2.0 * pmax_limit
    above_comp, above_reports = _evaluate_pe_columns(
        reference=reference,
        candidate=above_bound,
        columns=PE_NAMED_COLUMNS,
        tolerances=tolerances,
    )
    assert not above_comp.passed
    above_by_col = {rep.column: rep for rep in above_reports}
    pmax_rep = above_by_col["Pmax_F"]
    assert not pmax_rep.passed
    assert pmax_rep.worst_row == peak_row
    assert pmax_rep.mismatch_count == 1
    assert math.isclose(
        pmax_rep.max_abs_dev,
        2.0 * pmax_limit,
        rel_tol=1e-6,
        abs_tol=1e-12,
    )
    assert all(rep.passed for name, rep in above_by_col.items() if name != "Pmax_F")

    # 3) Zero-mask violation at night (ref == 0.0) fails immediately because atol == 0.0.
    night_row = int(np.flatnonzero(reference["Isc0_F"].to_numpy(dtype=np.float64) == 0.0)[0])
    nonzero_night = reference.copy(deep=True)
    nonzero_night.iloc[night_row, nonzero_night.columns.get_loc("Isc0_F")] = 1.0e-12
    night_comp, night_reports = _evaluate_pe_columns(
        reference=reference,
        candidate=nonzero_night,
        columns=PE_NAMED_COLUMNS,
        tolerances=tolerances,
    )
    assert not night_comp.passed
    assert any(f"Isc0_F[{night_row}]" in problem for problem in night_comp.problems)
    night_by_col = {rep.column: rep for rep in night_reports}
    assert not night_by_col["Isc0_F"].passed
    assert not night_by_col["Isc0_F"].zero_count_match
    assert night_by_col["Isc0_F"].worst_row == night_row
    assert night_by_col["Isc0_F"].mismatch_count == 1

    # 4) Wrong plate parameters fail all 7 S4 electrical outputs while preserving S2/S3/calendar.
    preset = build_preset_bundle()
    weather_input = validate_tmy_weather(TMY_RAW_CSV)
    poa_frame = calculate_poa(
        weather_input,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=MVP_TILT_DEG,
        azimuth=MVP_AZIMUTH_DEG,
    )
    g_frame = calculate_thermal_series(poa_frame, preset.faiman.to_parameters())
    wrong_plate = build_manual_plate(
        ManualPlateInput(
            p_max_w=300.0,
            v_mp_v=32.5,
            i_mp_a=9.23,
            v_oc_v=40.0,
            i_sc_a=9.6,
            alpha_sc_percent_per_c=0.04,
            beta_voc_percent_per_c=-0.30,
            gamma_pmp_percent_per_c=-0.42,
            cells_in_series=60,
            temp_ref_c=25.0,
            cell_type="monoSi",
        )
    )
    wrong_pe = calculate_electrical_series(g_frame, wrong_plate, combination="F").primary.frame
    wrong_comp, wrong_reports = _evaluate_pe_columns(
        reference=reference,
        candidate=wrong_pe,
        columns=PE_NAMED_COLUMNS,
        tolerances=tolerances,
    )
    assert not wrong_comp.passed
    wrong_by_col = {rep.column: rep for rep in wrong_reports}
    for col in S4_ELECTRICAL_COLUMNS:
        assert not wrong_by_col[col].passed
        assert wrong_by_col[col].mismatch_count > 0
    for col in ("Poa_global", "Year", "Month", "T_Feinman"):
        assert wrong_by_col[col].passed


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
