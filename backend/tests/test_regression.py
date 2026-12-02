import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from sunergy.compatibility import LegacyIVCaseResult, LegacyIVResponse
from sunergy.fetcher import normalize_legacy_iv_input
from sunergy.regression import (
    Artifact,
    CaptureManifest,
    ComparisonOutput,
    ComparisonResult,
    QuantitySeries,
    QuantityTolerance,
    compare_outputs,
)
from sunergy.replay import compare_iv_reference

ROOT = Path(__file__).resolve().parents[2]


def output(values: list[float], *, unit: str = "A") -> ComparisonOutput:
    # All numbers in these tests are synthetic comparator examples, never golden outputs.
    return ComparisonOutput(
        identifiers=[f"point-{index}" for index in range(len(values))],
        quantities={"current": QuantitySeries(unit=unit, values=values)},
    )


def tolerances() -> dict[str, QuantityTolerance]:
    return {
        "current": QuantityTolerance(
            unit="A",
            absolute=1e-8,
            relative=1e-7,
            rationale="Synthetic plumbing-test threshold only",
        )
    }


def test_quantity_comparison_checks_zero_and_relative_error() -> None:
    within = compare_outputs(output([0, 8]), output([1e-9, 8.0000001]), tolerances())
    assert within.passed and within.problems == []
    assert len(within.tolerated_deviations) == 2
    outside = compare_outputs(output([0, 8]), output([1e-6, 8.01]), tolerances())
    assert not outside.passed and len(outside.problems) == 2
    assert outside.tolerated_deviations == []


def test_tolerance_is_additive_and_scaled_to_reference() -> None:
    threshold = {
        "current": QuantityTolerance(
            unit="A", absolute=0.75, relative=0.005, rationale="Synthetic formula boundary example"
        )
    }
    within = compare_outputs(output([100]), output([101.25]), threshold)
    assert within.passed and within.problems == []
    assert len(within.tolerated_deviations) == 1
    assert not compare_outputs(output([100]), output([101.26]), threshold).passed


def test_structure_units_and_threshold_coverage_are_exact() -> None:
    reference = output([1, 2])
    reordered = output([1, 2])
    reordered.identifiers.reverse()
    assert (
        "identifiers/order differ" in compare_outputs(reference, reordered, tolerances()).problems
    )
    assert (
        "current: units differ"
        in compare_outputs(reference, output([1, 2], unit="mA"), tolerances()).problems
    )
    differences = compare_outputs(reference, output([1]), tolerances()).problems
    assert (
        "identifiers/order differ" in differences and "current: record count differs" in differences
    )
    assert "tolerance quantity names differ" in compare_outputs(reference, reference, {}).problems


def test_missing_quantities_and_nonfinite_values_fail() -> None:
    reference = output([1])
    candidate = ComparisonOutput(
        identifiers=["point-0"], quantities={"voltage": QuantitySeries(unit="V", values=[1])}
    )
    assert "quantity names differ" in compare_outputs(reference, candidate, tolerances()).problems
    with pytest.raises(ValidationError):
        output([float("inf")])
    with pytest.raises(ValidationError):
        ComparisonOutput(identifiers=["a", "b"], quantities=reference.quantities)


def test_missing_capture_and_unsafe_artifact_cannot_be_accepted() -> None:
    with pytest.raises(ValidationError):
        CaptureManifest.model_validate({"status": "missing_reference_outputs"})
    with pytest.raises(ValidationError):
        Artifact(path="../private.csv", sha256="a" * 64, provenance="synthetic")


def test_exact_match_reports_no_problems_or_tolerated_deviations() -> None:
    result = compare_outputs(output([0, 8]), output([0, 8]), tolerances())
    assert result.passed is True
    assert result.problems == []
    assert result.tolerated_deviations == []


