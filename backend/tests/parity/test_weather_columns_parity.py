"""S1 weather-columns parity test against the partial F0-003 legacy MVP g_ capture.

Compares `sunergy.weather.validate_tmy_weather(tests/fixtures/legacy/tmy/raw/tmy.csv)`
column-by-column against the 14 S1 input columns (5 calendar + 9 meteorological) and
`Time` index of `tests/fixtures/legacy/mvp/g_2019_8760.csv` (8,760 rows).

Comparator choice (`ROADMAP.md` §Método de trabajo #4):
- Uses `sunergy.regression.compare_outputs` instead of
  `.agents/skills/code-refactoring/scripts/artifact_compare.py`, because `artifact_compare.py`
  compares disk artifact pairs in `bytes`/`json` mode whereas numerical column parity with
  per-magnitude `atol`/`rtol` belongs to `sunergy.regression`.

Tolerance status:
- `docs/tolerancias.md` still marks S1 as `pendiente` (authored before F0-003), and
  `tests/fixtures/legacy/mvp/meta.json` / `tmy/raw/meta.json` only declare `0 / 0`
  `csv_integrity` tolerances. This test applies `atol=0.0, rtol=0.0` (exact IEEE-754 /
  integer equality, zero relaxation) because both CSVs preserve full float64 values without
  truncation; formal `[P]` sign-off in `docs/tolerancias.md` and `KANBAN.md` remains pending
  human/cross-arm review.
"""

import math
import socket
from pathlib import Path
from typing import Any, Final, NamedTuple

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.regression import (
    CaptureManifest,
    ComparisonOutput,
    ComparisonResult,
    QuantitySeries,
    QuantityTolerance,
    compare_outputs,
    verify_capture_artifacts,
)
from sunergy.weather import (
    TMY_EXPECTED_ROWS,
    WEATHER_DATE_COLUMNS,
    WEATHER_DERIVED_COLUMNS,
    WEATHER_INPUT_COLUMNS,
    WEATHER_METEOROLOGICAL_COLUMNS,
    validate_tmy_weather,
)

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
TMY_RAW_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/tmy/raw"
TMY_RAW_CSV: Final[Path] = TMY_RAW_DIR / "tmy.csv"
TMY_META_JSON: Final[Path] = TMY_RAW_DIR / "meta.json"
MVP_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/mvp"
MVP_G_CSV: Final[Path] = MVP_DIR / "g_2019_8760.csv"
MVP_META_JSON: Final[Path] = MVP_DIR / "meta.json"

COLUMN_UNITS: Final[dict[str, str]] = {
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

OMITTED_COLUMNS_REASONS: Final[dict[str, str]] = {
    "Poa_global": "S2 derived POA irradiance (scope of F2-008/F2-010, excluded from F2-006)",
    "Poa_direct": "S2 derived POA irradiance (scope of F2-008/F2-010, excluded from F2-006)",
    "Poa_diffuse": "S2 derived POA irradiance (scope of F2-008/F2-010, excluded from F2-006)",
    "Poa_sky_diffuse": "S2 derived POA irradiance (scope of F2-008/F2-010, excluded from F2-006)",
    "Poa_ground_diffuse": (
        "S2 derived POA irradiance (scope of F2-008/F2-010, excluded from F2-006)"
    ),
    "TFeinman": "S3 derived Faiman cell temperature (scope of F2-010, excluded from F2-006)",
}

assert set(COLUMN_UNITS) == set(WEATHER_INPUT_COLUMNS)
assert set(OMITTED_COLUMNS_REASONS) == set(WEATHER_DERIVED_COLUMNS)


class ColumnDeviationReport(NamedTuple):
    column: str
    unit: str
    atol: float
    rtol: float
    max_abs_dev: float
    mean_abs_dev: float
    worst_row: int
    cand_at_worst: float
    ref_at_worst: float
    mismatch_count: int
    non_finite_count: int
    passed: bool


def _load_legacy_g_reference(path: Path) -> pd.DataFrame:
    """Read g_2019_8760.csv with its unnamed timestamp column normalized as DatetimeIndex 'Time'."""
    frame = pd.read_csv(path, index_col=0)
    parsed_index = pd.to_datetime(frame.index, format="ISO8601")
    if not isinstance(parsed_index, pd.DatetimeIndex):
        raise AssertionError(
            f"Expected DatetimeIndex from {path}, got {type(parsed_index).__name__}"
        )
    frame.index = pd.DatetimeIndex(parsed_index, name="Time")
    return frame


def _build_strict_tolerances(columns: tuple[str, ...]) -> dict[str, QuantityTolerance]:
    return {
        col: QuantityTolerance(
            unit=COLUMN_UNITS[col],
            absolute=0.0,
            relative=0.0,
            rationale=(
                "Exact IEEE-754/integer equality against frozen tmy.csv and g_2019_8760.csv "
                "(no precision relaxation; S1 row in docs/tolerancias.md remains 'pendiente')"
            ),
        )
        for col in columns
    }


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
                    unit=tol.unit,
                    atol=tol.absolute,
                    rtol=tol.relative,
                    max_abs_dev=float("nan"),
                    mean_abs_dev=float("nan"),
                    worst_row=worst_row,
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
                unit=tol.unit,
                atol=tol.absolute,
                rtol=tol.relative,
                max_abs_dev=float(abs_diff[worst_row]),
                mean_abs_dev=float(abs_diff.mean()),
                worst_row=worst_row,
                cand_at_worst=float(cand_arr[worst_row]),
                ref_at_worst=float(ref_arr[worst_row]),
                mismatch_count=mismatch_count,
                non_finite_count=0,
                passed=mismatch_count == 0,
            )
        )
    return comparison, reports


