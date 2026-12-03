#!/usr/bin/env python3
"""Prepare and run an isolated directory execution of the legacy Dash MVP."""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import warnings
from collections import deque
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
LEGACY_DIR = ROOT / "legacy"
ENTRYPOINT_NAME = "GIU_Final_Presetacion.py"
ALLOWED_INPUT_SUFFIXES = {".csv", ".xlsx"}
RUN_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
REVISION_RE = re.compile(r"^[a-f0-9]{40}$")
PASSTHROUGH_ENV_KEYS = (
    "PATH",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "TERM",
    "DISPLAY",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
    "NREL_API_KEY",
    "NREL_API_EMAIL",
)


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 digest of a regular file."""
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def discover_legacy_closure(entrypoint_name: str = ENTRYPOINT_NAME) -> list[Path]:
    """Return the minimal sorted list of legacy Python files needed by the entrypoint."""
    if not LEGACY_DIR.is_dir():
        raise FileNotFoundError(f"Legacy directory not found: {LEGACY_DIR}")
    legacy_modules = {path.stem: path for path in LEGACY_DIR.glob("*.py") if path.is_file()}
    entry_stem = Path(entrypoint_name).stem
    if entry_stem not in legacy_modules:
        raise FileNotFoundError(f"Legacy entrypoint not found: {LEGACY_DIR / entrypoint_name}")

    queue: deque[str] = deque([entry_stem])
    discovered: set[str] = set()
    while queue:
        stem = queue.popleft()
        if stem in discovered:
            continue
        discovered.add(stem)
        source_path = legacy_modules[stem]
        source_text = source_path.read_text(encoding="utf-8", errors="replace")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(source_text, filename=str(source_path))
        for node in ast.walk(tree):
            candidates: list[str] = []
            if isinstance(node, ast.Import):
                candidates = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                candidates = [node.module.split(".")[0]]
            for candidate in candidates:
                if candidate in legacy_modules and candidate not in discovered:
                    queue.append(candidate)

    return sorted((legacy_modules[stem] for stem in discovered), key=lambda p: p.name)


def validate_runs_dir(raw_runs_dir: Path) -> Path:
    """Validate that --runs-dir is an external, non-symlink directory outside repo and PyCharm."""
    if raw_runs_dir.is_symlink():
        raise ValueError("--runs-dir must not be a symlink")
    runs_dir = raw_runs_dir.resolve()
    if runs_dir.exists() and not runs_dir.is_dir():
        raise ValueError(f"--runs-dir exists and is not a directory: {runs_dir}")

    repo_root = ROOT.resolve()
    if runs_dir.is_relative_to(repo_root) or repo_root.is_relative_to(runs_dir):
        raise ValueError(
            f"--runs-dir must be outside the repository root ({repo_root}): {runs_dir}"
        )

    home_env = os.environ.get("HOME", "").strip()
    if home_env:
        pycharm_dir = Path(home_env).expanduser().resolve() / "PycharmProjects"
        if runs_dir.is_relative_to(pycharm_dir) or pycharm_dir.is_relative_to(runs_dir):
            raise ValueError(f"--runs-dir must not overlap {pycharm_dir}: {runs_dir}")

    return runs_dir


def validate_run_name(run_name: str | None, now: datetime) -> str:
    """Return a validated run subdirectory name, defaulting to a UTC timestamped name."""
    if run_name is None:
        return f"mvp-{now.strftime('%Y%m%dT%H%M%SZ')}"
    if run_name in {".", ".."} or not RUN_NAME_RE.fullmatch(run_name):
        raise ValueError("--run-name must be a single safe path segment matching ^[A-Za-z0-9._-]+$")
    return run_name


def validate_python_executable(raw_python: Path) -> Path:
    """Validate --python without dereferencing venv symlinks needed for pyvenv.cfg."""
    python_path = Path(os.path.abspath(os.fspath(raw_python)))
    if not python_path.exists() or python_path.is_dir() or not os.access(python_path, os.X_OK):
        raise ValueError(f"--python is not an executable file: {python_path}")
    return python_path


def validate_inputs(raw_inputs: list[Path], legacy_names: set[str]) -> list[Path]:
    """Validate optional CSV/XLSX input files and reject duplicate or colliding filenames."""
    validated: list[Path] = []
    seen_names: set[str] = set()
    for raw_path in raw_inputs:
        if raw_path.is_symlink():
            raise ValueError(f"Input file must not be a symlink: {raw_path}")
        resolved = raw_path.resolve()
        if not resolved.is_file():
            raise ValueError(f"Input file does not exist or is not a regular file: {raw_path}")
        if resolved.suffix.lower() not in ALLOWED_INPUT_SUFFIXES:
            raise ValueError(
                f"Input file must be .csv or .xlsx (got {resolved.suffix!r}): {raw_path}"
            )
        if resolved.name in legacy_names:
            raise ValueError(f"Input filename collides with legacy script: {resolved.name}")
        if resolved.name in seen_names:
            raise ValueError(f"Duplicate input filename: {resolved.name}")
        seen_names.add(resolved.name)
        validated.append(resolved)
    return validated


def assert_strictly_within(child: Path, parent: Path, *, label: str) -> None:
    """Abort if child escapes parent or points inside the repository or ~/PycharmProjects."""
    resolved_parent = parent.resolve()
    resolved_child = Path(os.path.abspath(os.fspath(child)))
    if resolved_child == resolved_parent or not resolved_child.is_relative_to(resolved_parent):
        raise RuntimeError(
            f"{label} ({resolved_child}) must stay strictly inside {resolved_parent}"
        )
    repo_root = ROOT.resolve()
    if resolved_child.is_relative_to(repo_root) or repo_root.is_relative_to(resolved_child):
        raise RuntimeError(f"{label} ({resolved_child}) must never overlap repository {repo_root}")
    home_env = os.environ.get("HOME", "").strip()
    if home_env:
        pycharm_dir = Path(home_env).expanduser().resolve() / "PycharmProjects"
        if resolved_child.is_relative_to(pycharm_dir):
            raise RuntimeError(f"{label} ({resolved_child}) must never point into {pycharm_dir}")


def build_run_paths(runs_dir: Path, run_name: str) -> dict[str, Path]:
    """Compute the isolated directory layout for a single run."""
    run_dir = runs_dir / run_name
    work_dir = run_dir / "work"
    cache_dir = run_dir / "cache"
    config_dir = run_dir / "config"
    data_dir = run_dir / "data"
    tmp_dir = run_dir / "tmp"
    logs_dir = run_dir / "logs"
    return {
        "run_dir": run_dir,
        "work_dir": work_dir,
        "entrypoint": work_dir / ENTRYPOINT_NAME,
        "home_dir": run_dir / "home",
        "cache_dir": cache_dir,
        "mpl_cache_dir": cache_dir / "matplotlib",
        "ipython_dir": cache_dir / "ipython",
        "pip_cache_dir": cache_dir / "pip",
        "uv_cache_dir": cache_dir / "uv",
        "config_dir": config_dir,
        "jupyter_config_dir": config_dir / "jupyter",
        "data_dir": data_dir,
        "jupyter_data_dir": data_dir / "jupyter",
        "state_dir": run_dir / "state",
        "tmp_dir": tmp_dir,
        "jupyter_runtime_dir": tmp_dir / "jupyter",
        "logs_dir": logs_dir,
        "stdout_log": logs_dir / "stdout.log",
        "stderr_log": logs_dir / "stderr.log",
        "manifest_path": run_dir / "run_manifest.json",
    }


def build_isolated_env(paths: dict[str, Path]) -> dict[str, str]:
    """Construct an allowlisted subprocess environment isolated inside run_dir."""
    env: dict[str, str] = {}
    for key in PASSTHROUGH_ENV_KEYS:
        value = os.environ.get(key)
        if value is not None:
            env[key] = value
    env.setdefault("PATH", "/usr/bin:/bin")
    env.update(
        {
            "HOME": str(paths["home_dir"]),
            "PWD": str(paths["work_dir"]),
            "TMPDIR": str(paths["tmp_dir"]),
            "TEMP": str(paths["tmp_dir"]),
            "TMP": str(paths["tmp_dir"]),
            "XDG_CACHE_HOME": str(paths["cache_dir"]),
            "XDG_CONFIG_HOME": str(paths["config_dir"]),
            "XDG_DATA_HOME": str(paths["data_dir"]),
            "XDG_STATE_HOME": str(paths["state_dir"]),
            "MPLCONFIGDIR": str(paths["mpl_cache_dir"]),
            "IPYTHONDIR": str(paths["ipython_dir"]),
            "JUPYTER_CONFIG_DIR": str(paths["jupyter_config_dir"]),
            "JUPYTER_DATA_DIR": str(paths["jupyter_data_dir"]),
            "JUPYTER_RUNTIME_DIR": str(paths["jupyter_runtime_dir"]),
            "PIP_CACHE_DIR": str(paths["pip_cache_dir"]),
            "UV_CACHE_DIR": str(paths["uv_cache_dir"]),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
        }
    )
    return env


def sanitize_env(env: dict[str, str]) -> dict[str, str]:
    """Return a sorted environment mapping with credentials redacted for logs and manifests."""
    sensitive_keys = {"NREL_API_KEY", "NREL_API_EMAIL"}
    return {key: ("<redacted>" if key in sensitive_keys else env[key]) for key in sorted(env)}


def verify_isolation_contract(
    runs_dir: Path,
    paths: dict[str, Path],
    command: list[str],
    env: dict[str, str],
) -> None:
    """Verify before launch that every working, cache, and command path hangs under run_dir."""
    run_dir = paths["run_dir"]
    assert_strictly_within(run_dir, runs_dir, label="run_dir")
    for name, path in paths.items():
        if name == "run_dir":
            continue
        assert_strictly_within(path, run_dir, label=name)

    if "PYTHONPATH" in env:
        raise RuntimeError("PYTHONPATH must be unset in the isolated environment")
    if command[:3] != ["env", "-u", "PYTHONPATH"]:
        raise RuntimeError("Subprocess command must start with `env -u PYTHONPATH`")
    assert_strictly_within(Path(command[-1]), paths["work_dir"], label="command entrypoint")

    isolated_env_keys = (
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
    for key in isolated_env_keys:
        assert_strictly_within(Path(env[key]), run_dir, label=f"env[{key}]")


def hash_tree(base_dir: Path, *, relative_to: Path) -> dict[str, str]:
    """Compute a sorted relative-path -> sha256 map for all regular files under base_dir."""
    if not base_dir.exists():
        return {}
    files = sorted(
        (path for path in base_dir.rglob("*") if path.is_file() and not path.is_symlink()),
        key=lambda p: p.relative_to(relative_to).as_posix(),
    )
    return {path.relative_to(relative_to).as_posix(): sha256_file(path) for path in files}


def build_plan_payload(
    runs_dir: Path,
    paths: dict[str, Path],
    legacy_files: list[Path],
    input_files: list[Path],
    command: list[str],
    env: dict[str, str],
    timeout_seconds: float,
    revision: str | None,
) -> dict[str, Any]:
    """Build the JSON-serializable execution plan without touching the filesystem."""
    copied_files = [str(paths["work_dir"] / path.name) for path in legacy_files] + [
        str(paths["work_dir"] / path.name) for path in input_files
    ]
    return {
        "mode": "plan",
        "source_revision": revision,
        "runs_dir": str(runs_dir),
        "paths": {name: str(path) for name, path in paths.items()},
        "cwd": str(paths["work_dir"]),
        "legacy_scripts": [path.name for path in legacy_files],
        "inputs": [path.name for path in input_files],
        "copied_files": sorted(copied_files),
        "command": command,
        "timeout_seconds": timeout_seconds,
        "effective_env": sanitize_env(env),
        "legacy_pattern_deletions_contained_in": str(paths["work_dir"]),
    }


def terminate_process_group(proc: subprocess.Popen[bytes]) -> None:
    """Terminate an isolated process group cleanly, escalating to SIGKILL/kill if needed."""
    if sys.platform != "win32":
        pid = proc.pid
        try:
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                waited_pid, _ = os.waitpid(pid, os.WNOHANG)
                if waited_pid == pid:
                    return
            except ChildProcessError:
                return
            time.sleep(0.05)
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            return
        return

    proc.terminate()
    try:
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs-dir",
        required=True,
        type=Path,
        help="External parent directory where isolated dated run directories are created",
    )
    parser.add_argument(
        "--run-name",
        default=None,
        type=str,
        help="Optional run directory name under --runs-dir (default: mvp-<UTC timestamp>)",
    )
    parser.add_argument(
        "--python",
        default=Path(sys.executable),
        type=Path,
        help="Python interpreter used to run the copied legacy entrypoint",
    )
    parser.add_argument(
        "--timeout",
        default=300.0,
        type=float,
        help="Maximum execution time in seconds before terminating the process group",
    )
    parser.add_argument(
        "--input",
        action="extend",
        nargs="+",
        default=[],
        type=Path,
        help="Optional .csv or .xlsx input files copied into the isolated work directory",
    )
    parser.add_argument(
        "--plan",
        action="store_true",
        help="Print the isolation plan as JSON without creating files or launching the app",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    now = datetime.now(UTC)

    if not (0 < args.timeout < float("inf")):
        print("Error: --timeout must be a positive finite number", file=sys.stderr)
        return 2

    try:
        runs_dir = validate_runs_dir(args.runs_dir)
        run_name = validate_run_name(args.run_name, now)
        python_bin = validate_python_executable(args.python)
        legacy_files = discover_legacy_closure()
        input_files = validate_inputs(args.input, {path.name for path in legacy_files})
    except (ValueError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    paths = build_run_paths(runs_dir, run_name)
    run_dir = paths["run_dir"]
    if run_dir.exists() or run_dir.is_symlink():
        print(
            f"Error: destination run directory already exists and will not be overwritten: "
            f"{run_dir}",
            file=sys.stderr,
        )
        return 1

    command = ["env", "-u", "PYTHONPATH", str(python_bin), str(paths["entrypoint"])]
    isolated_env = build_isolated_env(paths)

    try:
        verify_isolation_contract(runs_dir, paths, command, isolated_env)
    except RuntimeError as exc:
        print(f"Aborting isolation check failure: {exc}", file=sys.stderr)
        return 1

    raw_revision = os.environ.get("SUNERGY_SOURCE_REVISION", "").strip()
    if args.plan:
        plan = build_plan_payload(
            runs_dir=runs_dir,
            paths=paths,
            legacy_files=legacy_files,
            input_files=input_files,
            command=command,
            env=isolated_env,
            timeout_seconds=args.timeout,
            revision=raw_revision or None,
        )
        print(json.dumps(plan, indent=2))
        return 0

    if not REVISION_RE.fullmatch(raw_revision):
        print(
            "Error: export SUNERGY_SOURCE_REVISION as the checkout's 40-character commit ID",
            file=sys.stderr,
        )
        return 2

    runs_dir.mkdir(parents=True, exist_ok=True)
    try:
        run_dir.mkdir(parents=False, exist_ok=False)
    except FileExistsError:
        print(
            f"Error: destination run directory already exists and will not be overwritten: "
            f"{run_dir}",
            file=sys.stderr,
        )
        return 1

    directories_to_create = {
        paths["work_dir"],
        paths["home_dir"],
        paths["cache_dir"],
        paths["mpl_cache_dir"],
        paths["ipython_dir"],
        paths["pip_cache_dir"],
        paths["uv_cache_dir"],
        paths["config_dir"],
        paths["jupyter_config_dir"],
        paths["data_dir"],
        paths["jupyter_data_dir"],
        paths["state_dir"],
        paths["tmp_dir"],
        paths["jupyter_runtime_dir"],
        paths["logs_dir"],
    }
    for directory in sorted(directories_to_create):
        assert_strictly_within(directory, run_dir, label="run subdirectory")
        directory.mkdir(parents=True, exist_ok=True)

    for source_file in legacy_files + input_files:
        destination = paths["work_dir"] / source_file.name
        assert_strictly_within(destination, paths["work_dir"], label="copied file")
        shutil.copy2(source_file, destination)

    # Re-verify containment on the materialized filesystem before launching anything.
    verify_isolation_contract(runs_dir, paths, command, isolated_env)
    initial_work_hashes = hash_tree(paths["work_dir"], relative_to=run_dir)

    started = time.monotonic()
    timed_out = False
    interrupted = False
    exit_code: int
    with (
        paths["stdout_log"].open("wb") as out_handle,
        paths["stderr_log"].open("wb") as err_handle,
    ):
        proc = subprocess.Popen(
            command,
            cwd=paths["work_dir"],
            env=isolated_env,
            stdout=out_handle,
            stderr=err_handle,
            start_new_session=True,
        )
        try:
            exit_code = proc.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            terminate_process_group(proc)
            exit_code = proc.wait()
        except KeyboardInterrupt:
            interrupted = True
            terminate_process_group(proc)
            exit_code = proc.wait()

    duration_seconds = round(time.monotonic() - started, 6)
    finished_at = datetime.now(UTC)

    final_work_hashes = hash_tree(paths["work_dir"], relative_to=run_dir)
    produced_hashes = {
        rel_path: digest
        for rel_path, digest in sorted(final_work_hashes.items())
        if initial_work_hashes.get(rel_path) != digest
    }
    logs_hashes = hash_tree(paths["logs_dir"], relative_to=run_dir)

    manifest = {
        "schema_version": "sunergy.capture_mvp_run.v1",
        "utc_timestamp": finished_at.isoformat(),
        "source_revision": raw_revision,
        "entrypoint": paths["entrypoint"].relative_to(run_dir).as_posix(),
        "legacy_source_files": [path.relative_to(ROOT).as_posix() for path in legacy_files],
        "input_files": [path.name for path in input_files],
        "command": command,
        "cwd": str(paths["work_dir"]),
        "effective_env": sanitize_env(isolated_env),
        "timeout_seconds": args.timeout,
        "timed_out": timed_out,
        "interrupted": interrupted,
        "exit_code": exit_code,
        "duration_seconds": duration_seconds,
        "produced_files_sha256": produced_hashes,
        "files_sha256": final_work_hashes,
        "logs_sha256": logs_hashes,
    }
    paths["manifest_path"].write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    if timed_out:
        return 124
    if interrupted:
        return 130
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
