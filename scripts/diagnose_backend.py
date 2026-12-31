"""Build an offline Archify import report from the current Python sources."""

import argparse
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from backend_map import INDEX, ROOT, candidate

# Primary component owners for the import overlay. A file can serve other stages.
OWNERS = {
    "inputs": "dash-adapter",
    "nsrdb": "nsrdb",
    "run": "application",
    "S0": "plate catalog",
    "S1": "weather",
    "S2": "poa",
    "S3": "thermal thermal_contracts",
    "S4": "electrical",
    "S5": "summary",
    "S6": "iv stc",
    "book": "measurements",
    "S7": "correction",
    "S8": "dash-app dash-callbacks dash-layout dash-package",
    "http": "api physics",
    "points": "model compatibility",
    "replay": "replay regression configuration fetcher",
}


def sources(root: Path, dash: bool) -> dict[str, Path]:
    """Mirror only production Python at its actual import paths."""
    packages = [root / "backend/src/sunergy"]
    if dash:
        packages.append(root / "frontend_dash")
    result = {}
    for package in packages:
        if not (package / "__init__.py").is_file():
            raise ValueError(f"Missing package {package}")
        for path in sorted(package.glob("*.py")):
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise ValueError(f"Expected repository source: {path}")
            result[f"{package.name}/{path.name}"] = path
    return result


def configuration(files: dict[str, Path], dash: bool) -> dict[str, Any]:
    groups = {}
    for name, path in files.items():
        key = "package" if path.stem == "__init__" else path.stem
        if name.startswith("frontend_dash/"):
            key = "dash-" + key
        groups[key] = [name]
    layers = {"http": ["sunergy/api.py"], "engine": ["sunergy/**"]}
    blocked = ["http"]
    if dash:
        layers = {"dash": ["frontend_dash/**"], **layers}
        blocked.append("dash")
    rules = [{"from": "engine", "disallow": blocked, "reason": "Keep calculations independent."}]
    if dash:
        rules.append({"from": "http", "disallow": ["dash"], "reason": "Keep HTTP UI-independent."})
    return {
        "include": list(files),
        "python": {"targetVersion": "3.12"},
        "modules": {"groups": groups},
        "boundaries": {"layers": layers, "rules": rules},
    }


def diagnose(cli: Path, out: Path, dash: bool) -> None:
    files = sources(ROOT, dash)
    if out.exists():
        raise SystemExit("Select a new output directory with --out")
    out.mkdir(parents=True)
    config = out / "config.json"
    settings = configuration(files, dash)
    config.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    # The local scan may include uncommitted edits. Do not attach the
    # published V1 revision or source URLs to these working-tree locations.
    diagram = candidate(json.loads(INDEX.read_text(encoding="utf-8")))
    del diagram["meta"]["repository"]
    for component in diagram["components"]:
        del component["sources"]
    groups = settings["modules"]["groups"]
    owners = {k: [m for m in v.split() if m in groups] for k, v in OWNERS.items()}
    if set(owners) != {c["id"] for c in diagram["components"]}:
        raise ValueError("Review the component owners against the current index")
    ir, mapping = out / "architecture.json", out / "owners.json"
    ir.write_text(json.dumps(diagram), encoding="utf-8")
    mapping.write_text(json.dumps(owners), encoding="utf-8")
    with TemporaryDirectory(dir=out) as temp:
        # A repository-root scan treats sunergy.* as external. Dash needs
        # both packages under a single import root, without tests or data.
        root = ROOT / "backend/src"
        if dash:
            root = Path(temp) / "SUNERGY-Dash"
            for name, path in files.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
        run = subprocess.run(
            [
                "node",
                str(cli),
                "code-analysis",
                "prepare",
                str(root),
                "--language",
                "py",
                "--config",
                str(config),
                "--ir",
                str(ir),
                "--map",
                str(mapping),
                "--out",
                str(out),
                "--locale",
                "en",
                "--quality",
                "showcase",
            ],
            stdout=subprocess.PIPE,
            cwd=out,
            env={**os.environ, "ARCHIFY_UPDATE_CHECK_DISABLED": "1"},
        )
        if run.returncode:
            raise SystemExit(run.stdout.decode("utf-8", errors="replace") or "Archify failed")
    analysis = out / "analysis"
    graph = json.loads((analysis / "module-graph.json").read_text(encoding="utf-8"))
    overview = json.loads((analysis / "overview.json").read_text(encoding="utf-8"))
    if set(graph["fileModules"]) != set(files) or overview["coverage"]["files"]["parseErrors"]:
        raise ValueError("Incomplete import graph. Inspect analysis/overview.json")
    counts = overview["counts"]
    report = analysis / "repo.analysis.html"
    if 'id="bauify-atlas3d-data"' not in report.read_text(encoding="utf-8"):
        raise ValueError("Missing Atlas 3D data. Check the Archify version")
    print(report)
    print(
        f"{len(files)} files, {len(graph['edges'])} import pairs, "
        f"{counts['error']} errors, {counts['warning']} warnings"
    )
    if counts["error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", required=True, type=Path, help="New directory for the local report"
    )
    parser.add_argument("--dash", action="store_true", help="Include Dash presentation modules")
    args = parser.parse_args()
    cli = Path(os.environ.get("ARCHIFY_CLI", ""))
    if not cli.is_file():
        parser.error("Set ARCHIFY_CLI to archify/bin/archify.mjs. See docs/mapas/README.md")
    diagnose(cli.resolve(), args.out.resolve(), args.dash)
