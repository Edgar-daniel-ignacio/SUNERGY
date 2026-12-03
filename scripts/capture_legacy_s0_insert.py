"""Capture unchanged legacy S0 INSERT -> Placa_Prueba behavior (B-06) without editing legacy/.

Executes the AST-extracted `Placa_Prueba` function from `legacy/Input_File_DIV_Mac_Informe.py`
in a fresh subprocess with network sockets blocked and an isolated temporary working directory,
and inspects `legacy/GIU_Final_Presetacion.py` AST to record all `'INSERT'` call sites routing
to `Placa_Prueba`. No modern `sunergy` modules are imported by the worker.
"""

import argparse
import ast
import hashlib
import importlib
import importlib.metadata
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MODULE_SOURCE = ROOT / "legacy/Input_File_DIV_Mac_Informe.py"
PANEL_SOURCE = ROOT / "legacy/GIU_Final_Presetacion.py"
LOCK = ROOT / "uv.lock"
TARGET_FUNCTION = "Placa_Prueba"
ARGUMENT_ORDER = (
    "Pmax0",
    "Vmax60",
    "Imax0",
    "Voc0",
    "Isc0",
    "alpha",
    "beta",
    "deltha",
    "cells_in_series",
    "temp_ref",
    "celltype",
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def artifact(path: Path, provenance: str) -> dict[str, str]:
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "sha256": digest(path),
        "provenance": provenance,
    }


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def read_head_revision() -> str:
    """Read the 40-char HEAD commit SHA directly from .git without spawning git."""
    git_dir = ROOT / ".git"
    head_text = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    if head_text.startswith("ref: "):
        ref_rel = head_text[5:].strip()
        ref_file = git_dir / ref_rel
        if ref_file.is_file():
            return ref_file.read_text(encoding="utf-8").strip()
        packed = git_dir / "packed-refs"
        if packed.is_file():
            for line in packed.read_text(encoding="utf-8").splitlines():
                if not line or line.startswith(("#", "^")):
                    continue
                sha, _, ref = line.partition(" ")
                if ref.strip() == ref_rel:
                    return sha.strip()
    return head_text


def verify_legacy_sources() -> dict[str, str]:
    inventory = json.loads((ROOT / "docs/evidence/legacy_inventory.json").read_text("utf-8"))
    by_path = {row["path"]: row["sha256"] for row in inventory["files"]}
    for path in (MODULE_SOURCE, PANEL_SOURCE):
        rel = path.relative_to(ROOT).as_posix()
        if by_path.get(rel) != digest(path):
            raise RuntimeError(f"Frozen source differs from preservation inventory: {rel}")
    return by_path


def selected_placa_prueba() -> tuple[Any, str]:
    verify_legacy_sources()
    text = MODULE_SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(text, filename=str(MODULE_SOURCE))
    matches = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == TARGET_FUNCTION
    ]
    if len(matches) != 1:
        raise RuntimeError(f"Expected single {TARGET_FUNCTION} definition in {MODULE_SOURCE}")
    node = matches[0]
    segment = ast.get_source_segment(text, node)
    if segment is None:
        raise RuntimeError("Original Placa_Prueba function segment unavailable")
    fn_hash = hashlib.sha256(segment.encode()).hexdigest()
    compiled = compile(ast.Module(body=[node], type_ignores=[]), str(MODULE_SOURCE), "exec")
    return compiled, fn_hash


def inspect_insert_call_sites() -> list[dict[str, Any]]:
    """Inspect GIU_Final_Presetacion.py AST for INSERT branches calling input.Placa_Prueba."""
    text = PANEL_SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(text, filename=str(PANEL_SOURCE))
    sites: list[dict[str, Any]] = []

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.fn_stack: list[str] = []
            self.in_insert: list[bool] = [False]

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self.fn_stack.append(node.name)
            self.generic_visit(node)
            self.fn_stack.pop()

        def visit_If(self, node: ast.If) -> None:
            test_src = ast.unparse(node.test)
            is_insert_branch = "'INSERT'" in test_src and (
                "selected_value == 'INSERT'" in test_src or "Method == 'INSERT'" in test_src
            )
            self.in_insert.append(is_insert_branch or self.in_insert[-1])
            for stmt in node.body:
                self.visit(stmt)
            self.in_insert.pop()
            for stmt in node.orelse:
                self.visit(stmt)

        def visit_Call(self, node: ast.Call) -> None:
            if (
                self.in_insert[-1]
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"Placa_Prueba", "Placa_D1", "Placa_D2"}
            ):
                sites.append(
                    {
                        "function": self.fn_stack[-1] if self.fn_stack else "<module>",
                        "line": node.lineno,
                        "callee": ast.unparse(node.func),
                    }
                )
            self.generic_visit(node)

    Visitor().visit(tree)
    return sites


def no_network(*_args: Any, **_kwargs: Any) -> Any:
    raise RuntimeError("S0 INSERT legacy capture forbids network acquisition")


def execute(inputs: dict[str, Any]) -> dict[str, Any]:
    constants = importlib.import_module("scipy.constants")
    namespace: dict[str, Any] = {"constants": constants}
    compiled, _ = selected_placa_prueba()
    exec(compiled, namespace)
    placa_prueba = namespace[TARGET_FUNCTION]

    captured_cases = []
    for case in inputs["cases"]:
        args_dict = case["arguments"]
        ordered_args = [args_dict[key] for key in ARGUMENT_ORDER]
        returned = placa_prueba(*ordered_args)
        captured_cases.append(
            {
                "case_id": case["case_id"],
                "supplied_arguments": args_dict,
                "returned_c06": returned,
                "key_order": list(returned.keys()),
                "discarded_supplied_keys": [
                    key
                    for key, legacy_key in (
                        ("Pmax0", "Pmax"),
                        ("Vmax60", "Vmax60"),
                        ("Imax0", "Imax"),
                        ("Voc0", "Voc"),
                        ("Isc0", "Isc"),
                        ("alpha", "alpha"),
                        ("beta", "beta"),
                        ("deltha", "deltha"),
                        ("cells_in_series", "cells_in_series"),
                        ("temp_ref", "temp_ref"),
                        ("celltype", "cell_type"),
                    )
                    if returned[legacy_key] != args_dict[key]
                ],
            }
        )
    insert_sites = inspect_insert_call_sites()
    return {
        "entrypoint": f"Input_File_DIV_Mac_Informe.{TARGET_FUNCTION}:982-1015",
        "insert_call_sites": insert_sites,
        "cases": captured_cases,
    }


