"""Replay independently captured IV_R and thermal cases against the modern backend, offline."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sunergy.regression import CaptureManifest, ToleratedDeviation
from sunergy.replay import iv_capture_names, replay_iv_capture, replay_thermal_capture

ROOT = Path(__file__).resolve().parents[1]


def format_tolerated_deviation(manifest_label: str, deviation: ToleratedDeviation) -> str:
    """Format one within-tolerance deviation as a single citable line."""
    if deviation.relative_deviation is None:
        relative_text = "N/A (expected=0)" if deviation.expected == 0 else "N/A (non-finite)"
    else:
        relative_text = f"{deviation.relative_deviation:.6e}"
    return (
        f"[tolerada] {manifest_label} | {deviation.quantity}[{deviation.index}] "
        f"({deviation.record_id}): obtenido={deviation.actual!r} {deviation.unit}, "
        f"esperado={deviation.expected!r} {deviation.unit}, "
        f"desv_abs={deviation.absolute_deviation:.6e} {deviation.unit}, "
        f"desv_rel={relative_text}, "
        f"tolerancia(atol={deviation.tolerance_absolute:.6e} {deviation.unit}, "
        f"rtol={deviation.tolerance_relative:.6e}, "
        f"limite={deviation.tolerance_limit:.6e} {deviation.unit})"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, action="append")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    manifests = args.manifest or [
        *(
            ROOT / "tests/fixtures/legacy/iv_r" / name / "manifest.json"
            for name in iv_capture_names()
        ),
        ROOT / "tests/fixtures/legacy/thermal/captured/manifest.json",
    ]
    results: list[dict[str, Any]] = []
    for path in manifests:
        path = path.resolve()
        manifest_label = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        manifest = CaptureManifest.model_validate_json(path.read_text(encoding="utf-8"))
        if manifest.entrypoint.startswith("Input_File_DIV_Mac_Informe.Temperature_feinman"):
            responses, comparison = replay_thermal_capture(ROOT, path)
            entry: dict[str, Any] = {
                "manifest": manifest_label,
                "cases": len(responses),
                "points": sum(len(response.temperature_c) for response in responses),
                "passed": comparison.passed,
                "verdict": "APTO" if comparison.passed else "NO APTO",
                "differences": comparison.problems,
                "tolerated_deviations": [
                    deviation.model_dump() for deviation in comparison.tolerated_deviations
                ],
            }
        else:
            result, comparison = replay_iv_capture(ROOT, path)
            entry = {
                "manifest": manifest_label,
                "cases": len(result.cases),
                "curve_points": sum(len(case.voltage_v) for case in result.cases),
                "passed": comparison.passed,
                "verdict": "APTO" if comparison.passed else "NO APTO",
                "differences": comparison.problems,
                "tolerated_deviations": [
                    deviation.model_dump() for deviation in comparison.tolerated_deviations
                ],
            }
        for deviation in comparison.tolerated_deviations:
            print(format_tolerated_deviation(manifest_label, deviation), file=sys.stderr)
        results.append(entry)
    report = json.dumps(results, indent=2)
    print(report)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report + "\n", encoding="utf-8")
    if any(not entry["passed"] for entry in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
