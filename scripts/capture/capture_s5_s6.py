#!/usr/bin/env python3
"""Capture the Temixco S5/S6 legacy callbacks without importing the Dash app."""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import platform
import tempfile
import warnings
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from hashlib import sha256
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from traceback import extract_tb
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/fixtures/legacy"
HELPERS = ROOT / "legacy/Input_File_DIV_Mac_Informe.py"
PANEL = ROOT / "legacy/GIU_Final_Presetacion.py"
MVP = FIXTURES / "mvp/meta.json"
HOURLY = FIXTURES / "mvp/PE_2019_8760.csv"
SELECTION = [1]
MONTHS = [1, 12]
YEAR_LABEL = "Año 2019 [Horas: 8760]"


def artifact(path: Path, provenance: str, destination: Path | None = None) -> dict[str, str]:
    return {
        "path": (destination or path).relative_to(ROOT).as_posix(),
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "provenance": provenance,
    }


def read_tree(path: Path) -> ast.Module:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="invalid escape sequence", category=SyntaxWarning)
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def load_functions(
    tree: ast.Module, path: Path, lines: dict[str, int], namespace: dict[str, Any]
) -> None:
    definitions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and lines.get(node.name) == node.lineno
    ]
    if {node.name for node in definitions} != lines.keys():
        raise ValueError(f"Expected frozen legacy functions in {path}")
    for node in definitions:
        node.decorator_list = []
    code = compile(ast.Module(body=list(definitions), type_ignores=[]), str(path), "exec")
    exec(code, namespace)


@contextmanager
def working_directory(path: Path) -> Iterator[None]:
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def table_csv(path: Path, frame: Any) -> dict[str, Any]:
    frame.to_csv(path, index=False)
    return {"rows": len(frame), "columns": frame.columns.tolist()}


def electric_parameters(
    panel: dict[str, Any],
    method: str,
    *,
    selection: list[int] = SELECTION,
    data: list[dict[str, float]] | None = None,
    irradiance: float | None = None,
    temperature: float | None = None,
) -> tuple[Any, ...]:
    result: tuple[Any, ...] = panel["electric_parameters"](
        [str(HOURLY)],
        [],
        selection,
        None,
        method,
        YEAR_LABEL,
        MONTHS,
        data or [],
        irradiance,
        temperature,
        "SELEC",
        *([None] * 13),
        [],
        [],
    )
    return result


def table_component(tables: Any) -> Any:
    return tables[0].children[1].children


def figure_shape(figure: Any) -> dict[str, Any]:
    return {
        "traces": [
            {"name": trace.name, "mode": trace.mode, "points": len(trace.x)}
            for trace in figure.data
        ],
    }


def capture_branch(
    directory: Path, method: str, result: tuple[Any, ...], pd: Any
) -> dict[str, dict[str, Any]]:
    figure = result[4]
    table = table_component(result[11])
    columns = [column["id"] for column in table.columns]
    table_name, figure_name = f"{method}_table.csv", f"{method}_figure.json"
    frame = pd.DataFrame.from_records(table.data, columns=columns)
    shape = table_csv(directory / table_name, frame)
    (directory / figure_name).write_text(figure.to_json() + "\n", encoding="utf-8")
    return {table_name: shape, figure_name: figure_shape(figure)}