def test_tolerated_deviation_reported_without_failing_and_out_of_tolerance_fails() -> None:
    within = compare_outputs(output([0.0, 10.0]), output([1e-9, 10.0 + 5e-7]), tolerances())
    assert within.passed is True
    assert within.problems == []
    assert len(within.tolerated_deviations) == 2

    zero_ref = within.tolerated_deviations[0]
    assert zero_ref.quantity == "current"
    assert zero_ref.record_id == "point-0"
    assert zero_ref.index == 0
    assert zero_ref.unit == "A"
    assert zero_ref.expected == 0.0
    assert zero_ref.actual == 1e-9
    assert zero_ref.absolute_deviation == pytest.approx(1e-9, abs=0, rel=1e-12)
    assert zero_ref.relative_deviation is None
    assert zero_ref.tolerance_absolute == 1e-8
    assert zero_ref.tolerance_relative == 1e-7
    assert zero_ref.tolerance_limit == pytest.approx(1e-8, abs=0, rel=1e-12)

    nonzero_ref = within.tolerated_deviations[1]
    assert nonzero_ref.quantity == "current"
    assert nonzero_ref.record_id == "point-1"
    assert nonzero_ref.index == 1
    assert nonzero_ref.unit == "A"
    assert nonzero_ref.expected == 10.0
    assert nonzero_ref.actual == 10.0 + 5e-7
    expected_abs_diff = abs((10.0 + 5e-7) - 10.0)
    assert nonzero_ref.absolute_deviation == expected_abs_diff
    assert nonzero_ref.relative_deviation == expected_abs_diff / 10.0
    assert nonzero_ref.tolerance_absolute == 1e-8
    assert nonzero_ref.tolerance_relative == 1e-7
    assert nonzero_ref.tolerance_limit == pytest.approx(1e-8 + 1e-6, abs=0, rel=1e-12)

    outside = compare_outputs(output([10.0]), output([10.01]), tolerances())
    assert outside.passed is False
    assert len(outside.problems) == 1
    assert outside.tolerated_deviations == []

    mixed = compare_outputs(output([10.0, 10.0]), output([10.0 + 5e-7, 10.01]), tolerances())
    assert mixed.passed is False
    assert len(mixed.problems) == 1
    assert len(mixed.tolerated_deviations) == 1


def test_compare_iv_reference_reports_tolerated_deviation_and_fails_outside() -> None:
    capture_dir = ROOT / "tests/fixtures/legacy/iv_r/captured"
    manifest = CaptureManifest.model_validate_json(
        (capture_dir / "manifest.json").read_text("utf-8")
    )
    raw_inputs = json.loads((capture_dir / "inputs.json").read_text("utf-8"))
    reference = json.loads((capture_dir / "outputs.json").read_text("utf-8"))
    request = normalize_legacy_iv_input(raw_inputs)

    base_response = LegacyIVResponse(
        supplied_module=request.module,
        supplied_cases=request.cases,
        source_record=request.source_record,
        effective_assumptions={"source": "synthetic-fixture-copy"},
        fit_parameters=reference["fit_parameters"],
        fit_inputs=reference["fit_inputs"],
        cases=[
            LegacyIVCaseResult(
                condition_id=case["condition_id"],
                desoto_inputs=case["desoto_inputs"],
                desoto_parameters=case["desoto_parameters"],
                singlediode=case["singlediode"],
                voltage_v=case["voltage"],
                current_a=case["current"],
            )
            for case in reference["cases"]
        ],
        table_columns=reference["table"]["columns"],
        table_records=reference["table"]["records"],
    )

    within_response = base_response.model_copy(deep=True)
    within_response.cases[0].current_a[0] += 1e-10
    within = compare_iv_reference(reference, within_response, manifest)
    assert within.passed is True
    assert within.problems == []
    assert len(within.tolerated_deviations) == 1
    deviation = within.tolerated_deviations[0]
    condition_id = reference["cases"][0]["condition_id"]
    assert deviation.quantity == f"case[0]/{condition_id}/current"
    assert deviation.index == 0
    assert deviation.unit == "A"
    assert deviation.tolerance_absolute == 1e-9
    assert deviation.tolerance_relative == 1e-9

    outside_response = base_response.model_copy(deep=True)
    outside_response.cases[0].current_a[0] += 1e-3
    outside = compare_iv_reference(reference, outside_response, manifest)
    assert outside.passed is False
    assert len(outside.problems) == 1
    assert outside.tolerated_deviations == []


