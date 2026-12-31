"""S3 Faiman (TFeinman) and complete g_ parity tests against legacy MVP capture.

Compares the full S1 -> S2 -> S3 output generated strictly by the modern backend
(`validate_tmy_weather` -> `calculate_poa` -> `calculate_thermal_series` with
`build_preset_bundle().faiman`) column-by-column against
`tests/fixtures/legacy/mvp/g_2019_8760.csv` (8,760 hourly rows, all 20 named columns
plus `Time` index; 0 columns omitted).

Comparator choice (`ROADMAP.md` §Método de trabajo #4):
- Uses `sunergy.regression.compare_outputs` instead of
  `.agents/skills/code-refactoring/scripts/artifact_compare.py`, because `artifact_compare.py`
  compares disk artifacts in `bytes`/`json` mode whereas column-wise numerical parity with
  per-magnitude `atol`/`rtol` belongs to `sunergy.regression`.

Tolerances (`docs/tolerancias.md`):
- S1 (5 calendar + 9 meteorological): `atol=0.0, rtol=0.0` (exact IEEE-754 / integer equality).
- S2 (`Poa_*`, 5 columns): `atol=0.0, rtol=1e-13` (CI multiplatform float64 ULP tolerance).
- S3 (`TFeinman`): `atol=1e-12, rtol=1e-12` degC (approved manifest tolerance from
  `tests/fixtures/legacy/thermal/captured/manifest.json` and `docs/tolerancias.md`).
"""

import math
import socket
from pathlib import Path
from typing import Any, Final, NamedTuple

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.contracts import WEATHER_CAPTURE_COLUMNS
from sunergy.plate import build_preset_bundle
from sunergy.poa import POA_COLUMNS, calculate_poa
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
from sunergy.weather import (
    TMY_EXPECTED_ROWS,
    WEATHER_INPUT_COLUMNS,
    validate_tmy_weather,
)

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
TMY_RAW_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/tmy/raw"
TMY_RAW_CSV: Final[Path] = TMY_RAW_DIR / "tmy.csv"
TMY_META_JSON: Final[Path] = TMY_RAW_DIR / "meta.json"
MVP_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/mvp"
MVP_G_CSV: Final[Path] = MVP_DIR / "g_2019_8760.csv"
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

S1_COLUMN_UNITS: Final[dict[str, str]] = {
    "Year": "year",
    "Month": "month",
    "Day": "day",
    "Hour": "hour",
    "Minute": "minute",
    "temp_air": "degC",
    "temp_dew": "degC",
    "dhi": "W/m2",
    "dni": "W/m2",
    "ghi": "W/m2",
    "albedo": "1",
    "pressure": "mbar",
    "wind_direction": "deg",
    "wind_speed": "m/s",
}
assert tuple(S1_COLUMN_UNITS) == WEATHER_INPUT_COLUMNS

OMITTED_COLUMNS_REASONS: Final[dict[str, str]] = {}


class ColumnDeviationReport(NamedTuple):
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
    passed: bool


def _load_legacy_g_reference(path: Path) -> pd.DataFrame:
    """Read g_2019_8760.csv preserving exact IEEE-754 float64 round-trip values."""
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


def _build_full_g_tolerances(faiman_tol: QuantityTolerance) -> dict[str, QuantityTolerance]:
    tolerances: dict[str, QuantityTolerance] = {
        col: QuantityTolerance(
            unit=S1_COLUMN_UNITS[col],
            absolute=0.0,
            relative=0.0,
            rationale=(
                "Exact IEEE-754/integer equality against frozen tmy.csv and g_2019_8760.csv"
            ),
        )
        for col in WEATHER_INPUT_COLUMNS
    }
    for col in POA_COLUMNS:
        tolerances[col] = QuantityTolerance(
            unit="W/m2",
            absolute=POA_ATOL_WM2,
            relative=POA_RTOL,
            rationale="S2 POA CI float64 tolerance in docs/tolerancias.md (rtol=1e-13, atol=0.0)",
        )
    tolerances["TFeinman"] = faiman_tol
    assert tuple(tolerances) == WEATHER_CAPTURE_COLUMNS
    return tolerances