def worker(inputs: Path, output: Path) -> None:
    socket.socket.connect = no_network  # type: ignore[method-assign]
    socket.create_connection = no_network
    supplied = json.loads(inputs.read_text("utf-8"))
    result = execute(supplied)
    output_file = output / "outputs.json"
    write_json(output_file, result)
    _, fn_hash = selected_placa_prueba()
    revision = read_head_revision()
    manifest = {
        "kind": "capture",
        "capture_id": "legacy-s0-insert-b06-v1",
        "captured_at": datetime.now(UTC).isoformat(),
        "source_revision": revision,
        "source_files": [
            artifact(MODULE_SOURCE, "Unchanged source; checked against preservation inventory"),
            artifact(PANEL_SOURCE, "Unchanged source; checked against preservation inventory"),
        ],
        "entrypoint": (
            "Input_File_DIV_Mac_Informe.Placa_Prueba:982-1015 reached by "
            "GIU_Final_Presetacion.py INSERT branches (:1214-1280, :3868-3870, :4114-4116, "
            ":4642-5001)"
        ),
        "python_version": platform.python_version(),
        "platform": f"{platform.platform()}; {platform.machine()}",
        "dependencies": {
            str(d.metadata["Name"]): d.version
            for d in sorted(
                importlib.metadata.distributions(), key=lambda d: str(d.metadata["Name"]).lower()
            )
        },
        "dependency_lock": artifact(LOCK, "SUNERGY environment dependency lock"),
        "inputs": [artifact(inputs, supplied["provenance"])],
        "outputs": [
            artifact(
                output_file,
                "Original legacy Placa_Prueba outputs for manual INSERT inputs (captures B-06)",
            )
        ],
        "catalog_snapshot": None,
        "weather_snapshot": None,
        "measurement_snapshot": None,
        "units_and_coefficients": {
            "inputs": (
                "Pmax0 (W), Vmax60 (V), Imax0 (A), Voc0 (V), Isc0 (A), alpha (%/degC), "
                "beta (%/degC), deltha (%/degC), cells_in_series (count), temp_ref (degC), "
                "celltype (str)"
            ),
            "outputs": (
                "14-key C-06 dictionary returned by Placa_Prueba: 11 hardcoded Prueba(Temixco) "
                "fields (cells_in_series as float 60.0) plus A=1.33, Boltzmann, Elementary_charge"
            ),
        },
        "time_convention": "Static S0 nameplate construction; no time series",
        "model_solver_grid": {
            "defect": "B-06 (Placa_Prueba overwrites all 11 arguments with Prueba(Temixco) 250 W)",
            "wrapper": artifact(
                Path(__file__).resolve(),
                "Inspectable AST selection and INSERT call-site AST check; no edits to legacy/",
            ),
            "function_source_sha256": {TARGET_FUNCTION: fn_hash},
            "insert_call_site_count": len(result["insert_call_sites"]),
            "isolation": (
                "Fresh subprocess/temporary CWD inside .local/runs; PYTHONDONTWRITEBYTECODE=1; "
                "socket connect blocked; full Dash UI module not imported"
            ),
        },
        "random_seed": None,
        "randomness_notes": "Deterministic scalar construction; no stochastic operations",
        "capture_method": (
            "uv run --locked --offline python scripts/capture_legacy_s0_insert.py "
            "--inputs tests/fixtures/legacy/s0/insert_inputs.json "
            "--output tests/fixtures/legacy/s0/insert_b06"
        ),
        "tolerances": {
            "c06_exact": {
                "unit": "1",
                "absolute": 0.0,
                "relative": 0.0,
                "rationale": (
                    "Exact equality for deterministic C-06 dictionary values returned by "
                    "legacy Placa_Prueba"
                ),
            }
        },
        "review_status": (
            "Independently executed legacy Placa_Prueba AST capture for INSERT inputs (B-06); "
            "pending cross-arm audit"
        ),
    }
    write_json(output / "meta.json", manifest)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inputs", type=Path, default=ROOT / "tests/fixtures/legacy/s0/insert_inputs.json"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ROOT or not output.is_relative_to(ROOT):
        parser.error("Output must be a new directory within the checkout")
    if args.worker:
        worker(args.inputs.resolve(), output)
        return
    output.mkdir(parents=True, exist_ok=False)
    copied = output / "inputs.json"
    shutil.copyfile(args.inputs.resolve(), copied)
    run_root = ROOT / ".local/runs"
    run_root.mkdir(parents=True, exist_ok=True)
    environment = {
        name: value
        for name, value in os.environ.items()
        if not any(marker in name.upper() for marker in ("TOKEN", "SECRET", "API_KEY", "PASSWORD"))
    }
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory(prefix="legacy-s0-insert-", dir=run_root) as cwd:
        subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--worker",
                "--inputs",
                str(copied),
                "--output",
                str(output),
            ],
            cwd=cwd,
            env=environment,
            check=True,
        )
    print(f"Captured legacy S0 INSERT (B-06) behavior to {output.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
