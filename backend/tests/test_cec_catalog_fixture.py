"""Offline integrity and schema-shape checks for the F2-002 CEC catalog fixture."""

import re
import socket
import xml.etree.ElementTree as ET
import zipfile
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from sunergy.catalog import read_catalog_snapshot
from sunergy.configuration import load_sources
from sunergy.contracts import AssetManifest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = ROOT / "tests/fixtures/legacy/cec"
WORKBOOK_PATH = FIXTURE_DIR / "Libro1.xlsx"
META_PATH = FIXTURE_DIR / "meta.json"

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CELL_COL_RE = re.compile(r"([A-Z]+)")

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


def _read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    strings: list[str] = []
    if "xl/sharedStrings.xml" not in zf.namelist():
        return strings
    with zf.open("xl/sharedStrings.xml") as handle:
        for _, elem in ET.iterparse(handle, events=("end",)):
            if elem.tag == f"{{{NS_MAIN}}}si":
                text = "".join(t.text or "" for t in elem.iter(f"{{{NS_MAIN}}}t"))
                strings.append(text)
                elem.clear()
    return strings


def _decode_row(elem: ET.Element, shared_strings: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for cell in elem:
        ref = cell.attrib.get("r", "")
        match = CELL_COL_RE.match(ref)
        if match is None:
            continue
        col = match.group(1)
        cell_type = cell.attrib.get("t")
        value_el = cell.find(f"{{{NS_MAIN}}}v")
        inline_el = cell.find(f"{{{NS_MAIN}}}is")
        text: str | None = None
        if cell_type == "s" and value_el is not None and value_el.text is not None:
            text = shared_strings[int(value_el.text)]
        elif cell_type == "inlineStr" and inline_el is not None:
            text = "".join(t.text or "" for t in inline_el.iter(f"{{{NS_MAIN}}}t"))
        elif value_el is not None and value_el.text is not None:
            text = value_el.text
        if text is not None and text != "":
            values[col] = text
    return values


def _col_sort_key(col: str) -> tuple[int, str]:
    return (len(col), col)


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

    assert manifest.path == WORKBOOK_PATH.relative_to(ROOT).as_posix()
    raw_bytes = read_catalog_snapshot(WORKBOOK_PATH, expected_sha256=expected_sha256)
    assert len(raw_bytes) == expected_size == 3_398_123
    assert sha256(raw_bytes).hexdigest() == expected_sha256
    assert expected_sha256.startswith("2f76985cc440113f")

    sources = {item.id: item for item in load_sources(ROOT).sources}
    cec_source = sources["legacy_module_workbook"]
    assert cec_source.status == "available_evidence"
    assert cec_source.location == "tests/fixtures/legacy/cec/Libro1.xlsx"

    with zipfile.ZipFile(WORKBOOK_PATH, "r") as zf:
        workbook_xml = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_xml = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_targets = {el.attrib["Id"]: el.attrib["Target"] for el in rels_xml}

        sheets: list[tuple[str, str]] = []
        for sheet_el in workbook_xml.findall(f".//{{{NS_MAIN}}}sheets/{{{NS_MAIN}}}sheet"):
            rel_id = sheet_el.attrib[f"{{{NS_REL}}}id"]
            sheets.append((sheet_el.attrib["name"], rel_targets[rel_id]))

        assert len(sheets) == shape["sheet_count"] == 1
        assert [name for name, _ in sheets] == shape["sheet_names"] == ["Hoja1"]

        shared_strings = _read_shared_strings(zf)
        sheet_target = sheets[0][1].lstrip("/")
        sheet_zip_path = sheet_target if sheet_target.startswith("xl/") else f"xl/{sheet_target}"

        total_rows = 0
        non_empty_data_rows = 0
        header_by_col: dict[str, str] = {}
        first_module_by_col: dict[str, str] = {}

        with zf.open(sheet_zip_path) as handle:
            for _, elem in ET.iterparse(handle, events=("end",)):
                if elem.tag != f"{{{NS_MAIN}}}row":
                    continue
                total_rows += 1
                row_num = int(elem.attrib.get("r", str(total_rows)))
                row_values = _decode_row(elem, shared_strings)
                if row_num == 1:
                    header_by_col = row_values
                else:
                    assert row_values, f"Unexpected empty row at index {row_num}"
                    non_empty_data_rows += 1
                    if row_num == 2:
                        first_module_by_col = row_values
                elem.clear()

    ordered_cols = sorted(header_by_col, key=_col_sort_key)
    columns = [header_by_col[col] for col in ordered_cols]

    assert total_rows == shape["total_rows"] == 20_539
    assert non_empty_data_rows == shape["module_rows"] == 20_538
    assert len(columns) == shape["column_count"] == 37
    assert columns == shape["columns"] == EXPECTED_COLUMNS
    assert REQUIRED_CEC_PLATE_COLUMNS <= set(columns)

    first_module = {header_by_col[col]: first_module_by_col[col] for col in first_module_by_col}
    assert first_module["Manufacturer"] == "Ablytek"
    assert first_module["Model Number"] == "6MN6A270"
    assert float(first_module["Nameplate Pmax"]) == 270.0
