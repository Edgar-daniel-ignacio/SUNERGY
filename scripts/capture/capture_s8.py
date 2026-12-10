#!/usr/bin/env python3
"""Capture the Temixco S8 legacy callbacks without importing the Dash app or network."""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import platform
import random
import tempfile
import warnings
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from hashlib import sha256
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/fixtures/legacy"
HELPERS = ROOT / "legacy/Input_File_DIV_Mac_Informe.py"
PANEL = ROOT / "legacy/GIU_Final_Presetacion.py"
MVP = FIXTURES / "mvp/meta.json"
HOURLY = FIXTURES / "mvp/PE_2019_8760.csv"
TMY_META = FIXTURES / "tmy/raw/meta.json"
TMY_CSV = FIXTURES / "tmy/raw/tmy.csv"
SELECTION = [1]
MONTHS = [1, 12]
YEAR_LABEL = "Año 2019 [Horas: 8760]"
S8_COLUMNS = ("Pmax_F", "T_Feinman")
LEGACY_RANDOM_SEED = 0


def artifact(path: Path, provenance: str, destination: Path | None = None) -> dict[str, str]:
    """Build a portable repository-relative artifact descriptor with SHA-256 digest."""
    target = destination or path
    rel_path = (
        target.resolve().relative_to(ROOT.resolve()).as_posix()
        if target.resolve().is_relative_to(ROOT.resolve())
        else target.name
    )
    return {
        "path": rel_path,
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "provenance": provenance,
    }


def read_tree(path: Path) -> ast.Module:
    """Parse a frozen legacy source file into an AST without executing module top-level."""
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="invalid escape sequence", category=SyntaxWarning)
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def load_functions(
    tree: ast.Module, path: Path, lines: dict[str, int], namespace: dict[str, Any]
) -> None:
    """Compile and bind specific frozen legacy function definitions by exact def line number."""
    definitions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and lines.get(node.name) == node.lineno
    ]
    if {node.name for node in definitions} != set(lines):
        raise ValueError(f"Expected frozen legacy functions {sorted(lines)} in {path}")
    for node in definitions:
        node.decorator_list = []
    code = compile(ast.Module(body=list(definitions), type_ignores=[]), str(path), "exec")
    exec(code, namespace)


@contextmanager
def working_directory(path: Path) -> Iterator[None]:
    """Temporarily switch cwd to an isolated staging directory."""
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def collect_component_ids(node: Any) -> list[str]:
    """Collect component IDs recursively from a Dash component or tuple/list of components."""
    ids: list[str] = []
    stack: list[Any] = [node]
    while stack:
        current = stack.pop(0)
        if isinstance(current, (list, tuple)):
            stack[0:0] = list(current)
            continue
        comp_id = getattr(current, "id", None)
        if isinstance(comp_id, str):
            ids.append(comp_id)
        children = getattr(current, "children", None)
        if children is not None and not isinstance(children, (str, bytes)):
            stack[0:0] = [children]
    return ids


def figure_shape(figure: Any) -> dict[str, Any]:
    """Summarize Plotly figure traces (type, name, x/y counts) without inventing tolerances."""
    traces: list[dict[str, Any]] = []
    for trace in figure.data:
        x_vals = getattr(trace, "x", None)
        y_vals = getattr(trace, "y", None)
        traces.append(
            {
                "type": getattr(trace, "type", None),
                "name": getattr(trace, "name", None),
                "mode": getattr(trace, "mode", None),
                "x_points": len(x_vals) if x_vals is not None else 0,
                "y_points": len(y_vals) if y_vals is not None else 0,
            }
        )
    return {"traces": traces}


def verify_upstream_digests() -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]]]:
    """Check frozen legacy sources and upstream MVP/TMY inputs against recorded SHA-256."""
    mvp = json.loads(MVP.read_text(encoding="utf-8"))
    tmy_meta = json.loads(TMY_META.read_text(encoding="utf-8"))
    sources = [
        artifact(path, "Frozen legacy definitions loaded by AST") for path in (HELPERS, PANEL)
    ]
    hourly = artifact(HOURLY, "S4 Temixco F0-003 hourly PE output")
    tmy_input = artifact(TMY_CSV, "Frozen NSRDB PSM4 TMY weather baseline for Temixco")
    expected_mvp = {item["path"]: item["sha256"] for item in mvp["source_files"] + mvp["outputs"]}
    expected_tmy = {item["path"]: item["sha256"] for item in tmy_meta["outputs"]}
    for item in [*sources, hourly]:
        if item["sha256"] != expected_mvp[item["path"]]:
            raise ValueError(f"MVP digest mismatch for {item['path']}")
    if tmy_input["sha256"] != expected_tmy[tmy_input["path"]]:
        raise ValueError(f"TMY digest mismatch for {tmy_input['path']}")
    inputs = [
        artifact(MVP, "F0-003 source and upstream capture provenance"),
        hourly,
        tmy_input,
    ]
    return mvp, sources, inputs