def _stage_for_column(col: str) -> str:
    if col in WEATHER_INPUT_COLUMNS:
        return "S1"
    if col in POA_COLUMNS:
        return "S2"
    if col == "TFeinman":
        return "S3"
    raise AssertionError(f"Unexpected column {col!r}")


def _evaluate_columns(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    columns: tuple[str, ...],
    tolerances: dict[str, QuantityTolerance],
) -> tuple[ComparisonResult, list[ColumnDeviationReport]]:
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

    reports: list[ColumnDeviationReport] = []
    for col in columns:
        tol = tolerances[col]
        ref_arr = reference[col].to_numpy(dtype=np.float64)
        cand_arr = candidate[col].to_numpy(dtype=np.float64)
        non_finite_mask = ~(np.isfinite(ref_arr) & np.isfinite(cand_arr))
        non_finite_count = int(non_finite_mask.sum())

        if non_finite_count > 0:
            worst_row = int(np.flatnonzero(non_finite_mask)[0])
            reports.append(
                ColumnDeviationReport(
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
            ColumnDeviationReport(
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
                passed=mismatch_count == 0,
            )
        )
    return comparison, reports


def _compute_modern_g() -> pd.DataFrame:
    """Run S0 -> S1 -> S2 -> S3 purely from modern code and frozen raw TMY input."""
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
    poa_snapshot = poa_frame.copy(deep=True)
    g_frame = calculate_thermal_series(poa_frame, faiman_params)
    pd.testing.assert_frame_equal(poa_frame, poa_snapshot, check_exact=True)
    return g_frame


def test_faiman_and_full_g_parity_against_mvp_capture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline g_ parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    tmy_manifest = CaptureManifest.model_validate_json(TMY_META_JSON.read_bytes())
    mvp_manifest = CaptureManifest.model_validate_json(MVP_META_JSON.read_bytes())
    verify_capture_artifacts(ROOT, tmy_manifest)
    verify_capture_artifacts(ROOT, mvp_manifest)
    faiman_tol = _load_approved_faiman_tolerance()

    candidate = _compute_modern_g()
    reference = _load_legacy_g_reference(MVP_G_CSV)

    assert len(candidate) == TMY_EXPECTED_ROWS
    assert len(reference) == TMY_EXPECTED_ROWS
    assert candidate.index.equals(reference.index)
    assert tuple(candidate.columns) == WEATHER_CAPTURE_COLUMNS
    assert tuple(reference.columns) == WEATHER_CAPTURE_COLUMNS

    # Denominator declaration: 100% of named columns and Time index of g_2019_8760.csv.
    ref_named_columns = tuple(str(col) for col in reference.columns)
    compared_columns = WEATHER_CAPTURE_COLUMNS
    omitted_columns = tuple(col for col in ref_named_columns if col not in compared_columns)
    assert omitted_columns == ()
    assert set(omitted_columns) == set(OMITTED_COLUMNS_REASONS)
    assert set(compared_columns) == set(ref_named_columns)

    tolerances = _build_full_g_tolerances(faiman_tol)
    comparison, reports = _evaluate_columns(
        reference=reference,
        candidate=candidate,
        columns=compared_columns,
        tolerances=tolerances,
    )

    total_named_cols = len(ref_named_columns)
    total_csv_fields = total_named_cols + 1  # +1 for timestamp index column ('Time' / '')
    print(
        f"\nDenominador g_2019_8760.csv (F2-010): {len(compared_columns)}/{total_named_cols} "
        f"columnas nombradas comparadas (+ índice Time = {len(compared_columns) + 1}/"
        f"{total_csv_fields} campos CSV; {len(reference)} filas x {len(compared_columns)} "
        f"columnas = {len(reference) * len(compared_columns)} celdas) | "
        f"{len(omitted_columns)}/{total_named_cols} columnas omitidas"
    )
    print(
        "Columnas omitidas: 0/20 en g_2019_8760.csv (Tsandia y NOCT no existen en la captura "
        "MVP Faiman y corresponden a F2-011)."
    )
    print(
        "Tolerancias aplicadas (docs/tolerancias.md): S1 0/0 | S2 POA atol=0, rtol=1e-13 | "
        f"S3 TFeinman atol={faiman_tol.absolute:g}, rtol={faiman_tol.relative:g} degC"
    )
    print("Tabla de desviaciones por columna (8760 filas):")
    for rep in reports:
        status = "PASS" if rep.passed else "FAIL"
        print(
            f"  - [{rep.stage}] {rep.column:18s} [{rep.unit:4s}] {status} | "
            f"atol={rep.atol:g} rtol={rep.rtol:g} | "
            f"max={rep.max_abs_dev:.17g} mean={rep.mean_abs_dev:.17g} "
            f"worst_row={rep.worst_row} ({rep.worst_time}) "
            f"mismatches={rep.mismatch_count} non_finite={rep.non_finite_count}"
        )

    failing = [rep for rep in reports if not rep.passed]
    assert not failing and comparison.passed, (
        "Full g_ parity failed:\n"
        + "\n".join(
            f"{rep.column}: max={rep.max_abs_dev!r}, mean={rep.mean_abs_dev!r}, "
            f"worst_row={rep.worst_row} ({rep.worst_time}), "
            f"cand={rep.cand_at_worst!r}, ref={rep.ref_at_worst!r}, "
            f"mismatches={rep.mismatch_count}, non_finite={rep.non_finite_count}"
            for rep in failing
        )
        + (
            "\ncompare_outputs problems: " + "; ".join(comparison.problems)
            if comparison.problems
            else ""
        )
    )


def test_faiman_g_comparator_tolerates_within_bound_and_rejects_excess() -> None:
    """Verify TFeinman tolerance boundaries (1e-12) and parameter sensitivity."""
    reference = _load_legacy_g_reference(MVP_G_CSV)
    baseline = _compute_modern_g()
    tolerances = _build_full_g_tolerances(_load_approved_faiman_tolerance())

    # 1) Perturbation strictly within TFeinman tolerance (1e-12 degC) passes and is logged.
    within_bound = baseline.copy(deep=True)
    within_bound.iloc[10, within_bound.columns.get_loc("TFeinman")] += 5.0e-13
    within_comp, within_reports = _evaluate_columns(
        reference=reference,
        candidate=within_bound,
        columns=WEATHER_CAPTURE_COLUMNS,
        tolerances=tolerances,
    )
    assert within_comp.passed
    assert all(rep.passed for rep in within_reports)
    assert any(
        dev.quantity == "TFeinman" and dev.index == 10 for dev in within_comp.tolerated_deviations
    )

    # 2) Perturbation above TFeinman tolerance fails and reports exact worst_row.
    above_bound = baseline.copy(deep=True)
    above_bound.iloc[10, above_bound.columns.get_loc("TFeinman")] += 1.0e-9
    above_comp, above_reports = _evaluate_columns(
        reference=reference,
        candidate=above_bound,
        columns=WEATHER_CAPTURE_COLUMNS,
        tolerances=tolerances,
    )
    assert not above_comp.passed
    by_col = {rep.column: rep for rep in above_reports}
    faiman_rep = by_col["TFeinman"]
    assert not faiman_rep.passed
    assert faiman_rep.worst_row == 10
    assert faiman_rep.mismatch_count == 1
    assert math.isclose(faiman_rep.max_abs_dev, 1.0e-9, rel_tol=0.0, abs_tol=1e-13)
    assert all(rep.passed for name, rep in by_col.items() if name != "TFeinman")

    # 3) Wrong Faiman coefficients fail only TFeinman while S1/S2 columns remain intact.
    weather_input = validate_tmy_weather(TMY_RAW_CSV)
    poa_frame = calculate_poa(
        weather_input,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=MVP_TILT_DEG,
        azimuth=MVP_AZIMUTH_DEG,
    )
    wrong_faiman = calculate_thermal_series(poa_frame, FaimanParameters(29.0, 5.0))
    wrong_comp, wrong_reports = _evaluate_columns(
        reference=reference,
        candidate=wrong_faiman,
        columns=WEATHER_CAPTURE_COLUMNS,
        tolerances=tolerances,
    )
    assert not wrong_comp.passed
    wrong_by_col = {rep.column: rep for rep in wrong_reports}
    assert not wrong_by_col["TFeinman"].passed
    assert wrong_by_col["TFeinman"].mismatch_count > 0
    assert all(rep.passed for name, rep in wrong_by_col.items() if name != "TFeinman")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
