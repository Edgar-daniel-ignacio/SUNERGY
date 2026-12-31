"""Opt-in, same-runtime B-02 diagnostic. No UI startup, writes or new golden outputs.

Use exact frame equality for mixed rows (including timestamps, labels and column
order), and the project comparator for every I–V coordinate. Sharing the solver
and S3 input isolates the Python implementations. This is not a GIU capture.
"""

import ast
import csv
import json
import warnings
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib

from sunergy.electrical import calculate_electrical_series
from sunergy.iv import calculate_pe_iv
from sunergy.plate import build_cec_plate, parse_cec_csv_row, placa_to_c06
from sunergy.regression import ComparisonOutput, QuantitySeries, QuantityTolerance, compare_outputs
from sunergy.summary import build_summary

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests/fixtures/legacy"
MODELS = ("6MN6A270", "PL-SUNP-SPR-215")
# GIU_Final_Presetacion.py, render_content (two selected CEC rows)
FIELDS = (
    "Nameplate Pmax",
    "Nameplate Vpmax",
    "Nameplate Ipmax",
    "Nameplate Voc",
    "Nameplate Isc",
    "αIsc",
    "βVoc",
    "γPmax",
    "N_s",
    "Average NOCT",
)


def legacy_helpers(sources: list[dict[str, str]]) -> dict[str, Any]:
    source = ROOT / "legacy/Input_File_DIV_Mac_Informe.py"
    raw = source.read_bytes()
    hashes = {r["path"]: r["sha256"] for r in sources}
    if sha256(raw).hexdigest() != hashes[source.relative_to(ROOT).as_posix()]:
        raise ValueError("Unexpected legacy source")
    # Parse exactly the bytes checked above. Load only the inspected computation bodies.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="invalid escape sequence", category=SyntaxWarning)
        tree = ast.parse(raw, filename=str(source))
    namespace = dict(
        np=np,
        pd=pd,
        pvlib=pvlib,
        go=import_module("plotly.graph_objects"),
        constants=import_module("scipy.constants"),
    )
    import_module("capture.capture_s5_s6").load_functions(
        tree,
        source,
        {
            "Placa_D1": 1017,
            "Placa_D2": 1038,
            "PE": 1376,
            "PE_1": 2459,
            "resume_df": 3100,
            "resume_IV": 4675,
            "IV_R1": 4372,
            "IV_R2": 4471,
        },
        namespace,
    )
    return namespace


def coordinates(voltage: Any, current: Any) -> ComparisonOutput:
    return ComparisonOutput(
        identifiers=[str(i) for i in range(100)],
        quantities={
            "voltage": QuantitySeries(unit="V", values=list(voltage)),
            "current": QuantitySeries(unit="A", values=list(current)),
        },
    )


def main() -> None:
    weather = DATA / "mvp/g_2019_8760.csv"
    catalog = DATA / "cec/catalog.csv"
    manifest = json.loads((weather.parent / "meta.json").read_bytes())
    for path, record in (
        (weather, manifest["weather_snapshot"]),
        (catalog, json.loads((catalog.parent / "meta.json").read_bytes())),
    ):
        if sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"Digest mismatch for {path.name}")
    data = pd.read_csv(weather, index_col=0, parse_dates=[0]).rename_axis("Time")
    with catalog.open(encoding="utf-8", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["Model Number"] in MODELS]
    if tuple(r["Model Number"] for r in rows) != MODELS or len(data) != 8760:
        raise ValueError("Unexpected CEC model selection or annual input length")

    helpers = legacy_helpers(manifest["source_files"])
    expected = []
    for slot, row in enumerate(rows, start=1):
        plate = helpers[f"Placa_D{slot}"](*(float(row[key]) for key in FIELDS), row["Technology"])
        with np.errstate(divide="ignore", invalid="ignore"):
            series = helpers["PE" if slot == 1 else "PE_1"](plate, [data.copy()])["8760_2019"]
        daytime = series.replace(0, np.nan).dropna()
        extrema = helpers["resume_df"]([1], daytime)
        conditions = helpers["resume_IV"]([1], daytime)
        # GIU line 5535 crosses the table inputs. Use the plate and conditions
        # that the original figure actually uses for each module (B-02).
        figure, table = helpers[f"IV_R{slot}"](plate, conditions)
        expected.append((plate, series, extrema, conditions, figure, table))

    plates = tuple(build_cec_plate(parse_cec_csv_row(row)) for row in rows)
    annual = calculate_electrical_series(data, plates, combination="F")
    summary = build_summary(annual, combination="F")
    pe = calculate_pe_iv(
        plates[0], summary.resume, second_placa=plates[1], second_conditions=summary.resume2
    )
    if not len(annual.modules) == len(summary.modules) == len(pe.modules) == 2:
        raise ValueError("Expected exactly two modules through S4-S6")
    # Reproduce the specific crossed call so the test case must expose B-02.
    crossed = helpers["IV_R2"](expected[0][0], expected[0][3])[1]
    if crossed.equals(expected[1][-1]):
        raise ValueError("A crossed B-02 error table would be indistinguishable")
    exact = {
        name: QuantityTolerance(
            unit=unit, absolute=0, relative=0, rationale="Same runtime and grid"
        )
        for name, unit in (("voltage", "V"), ("current", "A"))
    }
    for i, (plate, series, extrema, conditions, figure, table) in enumerate(expected):
        # Both inputs are Mono-c-Si. The new contract canonicalizes this name.
        canonical = dict(plate, cell_type="monoSi")
        if plate["cell_type"] != "Mono-c-Si" or list(placa_to_c06(plates[i]).items()) != list(
            canonical.items()
        ):
            raise ValueError(f"Wrong CEC plate in slot {i + 1}")
        pd.testing.assert_frame_equal(series, annual.modules[i].frame, check_exact=True)
        pd.testing.assert_frame_equal(extrema, summary.modules[i].extrema_frame, check_exact=True)
        pd.testing.assert_frame_equal(conditions, summary.modules[i].resume, check_exact=True)
        module = pe.modules[i]
        pd.testing.assert_frame_equal(table, module.table_dataframe(), check_exact=True)
        if len(figure.data) != 10 or len(module.curves) != 5:
            raise ValueError("Expected five curves and five markers")
        for j, curve in enumerate(module.curves):
            line, marker = figure.data[2 * j : 2 * j + 2]
            if (
                line.name != curve.label
                or marker.name != f"Mpp {j + 1}"
                or not len(marker.x) == len(marker.y) == len(marker.customdata) == 1
                or (marker.x[0], marker.y[0], marker.customdata[0]) != curve.mpp_point
            ):
                raise ValueError(f"Label or peak mismatch for {MODELS[i]} curve {j + 1}")
            comparison = compare_outputs(
                coordinates(line.x, line.y), coordinates(curve.voltage_v, curve.current_a), exact
            )
            if not comparison.passed:
                raise ValueError(f"{MODELS[i]} curve {j + 1}: {comparison.problems[0]}")
        print(
            f"{MODELS[i]}: 8760 hourly rows, S5 extrema and conditions, "
            "5 x 100 I-V points, 5 MPPs and PE table matched"
        )
    print("Helper comparison only. The original GIU crosses table 2 inputs (B-02).")


if __name__ == "__main__":
    main()