def test_weather_columns_parity_against_mvp_g_capture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline weather parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    tmy_manifest = CaptureManifest.model_validate_json(TMY_META_JSON.read_bytes())
    mvp_manifest = CaptureManifest.model_validate_json(MVP_META_JSON.read_bytes())
    verify_capture_artifacts(ROOT, tmy_manifest)
    verify_capture_artifacts(ROOT, mvp_manifest)

    candidate = validate_tmy_weather(TMY_RAW_CSV)
    reference = _load_legacy_g_reference(MVP_G_CSV)

    assert len(candidate) == TMY_EXPECTED_ROWS
    assert len(reference) == TMY_EXPECTED_ROWS
    assert candidate.index.equals(reference.index)
    assert tuple(candidate.columns) == WEATHER_INPUT_COLUMNS

    # Account for 100% of reference columns (denominator declaration).
    ref_named_columns = tuple(str(col) for col in reference.columns)
    compared_columns = WEATHER_INPUT_COLUMNS
    omitted_columns = tuple(col for col in ref_named_columns if col not in compared_columns)
    assert set(compared_columns) | set(omitted_columns) == set(ref_named_columns)
    assert omitted_columns == WEATHER_DERIVED_COLUMNS
    assert len(compared_columns) == len(WEATHER_DATE_COLUMNS) + len(WEATHER_METEOROLOGICAL_COLUMNS)

    tolerances = _build_strict_tolerances(compared_columns)
    comparison, reports = _evaluate_columns(
        reference=reference,
        candidate=candidate,
        columns=compared_columns,
        tolerances=tolerances,
    )

    total_named_cols = len(ref_named_columns)
    total_csv_fields = total_named_cols + 1  # +1 for timestamp index column ('Time' / '')
    print(
        f"\nDenominador g_2019_8760.csv: {len(compared_columns)}/{total_named_cols} columnas "
        f"nombradas comparadas (+ índice Time = {len(compared_columns) + 1}/{total_csv_fields} "
        f"campos CSV; 5 calendario + 9 meteorológicas) | "
        f"{len(omitted_columns)}/{total_named_cols} omitidas"
    )
    print(
        "Nota de conteo: g_2019_8760.csv contiene 14 columnas de entrada antes de Poa_global "
        "(5 de fecha + 9 meteorológicas); las 14 + Time quedan verificadas."
    )
    print(
        "Estado de tolerancias: atol=0.0, rtol=0.0 (igualdad exacta; docs/tolerancias.md aún "
        "marca S1 como 'pendiente' y mvp/meta.json declara captura parcial pendiente de revisión)."
    )
    print("Columnas omitidas y motivo:")
    for col in omitted_columns:
        print(f"  - {col}: {OMITTED_COLUMNS_REASONS[col]}")

    print("Tabla de desviaciones por columna (8760 filas):")
    for rep in reports:
        status = "PASS" if rep.passed else "FAIL"
        print(
            f"  - {rep.column:15s} [{rep.unit:6s}] {status} | "
            f"atol={rep.atol:g} rtol={rep.rtol:g} | "
            f"max={rep.max_abs_dev:.17g} mean={rep.mean_abs_dev:.17g} "
            f"worst_row={rep.worst_row} mismatches={rep.mismatch_count}"
        )

    failing = [rep for rep in reports if not rep.passed]
    assert not failing and comparison.passed, (
        "Weather column parity failed without relaxing tolerances:\n"
        + "\n".join(
            f"{rep.column}: max={rep.max_abs_dev!r}, mean={rep.mean_abs_dev!r}, "
            f"worst_row={rep.worst_row}, cand={rep.cand_at_worst!r}, ref={rep.ref_at_worst!r}, "
            f"mismatches={rep.mismatch_count}"
            for rep in failing
        )
        + (
            "\ncompare_outputs problems: " + "; ".join(comparison.problems)
            if comparison.problems
            else ""
        )
    )


def test_weather_column_comparison_reports_discrepancy_metrics() -> None:
    """Verify the strict comparator rejects perturbations and reports max, mean, and worst row."""
    reference = _load_legacy_g_reference(MVP_G_CSV).iloc[:10].copy()
    candidate = validate_tmy_weather(TMY_RAW_CSV).iloc[:10].copy()
    candidate.iloc[4, candidate.columns.get_loc("temp_air")] += 0.25

    tolerances = _build_strict_tolerances(WEATHER_INPUT_COLUMNS)
    comparison, reports = _evaluate_columns(
        reference=reference,
        candidate=candidate,
        columns=WEATHER_INPUT_COLUMNS,
        tolerances=tolerances,
    )

    assert not comparison.passed
    by_col = {rep.column: rep for rep in reports}
    temp_report = by_col["temp_air"]
    assert not temp_report.passed
    assert temp_report.worst_row == 4
    assert math.isclose(temp_report.max_abs_dev, 0.25, rel_tol=0.0, abs_tol=1e-12)
    assert math.isclose(temp_report.mean_abs_dev, 0.025, rel_tol=0.0, abs_tol=1e-12)
    assert temp_report.mismatch_count == 1
    assert all(rep.passed for name, rep in by_col.items() if name != "temp_air")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
