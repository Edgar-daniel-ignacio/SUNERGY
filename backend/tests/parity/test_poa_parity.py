"""S2 POA parity tests against the partial F0-003 legacy MVP g_ capture.

Compares the five ``Poa_*`` columns produced by ``sunergy.poa.calculate_poa`` when fed
``tests/fixtures/legacy/tmy/raw/tmy.csv`` (normalized via
``sunergy.weather.validate_tmy_weather``) under the MVP configuration (latitude ``18.84045``,
longitude ``-99.23625``, tilt ``18.84045``, azimuth ``180``) against
``tests/fixtures/legacy/mvp/g_2019_8760.csv`` (8,760 hourly rows).

Comparator choice (``PLAN.md`` §Método de trabajo #4):
- Uses ``sunergy.regression.compare_outputs`` instead of
  ``.agents/skills/code-refactoring/scripts/artifact_compare.py``, because ``artifact_compare.py``
  compares disk artifacts in ``bytes``/``json`` mode whereas column-wise numerical parity with
  per-magnitude ``atol``/``rtol`` belongs to ``sunergy.regression``.

Tolerance provenance and precision note:
- ``docs/tolerancias.md`` marks all five S2 ``Poa_*`` rows as ``rtol=pendiente``,
  ``atol=pendiente`` (provisional block awaiting formal F0 manifest tolerances), and
  ``tests/fixtures/legacy/mvp/meta.json`` only declares ``0 / 0`` ``csv_integrity`` (bytes).
- Following ``docs/tolerancias.md`` without inventing or relaxing limits, this test applies
  ``atol=0.0, rtol=0.0`` (exact IEEE-754 float64 equality) and parses ``g_2019_8760.csv`` with
  ``float_precision="round_trip"`` so pandas recovers the exact float64 bits written by legacy
  ``to_csv()`` (avoiding up to 1 ULP / ``2.274e-13`` W/m2 reader drift from pandas' default C
  parser). Formal ``[P]`` closure in ``docs/tolerancias.md`` and ``KANBAN.md`` remains pending
  approved F0 tolerances and cross-arm audit.
"""

import math
import socket
from pathlib import Path
from typing import Any, Final, NamedTuple

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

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

MVP_LATITUDE_DEG: Final[float] = 18.84045
MVP_LONGITUDE_DEG: Final[float] = -99.23625
MVP_TILT_DEG: Final[float] = 18.84045
MVP_AZIMUTH_DEG: Final[float] = 180.0

OMITTED_COLUMNS_REASONS: Final[dict[str, str]] = {
    **{
        col: "S1 weather input column (verified in F2-006 test_weather_columns_parity.py)"
        for col in WEATHER_INPUT_COLUMNS
    },
    "TFeinman": "S3 Faiman cell temperature (scope of F2-009/F2-010, excluded from F2-008)",
}


class PoaDeviationReport(NamedTuple):
    column: str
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


def _build_strict_poa_tolerances() -> dict[str, QuantityTolerance]:
    return {
        col: QuantityTolerance(
            unit="W/m2",
            absolute=0.0,
            relative=0.0,
            rationale=(
                "docs/tolerancias.md marks S2 Poa_* as 'pendiente / pendiente' and mvp/meta.json "
                "only declares csv_integrity 0/0; enforce strict atol=0.0, rtol=0.0 IEEE-754 "
                "equality without relaxing thresholds"
            ),
        )
        for col in POA_COLUMNS
    }


