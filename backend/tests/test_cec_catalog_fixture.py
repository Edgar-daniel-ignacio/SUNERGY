"""Offline integrity and schema-shape checks for the F2-002 CEC catalog CSV fixture."""

import csv
import io
import socket
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from sunergy.catalog import read_catalog_snapshot
from sunergy.configuration import load_sources
from sunergy.contracts import AssetManifest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = ROOT / "tests/fixtures/legacy/cec"
CATALOG_PATH = FIXTURE_DIR / "catalog.csv"
META_PATH = FIXTURE_DIR / "meta.json"

EXPECTED_COLUMNS = [
    "Manufacturer",
    "Model Number",
    "Description",
    "Safety Certification",
    "Nameplate Pmax",
    "PTC",
    "Notes",
    "Design Qualification Certification\n(Optional Submission)",
    "Performance Evaluation (Optional Submission)",
    "Family",
    "Technology",
    "A_c",
    "N_s",
    "N_p",
    "BIPV",
    "Nameplate Isc",
    "Nameplate Voc",
    "Nameplate Ipmax",
    "Nameplate Vpmax",
    "Average NOCT",
    "γPmax",
    "αIsc",
    "βVoc",
    "αIpmax",
    "βVpmax",
    "IPmax, low",
    "VPmax, low",
    "IPmax, NOCT",
    "VPmax, NOCT",
    "Mounting",
    "Type",
    "Short Side",
    "Long Side",
    "Geometric Multiplier",
    "P2/Pref",
    "CEC Listing Date",
    "Last Update",
]

REQUIRED_CEC_PLATE_COLUMNS = {
    "Manufacturer",
    "Model Number",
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
    "Technology",
}


def test_cec_catalog_fixture_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline CEC fixture tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    manifest = AssetManifest.model_validate_json(META_PATH.read_bytes())
    expected_sha256 = manifest.sha256
    expected_size = manifest.bytes
    assert isinstance(manifest.shape, dict)
    shape = manifest.shape

    assert manifest.path == CATALOG_PATH.relative_to(ROOT).as_posix()
    raw_bytes = read_catalog_snapshot(CATALOG_PATH, expected_sha256=expected_sha256)
    assert len(raw_bytes) == expected_size == 7_896_866
    assert sha256(raw_bytes).hexdigest() == expected_sha256
    assert expected_sha256.startswith("d38be5611890aa4e")

    sources = {item.id: item for item in load_sources(ROOT).sources}
    csv_source = sources["legacy_cec_catalog_csv"]
    assert csv_source.status == "available_evidence"
    assert csv_source.location == "tests/fixtures/legacy/cec/catalog.csv"
    assert sources["legacy_module_workbook"].status == "missing"

    assert shape["source_sheet"] == "Hoja1"
    assert shape["source_workbook_sheet_count"] == 1

    rows = list(csv.reader(io.StringIO(raw_bytes.decode("utf-8"), newline="")))
    assert rows
    columns = rows[0]
    data_rows = rows[1:]

    assert len(rows) == shape["total_rows"] == 20_539
    assert len(data_rows) == shape["module_rows"] == 20_538
    assert len(columns) == shape["column_count"] == 37
    assert columns == shape["columns"] == EXPECTED_COLUMNS
    assert REQUIRED_CEC_PLATE_COLUMNS <= set(columns)

    for idx, row in enumerate(data_rows, start=2):
        assert len(row) == 37, f"Unexpected column count at CSV row {idx}"
        assert any(cell != "" for cell in row), f"Unexpected empty row at CSV row {idx}"

    first_module = dict(zip(columns, data_rows[0], strict=True))
    assert first_module["Manufacturer"] == "Ablytek"
    assert first_module["Model Number"] == "6MN6A270"
    assert float(first_module["Nameplate Pmax"]) == 270.0