def probe_ci(workbook: Path, helpers: dict[str, Any], panel: dict[str, Any]) -> None:
    """Exercise measurement branches in memory and report shapes only."""
    pd = helpers["pd"]
    csv = workbook.with_suffix(".csv")
    read_excel, read_csv = pd.read_excel, pd.read_csv
    info = read_excel(workbook, sheet_name="Info", nrows=1).iloc[0]
    irradiance = float(info["Irrad1"])
    temperature = (float(info["Temp1"]) + float(info["Temp2"])) / 2
    print(
        "CI inputs: Uploaded_.xlsx, Info worksheet, Excel row 2, Irrad1 (W/m²) "
        "and mean(Temp1, Temp2) (°C)"
    )

    load_functions(
        read_tree(HELPERS),
        HELPERS,
        {
            "IV_CI": 5607,
            "IV_sim": 5771,
            "IV_CI_cor": 5819,
            "Rs_e": 7080,
            "find_k_sweep": 7177,
            "Temperature_coeffs": 7214,
            "linear_fit": 7294,
            "correction_IV": 7304,
            "correction_IV_s": 7609,
            "minimos": 7803,
            "minimos_s": 7974,
        },
        helpers,
    )
    panel["input"] = SimpleNamespace(**helpers)
    load_functions(read_tree(PANEL), PANEL, {"IV_Corrct": 3791}, panel)

    with (
        patch.object(
            pd,
            "read_excel",
            side_effect=lambda path, *args, **kwargs: read_excel(
                workbook if path == "Uploaded_.xlsx" else path, *args, **kwargs
            ),
        ),
        patch.object(
            pd,
            "read_csv",
            side_effect=lambda path, *args, **kwargs: read_csv(
                csv if path == "Uploaded_.csv" else path, *args, **kwargs
            ),
        ),
    ):
        for selection, correction in (
            ([1], None),
            ([1, 2], None),
            ([1], "M2"),
            ([1], "M2N"),
        ):
            label = f"CI {selection} {correction or 'uncorrected'}"
            try:
                # The legacy correction routines print intermediate measurement values.
                with (
                    redirect_stdout(io.StringIO()),
                    redirect_stderr(io.StringIO()),
                    warnings.catch_warnings(),
                ):
                    warnings.simplefilter("ignore")
                    if correction is None:
                        result = electric_parameters(
                            panel,
                            "CI",
                            selection=selection,
                            irradiance=irradiance,
                            temperature=temperature,
                        )
                        figure, tables = result[4], result[11]
                    else:
                        result = panel["IV_Corrct"](
                            [1],
                            "SELEC",
                            [str(HOURLY)],
                            [],
                            *([None] * 13),
                            irradiance,
                            temperature,
                            "CI",
                            correction,
                            "Promedio",
                            "Medidos",
                        )
                        figure, tables = result[2], result[4]
            except Exception as error:
                legacy_frames = [
                    frame
                    for frame in extract_tb(error.__traceback__)
                    if frame.filename in (str(HELPERS), str(PANEL))
                ]
                location = ""
                if legacy_frames:
                    frame = legacy_frames[-1]
                    location = f" at {Path(frame.filename).name}:{frame.lineno} ({frame.name})"
                detail = f": {error}" if isinstance(error, (KeyError, ValueError)) else ""
                print(f"{label}: {type(error).__name__}{location}{detail}")
                continue
            if not tables:
                print(f"{label}: callback returned no table")
                continue
            table = table_component(tables)
            traces = figure_shape(figure)["traces"]
            print(
                f"{label}: {len(table.data)} rows x {len(table.columns)} columns, "
                f"{len(traces)} traces, {sum(trace['points'] for trace in traces)} points "
                "(in memory only)"
            )