def _evaluate_poa_columns(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    tolerances: dict[str, QuantityTolerance],
) -> tuple[ComparisonResult, list[PoaDeviationReport]]:
    ref_ids = [ts.isoformat() for ts in reference.index]
    cand_ids = [ts.isoformat() for ts in candidate.index]

    ref_output = ComparisonOutput(
        identifiers=ref_ids,
        quantities={
            col: QuantitySeries(
                unit=tolerances[col].unit,
                values=reference[col].astype(float).tolist(),
            )
            for col in POA_COLUMNS
        },
    )
    cand_output = ComparisonOutput(
        identifiers=cand_ids,
        quantities={
            col: QuantitySeries(
                unit=tolerances[col].unit,
                values=candidate[col].astype(float).tolist(),
            )
            for col in POA_COLUMNS
        },
    )
    comparison = compare_outputs(ref_output, cand_output, tolerances)

    reports: list[PoaDeviationReport] = []
    for col in POA_COLUMNS:
        tol = tolerances[col]
        ref_arr = reference[col].to_numpy(dtype=np.float64)
        cand_arr = candidate[col].to_numpy(dtype=np.float64)
        non_finite_mask = ~(np.isfinite(ref_arr) & np.isfinite(cand_arr))
        non_finite_count = int(non_finite_mask.sum())
        zero_count_match = bool(np.array_equal(ref_arr == 0.0, cand_arr == 0.0))

        if non_finite_count > 0:
            worst_row = int(np.flatnonzero(non_finite_mask)[0])
            reports.append(
                PoaDeviationReport(
                    column=col,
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
            PoaDeviationReport(
                column=col,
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


def test_poa_columns_parity_against_mvp_g_capture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline POA parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    tmy_manifest = CaptureManifest.model_validate_json(TMY_META_JSON.read_bytes())
    mvp_manifest = CaptureManifest.model_validate_json(MVP_META_JSON.read_bytes())
    verify_capture_artifacts(ROOT, tmy_manifest)
    verify_capture_artifacts(ROOT, mvp_manifest)

    weather_input = validate_tmy_weather(TMY_RAW_CSV)
    input_snapshot = weather_input.copy(deep=True)
    candidate_explicit = calculate_poa(
        weather_input,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=MVP_TILT_DEG,
        azimuth=MVP_AZIMUTH_DEG,
    )
    candidate_auto = calculate_poa(
        weather_input,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
    )
    pd.testing.assert_frame_equal(weather_input, input_snapshot, check_exact=True)
    pd.testing.assert_frame_equal(candidate_explicit, candidate_auto, check_exact=True)

    reference = _load_legacy_g_reference(MVP_G_CSV)

    assert len(candidate_explicit) == TMY_EXPECTED_ROWS
    assert len(reference) == TMY_EXPECTED_ROWS
    assert candidate_explicit.index.equals(reference.index)
    assert tuple(candidate_explicit.columns) == (*WEATHER_INPUT_COLUMNS, *POA_COLUMNS)

    # Account for 100% of reference columns (denominator declaration).
    ref_named_columns = tuple(str(col) for col in reference.columns)
    omitted_columns = tuple(col for col in ref_named_columns if col not in POA_COLUMNS)
    assert set(POA_COLUMNS) | set(omitted_columns) == set(ref_named_columns)
    assert set(omitted_columns) == set(OMITTED_COLUMNS_REASONS)

    tolerances = _build_strict_poa_tolerances()
    comparison, reports = _evaluate_poa_columns(
        reference=reference,
        candidate=candidate_explicit,
        tolerances=tolerances,
    )

    total_named_cols = len(ref_named_columns)
    total_csv_fields = total_named_cols + 1
    print(
        f"\nDenominador g_2019_8760.csv: {len(POA_COLUMNS)}/{total_named_cols} columnas nombradas "
        f"comparadas ({len(POA_COLUMNS)}/{total_csv_fields} campos CSV; "
        f"{len(reference)} filas x {len(POA_COLUMNS)} columnas = "
        f"{len(reference) * len(POA_COLUMNS)} celdas) | "
        f"{len(omitted_columns)}/{total_named_cols} columnas omitidas"
    )
    print(
        "Condiciones MVP: lat=18.84045, lon=-99.23625, tilt=18.84045, azimuth=180.0 "
        "(modo explícito y automático idénticos)."
    )
    print(
        "Tolerancia aplicada y origen: atol=0.0, rtol=0.0 (igualdad exacta IEEE-754 con "
        "float_precision='round_trip'). En docs/tolerancias.md las 5 magnitudes S2 Poa_* "
        "figuran como 'pendiente / pendiente' y mvp/meta.json solo declara csv_integrity 0/0."
    )
    print("Columnas omitidas (15/20): 14 de entrada S1 (F2-006) + TFeinman S3 (F2-009/F2-010).")
    print("Tabla de desviaciones por columna (8760 filas):")
    for rep in reports:
        status = "PASS" if rep.passed else "FAIL"
        print(
            f"  - {rep.column:18s} [{rep.unit:4s}] {status} | "
            f"atol={rep.atol:g} rtol={rep.rtol:g} | "
            f"max={rep.max_abs_dev:.17g} mean={rep.mean_abs_dev:.17g} "
            f"worst_row={rep.worst_row} ({rep.worst_time}) "
            f"mismatches={rep.mismatch_count} non_finite={rep.non_finite_count} "
            f"zero_mask_eq={rep.zero_count_match}"
        )

    failing = [rep for rep in reports if not rep.passed]
    assert not failing and comparison.passed, (
        "POA column parity failed without relaxing tolerances:\n"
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


def test_poa_parity_comparator_rejects_discrepancy_and_reports_worst_row() -> None:
    """Verify the strict comparator rejects perturbations and reports max, mean, and worst row."""
    reference = _load_legacy_g_reference(MVP_G_CSV)
    weather_input = validate_tmy_weather(TMY_RAW_CSV)
    candidate = calculate_poa(
        weather_input,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=MVP_TILT_DEG,
        azimuth=MVP_AZIMUTH_DEG,
    )
    candidate.iloc[493, candidate.columns.get_loc("Poa_global")] += 0.5

    tolerances = _build_strict_poa_tolerances()
    comparison, reports = _evaluate_poa_columns(
        reference=reference,
        candidate=candidate,
        tolerances=tolerances,
    )

    assert not comparison.passed
    by_col = {rep.column: rep for rep in reports}
    global_report = by_col["Poa_global"]
    assert not global_report.passed
    assert global_report.worst_row == 493
    assert math.isclose(global_report.max_abs_dev, 0.5, rel_tol=0.0, abs_tol=1e-12)
    assert math.isclose(
        global_report.mean_abs_dev,
        0.5 / TMY_EXPECTED_ROWS,
        rel_tol=0.0,
        abs_tol=1e-12,
    )
    assert global_report.mismatch_count == 1
    assert all(rep.passed for name, rep in by_col.items() if name != "Poa_global")

    wrong_orientation = calculate_poa(
        weather_input,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=30.0,
        azimuth=90.0,
    )
    wrong_comp, wrong_reports = _evaluate_poa_columns(
        reference=reference,
        candidate=wrong_orientation,
        tolerances=tolerances,
    )
    assert not wrong_comp.passed
    assert all(not rep.passed for rep in wrong_reports)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