def run_legacy_s8_capture(
    destination: Path,
    *,
    verify: bool,
) -> dict[str, dict[str, Any]]:
    """Execute frozen legacy S8 callbacks in an isolated directory and write/verify artifacts."""
    mvp, sources, inputs = verify_upstream_digests()
    packages = ("pandas", "numpy", "scipy", "plotly", "dash", "dash-bootstrap-components")
    dependencies = {name: version(name) for name in packages}

    pd = import_module("pandas")
    np = import_module("numpy")
    go = import_module("plotly.graph_objects")
    px = import_module("plotly.express")
    dash = import_module("dash")
    dbc = import_module("dash_bootstrap_components")

    helpers: dict[str, Any] = {
        "pd": pd,
        "np": np,
        "html": dash.html,
        "dcc": dash.dcc,
        "dbc": dbc,
    }
    load_functions(
        read_tree(HELPERS),
        HELPERS,
        {
            "df_creator_1": 1207,
            "column_Pe": 2898,
        },
        helpers,
    )

    panel_tree = read_tree(PANEL)
    panel: dict[str, Any] = {
        "pd": pd,
        "np": np,
        "go": go,
        "px": px,
        "html": dash.html,
        "dcc": dash.dcc,
        "dbc": dbc,
        "random": random,
        "input": SimpleNamespace(**helpers),
    }
    load_functions(
        panel_tree,
        PANEL,
        {
            "Data_Base_selector": 1460,
            "Graph_filter": 1494,
            "update_graph": 1568,
            "Voltaje_Corriente_Selector": 1742,
        },
        panel,
    )
    panel_iv_style: dict[str, Any] = {}
    load_functions(panel_tree, PANEL, {"Voltaje_Corriente_Selector": 1723}, panel_iv_style)

    shapes: dict[str, dict[str, Any]] = {}
    staging_parent = destination.parent if destination.parent.exists() else FIXTURES
    with tempfile.TemporaryDirectory(dir=staging_parent, prefix=".s8-") as staging:
        stage = Path(staging)
        out_dir = stage / "s8"
        out_dir.mkdir()

        with (
            working_directory(stage),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                db_selector_children = panel["Data_Base_selector"]("SELEC", [])
                db_selector_ids = collect_component_ids(db_selector_children)
                yr_opts, grafica_style, col_opts, yr_h_opts = panel["Graph_filter"](
                    [str(HOURLY)], [], "SELEC"
                )
                iv_selector_style = panel_iv_style["Voltaje_Corriente_Selector"](
                    [str(HOURLY)], [], yr_opts, ["Pmax_F"]
                )

                for column_name in S8_COLUMNS:
                    random.seed(LEGACY_RANDOM_SEED)
                    cluster_fig, hist_fig = panel["update_graph"](
                        [str(HOURLY)], [], yr_opts, [column_name], MONTHS
                    )
                    c_name = f"cluster_graph_{column_name}.json"
                    h_name = f"histogram_dist_{column_name}.json"
                    (out_dir / c_name).write_text(cluster_fig.to_json() + "\n", encoding="utf-8")
                    (out_dir / h_name).write_text(hist_fig.to_json() + "\n", encoding="utf-8")
                    shapes[c_name] = figure_shape(cluster_fig)
                    shapes[h_name] = figure_shape(hist_fig)

                vc_fig1, vc2_style, vc_fig2 = panel["Voltaje_Corriente_Selector"](
                    [str(HOURLY)], [], yr_h_opts[0], ["Pmax_F"], MONTHS, SELECTION
                )
                (out_dir / "volt_corr.json").write_text(vc_fig1.to_json() + "\n", encoding="utf-8")
                (out_dir / "volt_corr2.json").write_text(vc_fig2.to_json() + "\n", encoding="utf-8")
                shapes["volt_corr.json"] = figure_shape(vc_fig1)
                shapes["volt_corr2.json"] = figure_shape(vc_fig2)

        controls_payload: dict[str, Any] = {
            "mode": "SELEC",
            "thermal_selection": SELECTION,
            "month_range_inclusive": MONTHS,
            "data_base_selector_component_ids": db_selector_ids,
            "year_time_options": yr_opts,
            "grafica_style": grafica_style,
            "column_pe_options": col_opts,
            "column_pe_values": [item["value"] for item in col_opts],
            "year_time_h_options": yr_h_opts,
            "iv_selector_style": iv_selector_style,
            "volt_corr2_style": vc2_style,
            "dom_render_captured": False,
            "dom_render_blocker": (
                "No headless browser driver (Playwright/Selenium/psutil) available offline; "
                "captured from real frozen Dash legacy callbacks in memory only."
            ),
        }
        (out_dir / "s8_controls.json").write_text(
            json.dumps(controls_payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        shapes["s8_controls.json"] = {
            "column_count": len(col_opts),
            "year_options_count": len(yr_opts),
            "vi_year_options_count": len(yr_h_opts),
        }

        outputs = [
            artifact(out_dir / filename, "S8 legacy callback output", destination / filename)
            for filename in sorted(shapes)
        ]
        manifest: dict[str, Any] = {
            "kind": "capture",
            "capture_id": "legacy-mvp-s8-temixco-v1",
            "captured_at": datetime.now(UTC).isoformat(),
            "source_revision": mvp["source_revision"],
            "source_files": sources,
            "entrypoint": (
                "GIU_Final_Presetacion.py callbacks Data_Base_selector, Graph_filter, "
                "update_graph, Voltaje_Corriente_Selector (selection [1], SELEC, PE)"
            ),
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "dependencies": dependencies,
            "dependency_lock": artifact(
                ROOT / "uv.lock",
                "SUNERGY validation lock; capture runtime package versions recorded above",
            ),
            "inputs": inputs,
            "outputs": outputs,
            "catalog_snapshot": None,
            "weather_snapshot": mvp["weather_snapshot"],
            "measurement_snapshot": None,
            "units_and_coefficients": {
                "Poa_global": "W/m2",
                "Gamma_F": "V^2",
                "Isc0_F": "A",
                "Voc_F": "V",
                "Imax_F": "A",
                "Vmax_F": "V",
                "Pmax_F": "W",
                "T_Feinman": "degC",
                "AF": "V",
                "Time": "ISO-8601 fixed-offset timestamp (Etc/GMT+6 / -06:00)",
            },
            "time_convention": mvp["time_convention"],
            "model_solver_grid": {
                "wrapper": artifact(Path(__file__).resolve(), "AST S8 legacy callback runner"),
                "mvp_configuration": mvp["model_solver_grid"]["mvp_configuration"],
                "thermal_selection": SELECTION,
                "month_range_inclusive": MONTHS,
                "year_label": YEAR_LABEL,
                "module_mode": "SELEC",
                "modules": 1,
                "captured_columns": list(S8_COLUMNS),
                "dom_render_captured": False,
                "output_shapes": shapes,
            },
            "random_seed": LEGACY_RANDOM_SEED,
            "randomness_notes": (
                "random.seed(0) sets marker opacity=random.uniform(0.5, 1) in legacy "
                "update_graph; all plotted x/y coordinates, histogram values, and dropdown "
                "options are deterministic."
            ),
            "capture_method": (
                "AST load of hash-checked frozen legacy S8 callback bodies without decorators, "
                "Dash server startup, network, secrets, or browser DOM; serialize returned "
                "control states and Plotly figures."
            ),
            "tolerances": {
                "artifact_integrity": {
                    "unit": "byte",
                    "absolute": 0,
                    "relative": 0,
                    "rationale": "Compare repeat captures byte for byte in the same runtime.",
                },
            },
            "review_status": (
                "Independent cross-arm review pending; S8 screen tolerances remain pending in "
                "docs/tolerancias.md and browser DOM render is not captured."
            ),
        }

        if verify:
            reference = json.loads((destination / "meta.json").read_text(encoding="utf-8"))
            manifests_match = all(
                value == reference[key] for key, value in manifest.items() if key != "captured_at"
            )
            if not manifests_match:
                raise ValueError(f"Capture metadata differs for {destination}")
            for output in outputs:
                filename = Path(output["path"]).name
                if (out_dir / filename).read_bytes() != (destination / filename).read_bytes():
                    raise ValueError(f"Capture output differs for {output['path']}")
            print(f"s8: {len(outputs)} outputs byte-identical to {destination}")
        else:
            metadata = json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False)
            (out_dir / "meta.json").write_text(metadata + "\n", encoding="utf-8")
            destination.parent.mkdir(parents=True, exist_ok=True)
            out_dir.rename(destination)
            print(f"s8: captured {len(outputs)} outputs to {destination}")

    return shapes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Compare against existing fixtures")
    parser.add_argument(
        "--output",
        type=Path,
        default=FIXTURES / "s8",
        help="Destination directory for captured S8 artifacts (default: tests/fixtures/legacy/s8)",
    )
    args = parser.parse_args(argv)
    destination = args.output
    if not args.verify and (destination.exists() or destination.is_symlink()):
        raise FileExistsError(f"Capture requires a new destination: {destination}")
    if args.verify and not (destination / "meta.json").is_file():
        raise FileNotFoundError(f"Missing capture manifest to verify: {destination / 'meta.json'}")

    shapes = run_legacy_s8_capture(destination, verify=args.verify)
    for filename, shape in sorted(shapes.items()):
        print(f"  {filename}: {shape}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
