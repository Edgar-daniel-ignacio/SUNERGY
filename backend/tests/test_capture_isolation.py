"""Isolation tests for scripts/capture/capture_mvp.py without launching the legacy app."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/capture/capture_mvp.py"
EXPECTED_LEGACY_SCRIPTS = [
    "Clima_Car.py",
    "CurvaIV.py",
    "GIU_Final_Presetacion.py",
    "Input_File_DIV_Mac_Informe.py",
    "Parametros_Electricos.py",
    "Posicion_Solar.py",
    "Primer_Funcion_Clima.py",
]
ISOLATED_ENV_KEYS = (
    "HOME",
    "PWD",
    "TMPDIR",
    "TEMP",
    "TMP",
    "XDG_CACHE_HOME",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_STATE_HOME",
    "MPLCONFIGDIR",
    "IPYTHONDIR",
    "JUPYTER_CONFIG_DIR",
    "JUPYTER_DATA_DIR",
    "JUPYTER_RUNTIME_DIR",
    "PIP_CACHE_DIR",
    "UV_CACHE_DIR",
)


def _assert_not_repo_or_pycharm(path: Path) -> None:
    resolved = Path(os.path.abspath(os.fspath(path)))
    repo_root = ROOT.resolve()
    assert not resolved.is_relative_to(repo_root), f"Path leaks into repo: {resolved}"
    home_env = os.environ.get("HOME", "").strip()
    if home_env:
        pycharm = Path(home_env).expanduser().resolve() / "PycharmProjects"
        assert not resolved.is_relative_to(pycharm), f"Path leaks into PycharmProjects: {resolved}"


def test_existing_destination_is_rejected_without_modification(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    existing_run = runs_dir / "mvp-20261203T000000Z"
    existing_run.mkdir(parents=True)
    marker = existing_run / "preserve.txt"
    marker.write_text("do-not-touch\n", encoding="utf-8")

    env = os.environ.copy()
    env["SUNERGY_SOURCE_REVISION"] = "0" * 40
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--runs-dir",
            str(runs_dir),
            "--run-name",
            existing_run.name,
            "--python",
            sys.executable,
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )

    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert marker.read_text(encoding="utf-8") == "do-not-touch\n"
    assert sorted(p.name for p in existing_run.iterdir()) == ["preserve.txt"]


def test_plan_generates_isolated_paths_under_run_dir(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    sample_csv = tmp_path / "Uploaded_.csv"
    sample_csv.write_text("col\n1\n", encoding="utf-8")

    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "legacy")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--runs-dir",
            str(runs_dir),
            "--run-name",
            "mvp-20261203T000001Z",
            "--python",
            sys.executable,
            "--input",
            str(sample_csv),
            "--timeout",
            "90",
            "--plan",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert not runs_dir.exists()

    plan = json.loads(result.stdout)
    assert plan["mode"] == "plan"
    assert plan["legacy_scripts"] == EXPECTED_LEGACY_SCRIPTS
    assert plan["inputs"] == ["Uploaded_.csv"]
    assert plan["command"][:3] == ["env", "-u", "PYTHONPATH"]

    runs_dir_resolved = runs_dir.resolve()
    run_dir = Path(plan["paths"]["run_dir"]).resolve()
    assert run_dir != runs_dir_resolved
    assert run_dir.is_relative_to(runs_dir_resolved)
    _assert_not_repo_or_pycharm(run_dir)

    for key, raw_path in plan["paths"].items():
        candidate = Path(raw_path).resolve()
        assert candidate.is_relative_to(run_dir), f"paths[{key}] escapes run_dir: {candidate}"
        _assert_not_repo_or_pycharm(candidate)

    for raw_path in [
        plan["cwd"],
        plan["command"][-1],
        plan["legacy_pattern_deletions_contained_in"],
        *plan["copied_files"],
    ]:
        candidate = Path(raw_path).resolve()
        assert candidate != run_dir and candidate.is_relative_to(run_dir)
        _assert_not_repo_or_pycharm(candidate)

    effective_env = plan["effective_env"]
    assert "PYTHONPATH" not in effective_env
    for key in ISOLATED_ENV_KEYS:
        candidate = Path(effective_env[key]).resolve()
        assert candidate != run_dir and candidate.is_relative_to(run_dir), (
            f"env[{key}] escapes run_dir: {candidate}"
        )
        _assert_not_repo_or_pycharm(candidate)
