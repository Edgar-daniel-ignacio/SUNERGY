"""Offline integrity checks for the partial F0-003 legacy MVP fixture."""

import csv
import socket
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from sunergy.regression import CaptureManifest, verify_capture_artifacts

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/legacy/mvp"

EXPECTED_G_COLUMNS = [
    "",
    "Year",
    "Month",
    "Day",
    "Hour",
    "Minute",
    "temp_air",
    "temp_dew",
    "dhi",
    "dni",
    "ghi",
    "albedo",
    "pressure",
    "wind_direction",
    "wind_speed",
    "Poa_global",
    "Poa_direct",
    "Poa_diffuse",
    "Poa_sky_diffuse",
    "Poa_ground_diffuse",
    "TFeinman",
]

EXPECTED_PE_COLUMNS = [
    "Time",
    "Poa_global",
    "Year",
    "Month",
    "Gamma_F",
    "Isc0_F",
    "Voc_F",
    "Imax_F",
    "Vmax_F",
    "Pmax_F",
    "T_Feinman",
    "AF",
]


def test_mvp_capture_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline MVP capture tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    manifest = CaptureManifest.model_validate_json((FIXTURE / "meta.json").read_bytes())
    verify_capture_artifacts(ROOT, manifest)
    assert manifest.dependencies["pvlib"] == "0.15.0"

    outputs_by_path = {artifact.path: artifact.sha256 for artifact in manifest.outputs}
    expected_specs = [
        ("g_2019_8760.csv", EXPECTED_G_COLUMNS),
        ("PE_2019_8760.csv", EXPECTED_PE_COLUMNS),
    ]
    files_meta = manifest.model_solver_grid["files"]
    assert isinstance(files_meta, dict)

    for filename, expected_columns in expected_specs:
        csv_path = FIXTURE / filename
        rel_path = csv_path.relative_to(ROOT).as_posix()
        digest = sha256(csv_path.read_bytes()).hexdigest()
        assert digest == outputs_by_path[rel_path]

        file_meta = files_meta[filename]
        assert isinstance(file_meta, dict)
        assert file_meta["sha256"] == digest
        assert file_meta["rows"] == 8760
        assert file_meta["columns"] == expected_columns

        with csv_path.open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader)
            row_count = sum(1 for _ in reader)

        assert header == expected_columns
        assert row_count == 8760


def test_verify_capture_artifacts_excludes_dependency_lock_but_checks_outputs() -> None:
    manifest = CaptureManifest.model_validate_json((FIXTURE / "meta.json").read_bytes())

    # dependency_lock is environment provenance (uv.lock may differ across checkouts).
    lock_mutated = manifest.model_copy(deep=True)
    lock_mutated.dependency_lock.sha256 = "0" * 64
    verify_capture_artifacts(ROOT, lock_mutated)

    # Capture scripts are provenance (formatting can alter bytes without altering data).
    wrapper_mutated = manifest.model_copy(deep=True)
    wrapper = wrapper_mutated.model_solver_grid["wrapper"]
    assert isinstance(wrapper, dict)
    wrapper["sha256"] = "0" * 64
    verify_capture_artifacts(ROOT, wrapper_mutated)

    output_mutated = manifest.model_copy(deep=True)
    output_mutated.outputs[0].sha256 = "0" * 64
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_capture_artifacts(ROOT, output_mutated)
