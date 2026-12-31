"""Offline tests use a synthetic workbook and DOM rows, never acceptance evidence."""

import json
import runpy
from hashlib import sha256
from pathlib import Path

import pytest
from test_correction import _synthetic_measurement_book

from sunergy.plate import build_preset_plate

MAIN = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/check_parity_inputs.py"))[
    "main"
]


def test_workbook_count_digest_and_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "private.xlsx"
    monkeypatch.setenv("SUNERGY_MEASUREMENTS_BOOK", str(path))
    monkeypatch.setenv("SUNERGY_MEASUREMENTS_PLATE_IDENTITY", "MOD-TEST")
    monkeypatch.delenv("SUNERGY_MEASUREMENTS_BOOK_IDENTITY", raising=False)
    short, _ = _synthetic_measurement_book(build_preset_plate(), count=29)
    path.write_bytes(short.raw_bytes)
    with pytest.raises(SystemExit, match="30 distinct"):
        MAIN(["s7", "--sha256", short.sha256])

    book, _ = _synthetic_measurement_book(build_preset_plate(), count=30)
    path.write_bytes(book.raw_bytes)
    args = ["s7", "--sha256", book.sha256]
    MAIN(args)
    with pytest.raises(SystemExit, match="rejected"):
        MAIN(["s7", "--sha256", short.sha256])
    monkeypatch.setenv("SUNERGY_MEASUREMENTS_PLATE_IDENTITY", "different")
    with pytest.raises(SystemExit, match="PlateIdentityError"):
        MAIN(args)
    monkeypatch.setenv("SUNERGY_MEASUREMENTS_BOOK_IDENTITY", "different")
    with pytest.raises(SystemExit, match="contradicts"):
        MAIN(args)
    assert path.read_bytes() == book.raw_bytes

    anonymous, _ = _synthetic_measurement_book(build_preset_plate(), count=30, module_identity=None)
    path.write_bytes(anonymous.raw_bytes)
    monkeypatch.delenv("SUNERGY_MEASUREMENTS_BOOK_IDENTITY")
    with pytest.raises(SystemExit, match="PlateIdentityError"):
        MAIN(["s7", "--sha256", anonymous.sha256])
    monkeypatch.setenv("SUNERGY_MEASUREMENTS_BOOK_IDENTITY", "different")
    MAIN(["s7", "--sha256", anonymous.sha256])


def test_rendered_table_identity_and_format(tmp_path: Path) -> None:
    reference, candidate = tmp_path / "GIU.json", tmp_path / "Dash.json"
    headings = [["TH", "V"], ["TH", "A"]]
    data = [["TD", "30.12"], ["TD", "8.30"]]
    raw = json.dumps([headings, data]).encode()
    reference.write_bytes(raw)
    candidate.write_bytes(raw)
    args = ["s8", str(reference), str(candidate), "--sha256", sha256(raw).hexdigest()]
    MAIN(args)
    with pytest.raises(SystemExit, match="checksum"):
        MAIN([*args[:-1], "0" * 64])
    with pytest.raises(SystemExit, match="separate"):
        MAIN(["s8", str(reference), str(reference), *args[-2:]])

    candidate.write_text(json.dumps([headings, data, data]), encoding="utf-8")
    with pytest.raises(SystemExit, match="row counts"):
        MAIN(args)

    for rows in ([data, headings], [headings, data[::-1]], [headings, [data[0], ["TD", "8.3"]]]):
        candidate.write_text(json.dumps(rows), encoding="utf-8")
        with pytest.raises(SystemExit, match="differs at row"):
            MAIN(args)
    for invalid in ([], [headings], [headings, [["TD", 8.3]]], {"data": [headings, data]}):
        candidate.write_text(json.dumps(invalid), encoding="utf-8")
        with pytest.raises(SystemExit, match="JSON exports"):
            MAIN(args)