def finish_boundary(
    directory: Path,
    common: dict[str, Any],
    entrypoint: str,
    detail: dict[str, Any],
    shapes: dict[str, dict[str, Any]],
    *,
    verify: bool,
) -> None:
    if not shapes:
        return
    name = directory.name
    destination = FIXTURES / name
    outputs = [
        artifact(directory / filename, entrypoint, destination / filename) for filename in shapes
    ]
    manifest = {
        **common,
        "capture_id": f"legacy-mvp-{name}-temixco-v1",
        "entrypoint": entrypoint,
        "outputs": outputs,
        "model_solver_grid": {
            **common["model_solver_grid"],
            **detail,
            "output_shapes": shapes,
        },
    }
    if verify:
        reference = json.loads((destination / "meta.json").read_text(encoding="utf-8"))
        manifests_match = all(
            value == reference[key] for key, value in manifest.items() if key != "captured_at"
        )
        if not manifests_match:
            raise ValueError(f"Capture metadata differs for {name}")
        for output in outputs:
            filename = Path(output["path"]).name
            if (directory / filename).read_bytes() != (ROOT / output["path"]).read_bytes():
                raise ValueError(f"Capture differs for {output['path']}")
        print(f"{name}: {len(outputs)} outputs byte-identical to fixtures")
    else:
        metadata = json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False)
        (directory / "meta.json").write_text(metadata + "\n", encoding="utf-8")
        directory.rename(destination)
    for filename, shape in shapes.items():
        if "rows" in shape:
            summary = f"{shape['rows']} rows x {len(shape['columns'])} columns"
        else:
            counts = [trace["points"] for trace in shape["traces"]]
            summary = f"{len(counts)} traces, {sum(counts)} points, per trace: {counts}"
        print(f"{name}/{filename}: {summary}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Compare against existing fixtures")
    parser.add_argument(
        "--ci-workbook", type=Path, help="Probe CI with a read-only source workbook"
    )
    args = parser.parse_args()
    workbook = args.ci_workbook.resolve(strict=True) if args.ci_workbook else None
    for name in ("s5", "s6"):
        destination = FIXTURES / name
        if not args.verify and (destination.exists() or destination.is_symlink()):
            raise FileExistsError(f"Capture requires a new destination: {destination}")

    packages = ("pvlib", "numpy", "pandas", "scipy", "plotly", "dash", "NREL-PySAM")
    dependencies = {name: version(name) for name in packages}
    if dependencies["pvlib"] != "0.15.0":
        raise ValueError("This capture requires pvlib 0.15.0")

    mvp = json.loads(MVP.read_text(encoding="utf-8"))
    sources = [
        artifact(path, "Frozen legacy definitions loaded by AST") for path in (HELPERS, PANEL)
    ]
    hourly = artifact(HOURLY, "S4 Temixco F0-003 hourly PE output")
    expected = {item["path"]: item["sha256"] for item in mvp["source_files"] + mvp["outputs"]}
    for item in [*sources, hourly]:
        if item["sha256"] != expected[item["path"]]:
            raise ValueError(f"MVP digest mismatch for {item['path']}")

    pd = import_module("pandas")
    np = import_module("numpy")
    dash = import_module("dash")
    helpers: dict[str, Any] = {
        "pd": pd,
        "np": np,
        "pvlib": import_module("pvlib"),
        "go": import_module("plotly.graph_objects"),
        "constants": import_module("scipy.constants"),
        "html": dash.html,
        "dash_table": dash.dash_table,
    }
    load_functions(
        read_tree(HELPERS),
        HELPERS,
        {
            "Placa_Prueba": 982,
            "df_creator_1": 1207,
            "resume_df": 3100,
            "table_IV": 4161,
            "IV_R": 4268,
            "IV_R_VE": 4566,
            "resume_IV": 4675,
            "table_final_IV": 6869,
        },
        helpers,
    )
    tree = read_tree(PANEL)
    panel = {**helpers, "input": SimpleNamespace(**helpers)}
    load_functions(tree, PANEL, {"electric_parameters": 4182}, panel)
    cases = next(
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "cases" for target in node.targets)
    )
    ve_rows = [
        {"irradiancia": float(irr), "temperatura": float(temp)}
        for irr, temp in ast.literal_eval(cases)
    ]

    common = {
        "kind": "capture",
        "captured_at": datetime.now(UTC).isoformat(),
        "source_revision": mvp["source_revision"],
        "source_files": sources,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "dependencies": dependencies,
        "dependency_lock": artifact(
            ROOT / "uv.lock", "SUNERGY validation lock; legacy capture versions listed separately"
        ),
        "inputs": [artifact(MVP, "F0-003 source and upstream capture provenance"), hourly],
        "catalog_snapshot": None,
        "weather_snapshot": mvp["weather_snapshot"],
        "measurement_snapshot": None,
        "units_and_coefficients": {
            "conditions": "Irradiance in W/m² and cell temperature in °C; legacy labels retained",
            "electrical": "Voltage in V, current in A, module power in W",
        },
        "time_convention": mvp["time_convention"],
        "model_solver_grid": {
            "wrapper": artifact(Path(__file__).resolve(), "AST capture runner"),
            "mvp_configuration": mvp["model_solver_grid"]["mvp_configuration"],
            "thermal_selection": SELECTION,
            "month_range_inclusive": MONTHS,
            "year_label": YEAR_LABEL,
            "module_mode": "SELEC",
            "modules": 1,
            "correction": [],
            "filter": "Month in range; replace zeros with NaN; then drop rows with any NaN",
        },
        "random_seed": None,
        "randomness_notes": "No random sampling in the captured S5/S6 paths",
        "capture_method": (
            "AST load of hash-checked legacy function bodies without decorators or Dash startup; "
            "serialize S5 DataFrames, S6 Dash table records and returned Plotly figures"
        ),
        "tolerances": {
            "artifact_integrity": {
                "unit": "byte",
                "absolute": 0,
                "relative": 0,
                "rationale": "Compare repeat captures byte for byte in the same runtime",
            },
        },
        "review_status": "Independent cross-arm review and comparison against replacement pending",
    }
    print(f"Python {platform.python_version()}, {dependencies}")
    with tempfile.TemporaryDirectory(dir=FIXTURES, prefix=".s5-s6-") as staging:
        stage = Path(staging)
        s5, s6 = stage / "s5", stage / "s6"
        s5.mkdir()
        s6.mkdir()
        with working_directory(stage):
            (frame,) = helpers["df_creator_1"]([str(HOURLY)], SELECTION)
            if YEAR_LABEL != f"Año {frame.index.year.unique()[0]} [Horas: {len(frame)}]":
                raise ValueError("Unexpected MVP year or number of hourly rows")
            selected = (
                frame[frame["Month"].isin(range(MONTHS[0], MONTHS[1] + 1))]
                .replace(0, np.nan)
                .dropna(how="any")
            )
            common["model_solver_grid"].update(hourly_rows=len(frame), filtered_rows=len(selected))
            print(f"Hourly rows: {len(frame)}, after legacy filter: {len(selected)}")
            s5_shapes = {
                f"{name}.csv": table_csv(s5 / f"{name}.csv", helpers[name](SELECTION, selected))
                for name in ("resume_df", "resume_IV")
            }
            s6_shapes = {}
            errors = []
            for method, data in (("PE", []), ("VE", ve_rows)):
                try:
                    result = electric_parameters(panel, method, data=data)
                except Exception as error:
                    errors.append(f"{method}: {type(error).__name__}: {error}")
                else:
                    s6_shapes.update(capture_branch(s6, method, result, pd))
            for message in errors:
                print(message)
        finish_boundary(
            s5,
            common,
            "resume_df and resume_IV, selection [1]",
            {},
            s5_shapes,
            verify=args.verify,
        )
        finish_boundary(
            s6,
            common,
            "electric_parameters, selection [1], PE/VE callbacks at lines 4309/4320",
            {
                "ve_gui_default_rows": ve_rows,
                "solver": "fit_cec_sam; calcparams_desoto; singlediode and i_from_v (lambertw)",
                "grid": "100 voltages per simulated curve from zero to open-circuit voltage",
                "gamma_pmp_percent_per_c": {"PE": -0.34, "VE": -0.36},
                "blocked_branches": errors,
            },
            s6_shapes,
            verify=args.verify,
        )
        if workbook is not None:
            with working_directory(stage):
                probe_ci(workbook, helpers, panel)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
