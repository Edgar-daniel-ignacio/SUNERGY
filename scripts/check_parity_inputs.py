"""Offline preflight only. A successful check cannot establish S7 or S8 parity.

S7 uses the private measurement environment documented for the local tests.
For S8, select the corresponding rendered table in each browser's Elements
panel and save the following console output as UTF-8 JSON per application:
copy(JSON.stringify([...$0.rows].map(r => [...r.cells].map(c => [c.tagName, c.innerText]))))
Supply the original file's independently recorded digest. This checks all
exported rows, not unrendered pages, charts, sensor provenance or authenticity.
"""

import argparse
import json
import os
from hashlib import sha256
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from sunergy.measurements import (
    load_measurement_book_bytes,
    resolve_measurement_book_path,
    validate_plate_workbook_identity,
)
from sunergy.plate import build_preset_plate


def check_workbook(digest: str) -> None:
    path = resolve_measurement_book_path()
    plate_id = os.environ.get("SUNERGY_MEASUREMENTS_PLATE_IDENTITY", "").strip()
    book_id = os.environ.get("SUNERGY_MEASUREMENTS_BOOK_IDENTITY", "").strip()
    if path is None or not plate_id:
        raise SystemExit(
            "S7 requires SUNERGY_MEASUREMENTS_BOOK and SUNERGY_MEASUREMENTS_PLATE_IDENTITY"
        )
    # Never print workbook contents, identifiers or local paths on rejection.
    try:
        book = load_measurement_book_bytes(path.read_bytes(), expected_sha256=digest)
        if book.module_identity is None and book_id:
            book = load_measurement_book_bytes(
                book.raw_bytes, expected_sha256=digest, module_identity=book_id
            )
        if book_id and book.module_identity != book_id:
            raise SystemExit("S7 supplied identity contradicts the workbook")
        if len(book.curves) != 30 or len({c.curve_id for c in book.curves}) != 30:
            raise SystemExit("S7 requires 30 distinct curve identifiers")
        validate_plate_workbook_identity(
            book, build_preset_plate(), plate_identity=plate_id, require_explicit_identity=True
        )
    except (OSError, ValueError, KeyError, BadZipFile, ParseError) as exc:
        raise SystemExit(f"S7 workbook, checksum or R-04 rejected ({type(exc).__name__})") from None
    print("S7 preflight passed for 30 curves and strict Temixco R-04. Parity remains open.")


def table(raw: bytes) -> list[list[list[str]]]:
    rows = json.loads(raw)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected table rows")
    seen = set()
    for row in rows:
        if not isinstance(row, list) or not row:
            raise ValueError("Expected cells")
        for cell in row:
            if (
                not isinstance(cell, list)
                or len(cell) != 2
                or cell[0] not in ("TH", "TD")
                or not isinstance(cell[1], str)
            ):
                raise ValueError("Expected [TH or TD, rendered text]")
            if cell[1].strip():
                seen.add(cell[0])
    if seen != {"TH", "TD"}:
        raise ValueError("Expected header and body text")
    return rows


def check_table(reference: Path, candidate: Path, digest: str) -> None:
    try:
        if reference.samefile(candidate):
            raise SystemExit("S8 requires separate original and candidate exports")
        raw = reference.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise SystemExit("S8 original export checksum mismatch")
        expected, actual = table(raw), table(candidate.read_bytes())
    except (OSError, ValueError):
        raise SystemExit("S8 requires two readable rendered-table JSON exports") from None
    if len(expected) != len(actual):
        raise SystemExit("S8 rendered row counts differ")
    for index, (left, right) in enumerate(zip(expected, actual, strict=True), start=1):
        if left != right:
            raise SystemExit(f"S8 cell structure, order or displayed text differs at row {index}")
    print(f"S8 preflight matched {len(actual)} rendered rows exactly. Screen parity remains open.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("s7").add_argument("--sha256", required=True, help="Expected workbook digest")
    dom = stages.add_parser("s8")
    dom.add_argument("reference", type=Path)
    dom.add_argument("candidate", type=Path)
    dom.add_argument("--sha256", required=True, help="Original GIU table export digest")
    args = parser.parse_args(argv)
    if args.stage == "s7":
        check_workbook(args.sha256.lower())
    else:
        check_table(args.reference, args.candidate, args.sha256.lower())


if __name__ == "__main__":
    main()
