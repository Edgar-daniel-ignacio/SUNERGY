"""Offline checks for the independently acquired weather fixture."""

import csv
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from sunergy.regression import CaptureManifest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/legacy/tmy/raw"
EXPECTED_COLUMNS = {
    "Time",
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
}


def test_tmy_offline() -> None:
    if not FIXTURE.exists():
        pytest.skip("NSRDB TMY fixture has not been captured in tests/fixtures/legacy/tmy/raw")

    manifest = CaptureManifest.model_validate_json((FIXTURE / "meta.json").read_bytes())
    csv_path = FIXTURE / "tmy.csv"
    csv_artifact = next(
        item for item in manifest.outputs if item.path == csv_path.relative_to(ROOT).as_posix()
    )
    assert sha256(csv_path.read_bytes()).hexdigest() == csv_artifact.sha256

    zone_name = manifest.model_solver_grid["timezone"]
    assert isinstance(zone_name, str)
    zone = ZoneInfo(zone_name)
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle)
        assert rows.fieldnames is not None and rows.fieldnames[0] == "Time"
        assert EXPECTED_COLUMNS <= set(rows.fieldnames)
        timestamps = [row["Time"] for row in rows]

    assert len(timestamps) == 8760
    assert timestamps == manifest.model_solver_grid["time_index"]
    for value in timestamps:
        timestamp = datetime.fromisoformat(value)
        assert timestamp.utcoffset() is not None
        assert timestamp.utcoffset() == timestamp.astimezone(zone).utcoffset()