def test_replay_backend_prints_and_records_tolerated_deviations(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    spec = importlib.util.spec_from_file_location(
        "replay_backend_script", ROOT / "scripts/replay_backend.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    manifest_path = ROOT / "tests/fixtures/legacy/iv_r/captured/manifest.json"
    fake_result = SimpleNamespace(cases=[SimpleNamespace(voltage_v=[0.0, 1.0])])

    within_comparison = compare_outputs(output([8.0]), output([8.0 + 1e-9]), tolerances())
    assert within_comparison.passed is True
    monkeypatch.setattr(
        module, "replay_iv_capture", lambda root, path: (fake_result, within_comparison)
    )

    report_ok = tmp_path / "report_ok.json"
    module.main(["--manifest", str(manifest_path), "--report", str(report_ok)])
    captured_ok = capsys.readouterr()
    assert "[tolerada]" in captured_ok.err
    assert "current[0]" in captured_ok.err
    parsed_stdout = json.loads(captured_ok.out)
    parsed_report = json.loads(report_ok.read_text("utf-8"))
    assert parsed_stdout == parsed_report
    assert parsed_report[0]["passed"] is True
    assert parsed_report[0]["verdict"] == "APTO"
    assert parsed_report[0]["differences"] == []
    assert len(parsed_report[0]["tolerated_deviations"]) == 1
    assert parsed_report[0]["tolerated_deviations"][0]["quantity"] == "current"

    outside_comparison = ComparisonResult(
        problems=["current[0]: 9.0 != reference 8.0"],
        tolerated_deviations=[],
    )
    monkeypatch.setattr(
        module, "replay_iv_capture", lambda root, path: (fake_result, outside_comparison)
    )

    report_fail = tmp_path / "report_fail.json"
    with pytest.raises(SystemExit) as exc_info:
        module.main(["--manifest", str(manifest_path), "--report", str(report_fail)])
    assert exc_info.value.code == 1
    captured_fail = capsys.readouterr()
    parsed_fail = json.loads(captured_fail.out)
    assert parsed_fail == json.loads(report_fail.read_text("utf-8"))
    assert parsed_fail[0]["passed"] is False
    assert parsed_fail[0]["verdict"] == "NO APTO"
    assert parsed_fail[0]["differences"] == ["current[0]: 9.0 != reference 8.0"]


def test_tolerated_deviation_handles_subnormal_reference_relative_overflow(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = compare_outputs(output([5e-324]), output([1e-10]), tolerances())
    assert result.passed is True
    assert result.problems == []
    assert len(result.tolerated_deviations) == 1
    deviation = result.tolerated_deviations[0]
    assert deviation.expected == 5e-324
    assert deviation.actual == 1e-10
    assert deviation.absolute_deviation == pytest.approx(1e-10, abs=0, rel=1e-12)
    assert deviation.relative_deviation is None

    spec = importlib.util.spec_from_file_location(
        "replay_backend_script", ROOT / "scripts/replay_backend.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    formatted = module.format_tolerated_deviation("synthetic", deviation)
    assert "desv_rel=N/A (non-finite)" in formatted
    assert "expected=0" not in formatted

    manifest_path = ROOT / "tests/fixtures/legacy/iv_r/captured/manifest.json"
    fake_result = SimpleNamespace(cases=[SimpleNamespace(voltage_v=[0.0])])
    monkeypatch.setattr(module, "replay_iv_capture", lambda root, path: (fake_result, result))
    report = tmp_path / "overflow_report.json"
    module.main(["--manifest", str(manifest_path), "--report", str(report)])
    captured = capsys.readouterr()
    assert "desv_rel=N/A (non-finite)" in captured.err
    parsed = json.loads(captured.out)
    assert parsed[0]["verdict"] == "APTO"
    assert parsed[0]["tolerated_deviations"][0]["relative_deviation"] is None


def test_compare_outputs_pairs_deviations_by_identifier_not_position() -> None:
    reference = ComparisonOutput(
        identifiers=["a", "b"],
        quantities={"current": QuantitySeries(unit="A", values=[1.0, 2.0])},
    )
    reordered = ComparisonOutput(
        identifiers=["b", "a"],
        quantities={"current": QuantitySeries(unit="A", values=[2.0 + 1e-9, 1.0])},
    )
    reordered_result = compare_outputs(reference, reordered, tolerances())
    assert reordered_result.passed is False
    assert "identifiers/order differ" in reordered_result.problems
    assert len(reordered_result.tolerated_deviations) == 1
    deviation = reordered_result.tolerated_deviations[0]
    assert deviation.record_id == "b"
    assert deviation.index == 1
    assert deviation.expected == 2.0
    assert deviation.actual == 2.0 + 1e-9

    missing_id = ComparisonOutput(
        identifiers=["a", "c"],
        quantities={"current": QuantitySeries(unit="A", values=[1.0, 2.0 + 1e-9])},
    )
    missing_result = compare_outputs(reference, missing_id, tolerances())
    assert missing_result.passed is False
    assert "identifiers/order differ" in missing_result.problems
    assert missing_result.tolerated_deviations == []
