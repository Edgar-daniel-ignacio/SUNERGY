"""S7 measurement Excel workbook loader and plate-workbook identity validation.

Anchored to legacy/Input_File_DIV_Mac_Informe.py:5700, 5893, 5948 (IV_CI / IV_CI_cor)
and :962-980 (guardar_archivo). Fixes R-03 by locating 'Info' and curve sheets by name
regardless of tab order, preserves original .xlsx bytes without rewriting, and enforces
R-04 plate-to-workbook identity validation.
"""

import io
import os
import posixpath
import unicodedata
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from pathlib import Path
from statistics import median
from types import MappingProxyType
from typing import Final, Literal
from xml.etree import ElementTree as ET

import pandas as pd  # type: ignore[import-untyped]

from sunergy.contracts import MeasurementBook, Placa, SourceRecord

MEASUREMENTS_BOOK_ENV_VAR: Final[str] = "SUNERGY_MEASUREMENTS_BOOK"
DEFAULT_INFO_SHEET_NAME: Final[str] = "Info"

INFO_REQUIRED_COLUMNS: Final[tuple[str, ...]] = ("Voc", "Irrad1", "Temp1", "Temp2")
INFO_LEGACY_COLUMNS: Final[tuple[str, ...]] = (
    "CurveID",
    "Normalized",
    "Date/Time",
    "Power",
    "Isc",
    "Voc",
    "Ipeak",
    "Vpeak",
    "Fill Factor",
    "Irrad1",
    "Temp1",
    "Temp2",
)
CURVE_CANONICAL_COLUMNS: Final[tuple[str, str, str]] = ("Volts", "Amps", "Watts")
CURVE_LEGACY_ALIAS_COLUMNS: Final[tuple[str, str, str]] = ("V", "I", "P")

_IDENTITY_COLUMN_CANDIDATES: Final[tuple[str, ...]] = (
    "module_identity",
    "ModuleIdentity",
    "Module",
    "Model",
    "Model Number",
)
USER_SAME_MODULE_CONFIRMATION: Final[str] = "si, las mediciones son del mismo modulo"
IdentityVerificationMode = Literal[
    "strict_plate_verified",
    "user_confirmed_unverified",
    "unverified_pending_confirmation",
]

_MISSING_FIELD_DESCRIPTIONS: Final[dict[str, str]] = {
    "workbook.module_identity": (
        "workbook.module_identity (identidad del modulo en hoja 'Info' o parametro module_identity)"
    ),
    "plate_identity": "plate_identity (identificador/modelo de la placa seleccionada)",
}


class MeasurementBookError(ValueError):
    """Base error raised when a measurement workbook violates structural or identity contracts."""


class MeasurementBookNotFoundError(MeasurementBookError, FileNotFoundError):
    """Raised when the measurement workbook path does not exist."""


class MissingSheetError(MeasurementBookError):
    """Raised when the Info sheet or a referenced curve sheet is missing from the workbook."""


class PlateIdentityError(MeasurementBookError):
    """Raised when R-04 plate-workbook identity or electrical consistency validation fails."""

    def __init__(
        self,
        message: str,
        *,
        validation: "PlateIdentityValidation | None" = None,
    ) -> None:
        super().__init__(message)
        self.validation = validation


@dataclass(frozen=True)
class MeasurementInfoRow:
    """Single parsed row from the workbook 'Info' sheet."""

    row_index: int
    curve_sheet_name: str
    curve_id: str
    voc_v: float
    irrad1_w_m2: float
    temp1_c: float
    temp2_c: float
    isc_a: float | None
    power_w: float | None
    normalized: object | None
    date_time: object | None
    raw_fields: Mapping[str, object]


@dataclass(frozen=True)
class MeasuredCurve:
    """Measured I-V curve data from a named workbook sheet (Volts, Amps, Watts)."""

    sheet_name: str
    curve_id: str
    volts: tuple[float, ...]
    amps: tuple[float, ...]
    watts: tuple[float, ...]

    @property
    def v_oc_v(self) -> float:
        return max(self.volts)

    @property
    def i_sc_a(self) -> float:
        return max(self.amps)

    @property
    def p_mp_w(self) -> float:
        return max(self.watts)

    def to_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame copy with canonical Volts/Amps/Watts columns."""
        return pd.DataFrame(
            {
                "Volts": list(self.volts),
                "Amps": list(self.amps),
                "Watts": list(self.watts),
            }
        )


@dataclass(frozen=True)
class LoadedMeasurementBook:
    """Immutable in-memory representation of a measurement workbook with preserved raw bytes."""

    raw_bytes: bytes
    sha256: str
    byte_length: int
    sheet_names: tuple[str, ...]
    info_sheet_name: str
    info_columns: tuple[str, ...]
    info_rows: tuple[MeasurementInfoRow, ...]
    curves: tuple[MeasuredCurve, ...]
    module_identity: str | None
    source_path: Path | None
    contract: MeasurementBook

    @property
    def missing_plate_fields(self) -> tuple[str, ...]:
        """Return plate identity fields missing from this loaded workbook."""
        return () if self.module_identity is not None else ("workbook.module_identity",)

    def curve_by_name(self, sheet_name: str) -> MeasuredCurve:
        """Return the measured curve matching a sheet name."""
        for curve in self.curves:
            if curve.sheet_name == sheet_name:
                return curve
        raise MissingSheetError(f"Curve sheet {sheet_name!r} is not loaded in this workbook")

    def info_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame preserving Info column order and row values."""
        records = [dict(row.raw_fields) for row in self.info_rows]
        return pd.DataFrame(records, columns=list(self.info_columns))


@dataclass(frozen=True)
class PlateIdentityValidation:
    """Outcome of R-04 plate-workbook identity validation."""

    passed: bool
    module_identity_checked: bool
    plate_identity: str | None
    workbook_identity: str | None
    compared_curves: int
    median_voc_ratio: float | None
    median_isc_stc_ratio: float | None
    median_pmax_stc_ratio: float | None
    verification_mode: IdentityVerificationMode = "strict_plate_verified"
    verified_against_plate: bool = True
    confirmed_by_user: bool = False
    requires_user_confirmation: bool = False
    missing_plate_fields: tuple[str, ...] = ()
    warning: str | None = None
    required_confirmation_phrase: str | None = None


def resolve_measurement_book_path(env: Mapping[str, str] | None = None) -> Path | None:
    """Return configured measurement workbook path from SUNERGY_MEASUREMENTS_BOOK, if set."""
    source_env = os.environ if env is None else env
    raw_value = source_env.get(MEASUREMENTS_BOOK_ENV_VAR, "").strip()
    if not raw_value:
        return None
    return Path(raw_value)


def read_measurement_book_bytes(
    path: Path,
    *,
    expected_sha256: str | None = None,
) -> tuple[bytes, str]:
    """Read exact .xlsx bytes without modifying or rewriting the file on disk."""
    if not path.is_file():
        raise MeasurementBookNotFoundError(f"Measurement workbook does not exist: {path}")
    raw_bytes = path.read_bytes()
    if not raw_bytes:
        raise MeasurementBookError(f"Measurement workbook is empty: {path}")
    digest = sha256(raw_bytes).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise MeasurementBookError(
            f"Measurement workbook SHA-256 mismatch: expected {expected_sha256}, got {digest}"
        )
    return raw_bytes, digest


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _attr_by_local_name(elem: ET.Element, target: str) -> str | None:
    for key, value in elem.attrib.items():
        if _local_name(key) == target:
            return value
    return None


def _col_ref_to_index(ref: str) -> int:
    col_idx = 0
    saw_letter = False
    for ch in ref:
        if "A" <= ch <= "Z":
            col_idx = col_idx * 26 + (ord(ch) - ord("A") + 1)
            saw_letter = True
        elif "a" <= ch <= "z":
            col_idx = col_idx * 26 + (ord(ch) - ord("a") + 1)
            saw_letter = True
        else:
            break
    if not saw_letter:
        raise MeasurementBookError(f"Invalid Excel cell reference: {ref!r}")
    return col_idx - 1


def _extract_si_text(container: ET.Element) -> str:
    parts: list[str] = []
    for child in container:
        name = _local_name(child.tag)
        if name == "t":
            parts.append(child.text or "")
        elif name == "r":
            for run_child in child:
                if _local_name(run_child.tag) == "t":
                    parts.append(run_child.text or "")
    return "".join(parts)


def _parse_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    try:
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    except ET.ParseError as exc:
        raise MeasurementBookError("Corrupt xl/sharedStrings.xml in measurement workbook") from exc
    strings: list[str] = []
    for elem in root:
        if _local_name(elem.tag) == "si":
            strings.append(_extract_si_text(elem))
    return strings


def _parse_workbook_sheet_targets(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    names = set(zf.namelist())
    if "xl/workbook.xml" not in names:
        raise MeasurementBookError("Invalid .xlsx workbook: missing xl/workbook.xml")
    if "xl/_rels/workbook.xml.rels" not in names:
        raise MeasurementBookError("Invalid .xlsx workbook: missing xl/_rels/workbook.xml.rels")

    try:
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    except ET.ParseError as exc:
        raise MeasurementBookError("Corrupt workbook XML metadata in .xlsx archive") from exc

    rel_targets: dict[str, str] = {}
    for rel in rels_root:
        if _local_name(rel.tag) != "Relationship":
            continue
        rel_id = rel.attrib.get("Id")
        target = rel.attrib.get("Target")
        if rel_id and target:
            normalized_target = target.replace("\\", "/")
            if normalized_target.startswith("/"):
                zip_target = normalized_target.lstrip("/")
            else:
                zip_target = posixpath.normpath(posixpath.join("xl", normalized_target))
                if zip_target not in names and normalized_target in names:
                    zip_target = normalized_target
            rel_targets[rel_id] = zip_target

    sheet_entries: list[tuple[str, str]] = []
    seen_names: set[str] = set()
    for elem in wb_root.iter():
        if _local_name(elem.tag) != "sheet":
            continue
        sheet_name = elem.attrib.get("name")
        rel_id = _attr_by_local_name(elem, "id")
        if not sheet_name or not rel_id:
            raise MeasurementBookError("Malformed <sheet> entry in xl/workbook.xml")
        if sheet_name in seen_names:
            raise MeasurementBookError(f"Duplicate sheet name in workbook: {sheet_name!r}")
        if rel_id not in rel_targets:
            raise MeasurementBookError(
                f"Sheet {sheet_name!r} references missing relationship {rel_id!r}"
            )
        target_path = rel_targets[rel_id]
        if target_path not in names:
            raise MeasurementBookError(
                f"Sheet {sheet_name!r} points to missing XML part {target_path!r}"
            )
        seen_names.add(sheet_name)
        sheet_entries.append((sheet_name, target_path))

    if not sheet_entries:
        raise MeasurementBookError("Workbook contains no worksheets")
    return sheet_entries


def _parse_cell_value(cell: ET.Element, shared_strings: list[str]) -> object:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        for child in cell:
            if _local_name(child.tag) == "is":
                return _extract_si_text(child)
        return ""

    raw_val: str | None = None
    for child in cell:
        if _local_name(child.tag) == "v":
            raw_val = child.text
            break

    if raw_val is None:
        return None

    if cell_type == "s":
        idx = int(raw_val)
        if idx < 0 or idx >= len(shared_strings):
            raise MeasurementBookError(f"Shared string index {idx} out of range")
        return shared_strings[idx]
    if cell_type == "b":
        return raw_val.strip() == "1"
    if cell_type in ("str", "d", "e"):
        return raw_val

    stripped = raw_val.strip()
    if not stripped:
        return None
    if stripped.lstrip("+-").isdigit():
        return int(stripped)
    return float(stripped)


def _trim_trailing_empty(row: list[object]) -> list[object]:
    end = len(row)
    while end > 0:
        tail = row[end - 1]
        if tail is not None and not (isinstance(tail, str) and not tail.strip()):
            break
        end -= 1
    return row[:end]


def _parse_worksheet_rows(
    xml_bytes: bytes,
    shared_strings: list[str],
    *,
    sheet_name: str,
) -> list[list[object]]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise MeasurementBookError(f"Corrupt XML in worksheet {sheet_name!r}") from exc

    rows: list[list[object]] = []
    for elem in root.iter():
        if _local_name(elem.tag) != "row":
            continue
        row_values: list[object] = []
        next_col = 0
        for cell in elem:
            if _local_name(cell.tag) != "c":
                continue
            ref = cell.attrib.get("r")
            col_idx = _col_ref_to_index(ref) if ref else next_col
            while len(row_values) <= col_idx:
                row_values.append(None)
            row_values[col_idx] = _parse_cell_value(cell, shared_strings)
            next_col = col_idx + 1
        trimmed = _trim_trailing_empty(row_values)
        if trimmed:
            rows.append(trimmed)
    return rows


def parse_xlsx_sheets(raw_bytes: bytes) -> dict[str, list[list[object]]]:
    """Parse an .xlsx byte buffer into an ordered mapping of sheet_name -> non-empty rows."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            shared_strings = _parse_shared_strings(zf)
            sheet_targets = _parse_workbook_sheet_targets(zf)
            return {
                sheet_name: _parse_worksheet_rows(
                    zf.read(target_path),
                    shared_strings,
                    sheet_name=sheet_name,
                )
                for sheet_name, target_path in sheet_targets
            }
    except zipfile.BadZipFile as exc:
        raise MeasurementBookError("Measurement workbook is not a valid .xlsx ZIP archive") from exc


def _require_finite_float(value: object, *, field_name: str, context: str) -> float:
    if isinstance(value, bool):
        raise MeasurementBookError(f"{field_name} in {context} must be numeric, got boolean")
    if isinstance(value, (int, float)):
        numeric = float(value)
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise MeasurementBookError(f"{field_name} in {context} is empty")
        try:
            numeric = float(stripped)
        except ValueError as exc:
            raise MeasurementBookError(
                f"{field_name} in {context} must be numeric, got {value!r}"
            ) from exc
    else:
        raise MeasurementBookError(
            f"{field_name} in {context} must be numeric, got {type(value).__name__}"
        )
    if not isfinite(numeric):
        raise MeasurementBookError(f"{field_name} in {context} must be finite, got {value!r}")
    return numeric


def _optional_finite_float(value: object, *, field_name: str, context: str) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return _require_finite_float(value, field_name=field_name, context=context)


def _format_curve_id(raw_id: object, fallback_index: int) -> str:
    if raw_id is None:
        return f"IV{fallback_index + 1}"
    if isinstance(raw_id, bool):
        raise MeasurementBookError(f"Invalid boolean CurveID at Info row {fallback_index + 1}")
    if isinstance(raw_id, float) and raw_id.is_integer():
        return str(int(raw_id))
    text = str(raw_id).strip()
    return text if text else f"IV{fallback_index + 1}"


def _resolve_curve_sheet_name(
    *,
    curve_id: str,
    row_index: int,
    available_sheets: Mapping[str, list[list[object]]],
    info_sheet_name: str,
) -> str:
    candidates: list[str] = []
    if curve_id != info_sheet_name:
        candidates.append(curve_id)
    if curve_id.isdigit():
        iv_prefixed = f"IV{curve_id}"
        if iv_prefixed not in candidates:
            candidates.append(iv_prefixed)
    canonical_name = f"IV{row_index + 1}"
    if canonical_name not in candidates:
        candidates.append(canonical_name)

    for candidate in candidates:
        if candidate in available_sheets and candidate != info_sheet_name:
            return candidate

    raise MissingSheetError(
        f"Missing curve sheet for Info row {row_index + 1} (CurveID={curve_id!r}); "
        f"tried {candidates}"
    )


def _extract_workbook_identity(
    info_records: list[dict[str, object]],
    explicit_override: str | None,
) -> str | None:
    if explicit_override is not None:
        stripped = explicit_override.strip()
        if not stripped:
            raise PlateIdentityError("Provided module_identity cannot be blank")
        return stripped

    for col in _IDENTITY_COLUMN_CANDIDATES:
        values = [
            str(rec[col]).strip()
            for rec in info_records
            if col in rec and rec[col] is not None and str(rec[col]).strip()
        ]
        if not values:
            continue
        unique_values = set(values)
        if len(unique_values) > 1:
            raise PlateIdentityError(
                f"Inconsistent module identity values in Info column {col!r}: "
                f"{sorted(unique_values)}"
            )
        return values[0]
    return None


def _parse_curve_sheet(
    sheet_name: str,
    curve_id: str,
    rows: list[list[object]],
) -> MeasuredCurve:
    if len(rows) < 2:
        raise MeasurementBookError(
            f"Curve sheet {sheet_name!r} must contain a header row and at least one data point"
        )
    header = tuple(str(cell).strip() if cell is not None else "" for cell in rows[0][:3])
    if len(rows[0]) < 3 or (
        header != CURVE_CANONICAL_COLUMNS and header != CURVE_LEGACY_ALIAS_COLUMNS
    ):
        raise MeasurementBookError(
            f"Curve sheet {sheet_name!r} has invalid columns {rows[0]!r}; "
            f"expected {CURVE_CANONICAL_COLUMNS} or {CURVE_LEGACY_ALIAS_COLUMNS}"
        )

    volts: list[float] = []
    amps: list[float] = []
    watts: list[float] = []
    for point_idx, row in enumerate(rows[1:], start=2):
        if len(row) < 3:
            raise MeasurementBookError(
                f"Curve sheet {sheet_name!r} row {point_idx} has fewer than 3 columns"
            )
        ctx = f"sheet {sheet_name!r} row {point_idx}"
        volts.append(_require_finite_float(row[0], field_name=header[0], context=ctx))
        amps.append(_require_finite_float(row[1], field_name=header[1], context=ctx))
        watts.append(_require_finite_float(row[2], field_name=header[2], context=ctx))

    return MeasuredCurve(
        sheet_name=sheet_name,
        curve_id=curve_id,
        volts=tuple(volts),
        amps=tuple(amps),
        watts=tuple(watts),
    )


def load_measurement_book_bytes(
    raw_bytes: bytes,
    *,
    info_sheet_name: str = DEFAULT_INFO_SHEET_NAME,
    module_identity: str | None = None,
    expected_sha256: str | None = None,
    source_id: str = "s7_measurement_book",
    record_id: str = "workbook",
    source_path: Path | None = None,
) -> LoadedMeasurementBook:
    """Load and validate a measurement .xlsx workbook from exact bytes.

    Locates ``info_sheet_name`` by name (never by position), resolves each curve sheet by name,
    and preserves the exact original bytes and SHA-256 digest.
    """
    if not info_sheet_name.strip():
        raise MeasurementBookError("info_sheet_name must be non-empty")
    if not raw_bytes:
        raise MeasurementBookError("Measurement workbook bytes cannot be empty")
    digest = sha256(raw_bytes).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise MeasurementBookError(
            f"Measurement workbook SHA-256 mismatch: expected {expected_sha256}, got {digest}"
        )

    sheets = parse_xlsx_sheets(raw_bytes)
    sheet_names = tuple(sheets.keys())

    # R-03 safeguard: locate Info strictly by sheet name, never by tab position.
    if info_sheet_name not in sheets:
        raise MissingSheetError(
            f"Missing required {info_sheet_name!r} sheet (available sheets: {sheet_names})"
        )

    raw_info_rows = sheets[info_sheet_name]
    if len(raw_info_rows) < 2:
        raise MeasurementBookError(
            f"Sheet {info_sheet_name!r} must contain headers and at least one measurement row"
        )

    info_columns = tuple(str(col).strip() if col is not None else "" for col in raw_info_rows[0])
    if any(not col for col in info_columns):
        raise MeasurementBookError(f"Sheet {info_sheet_name!r} contains blank column headers")
    if len(set(info_columns)) != len(info_columns):
        raise MeasurementBookError(f"Sheet {info_sheet_name!r} contains duplicate column headers")

    missing_cols = [col for col in INFO_REQUIRED_COLUMNS if col not in info_columns]
    if missing_cols:
        raise MeasurementBookError(
            f"Sheet {info_sheet_name!r} is missing required columns: {missing_cols}"
        )

    info_records: list[dict[str, object]] = []
    for row_idx, raw_row in enumerate(raw_info_rows[1:], start=1):
        padded = list(raw_row) + [None] * (len(info_columns) - len(raw_row))
        if len(padded) > len(info_columns):
            raise MeasurementBookError(
                f"Sheet {info_sheet_name!r} row {row_idx + 1} has more cells than header columns"
            )
        info_records.append(dict(zip(info_columns, padded, strict=True)))

    resolved_identity = _extract_workbook_identity(info_records, module_identity)

    parsed_info_rows: list[MeasurementInfoRow] = []
    parsed_curves: list[MeasuredCurve] = []
    seen_curve_sheets: set[str] = set()

    for idx, rec in enumerate(info_records):
        ctx = f"{info_sheet_name!r} row {idx + 2}"
        curve_id = _format_curve_id(rec.get("CurveID"), idx)
        curve_sheet = _resolve_curve_sheet_name(
            curve_id=curve_id,
            row_index=idx,
            available_sheets=sheets,
            info_sheet_name=info_sheet_name,
        )
        if curve_sheet in seen_curve_sheets:
            raise MeasurementBookError(
                f"Multiple Info rows resolve to the same curve sheet {curve_sheet!r}"
            )
        seen_curve_sheets.add(curve_sheet)

        voc_v = _require_finite_float(rec["Voc"], field_name="Voc", context=ctx)
        irrad1 = _require_finite_float(rec["Irrad1"], field_name="Irrad1", context=ctx)
        temp1 = _require_finite_float(rec["Temp1"], field_name="Temp1", context=ctx)
        temp2 = _require_finite_float(rec["Temp2"], field_name="Temp2", context=ctx)
        isc_a = _optional_finite_float(rec.get("Isc"), field_name="Isc", context=ctx)
        power_w = _optional_finite_float(rec.get("Power"), field_name="Power", context=ctx)

        curve = _parse_curve_sheet(curve_sheet, curve_id, sheets[curve_sheet])
        parsed_curves.append(curve)
        parsed_info_rows.append(
            MeasurementInfoRow(
                row_index=idx,
                curve_sheet_name=curve_sheet,
                curve_id=curve_id,
                voc_v=voc_v,
                irrad1_w_m2=irrad1,
                temp1_c=temp1,
                temp2_c=temp2,
                isc_a=isc_a,
                power_w=power_w,
                normalized=rec.get("Normalized"),
                date_time=rec.get("Date/Time"),
                raw_fields=MappingProxyType(dict(rec)),
            )
        )

    contract = MeasurementBook(
        source_record=SourceRecord(
            source_id=source_id,
            snapshot_sha256=digest,
            record_id=record_id,
        ),
        info_sheet_name=info_sheet_name,
        module_identity=resolved_identity,
        sheet_names=sheet_names,
    )

    return LoadedMeasurementBook(
        raw_bytes=raw_bytes,
        sha256=digest,
        byte_length=len(raw_bytes),
        sheet_names=sheet_names,
        info_sheet_name=info_sheet_name,
        info_columns=info_columns,
        info_rows=tuple(parsed_info_rows),
        curves=tuple(parsed_curves),
        module_identity=resolved_identity,
        source_path=source_path,
        contract=contract,
    )


def load_measurement_book(
    path: Path,
    *,
    info_sheet_name: str = DEFAULT_INFO_SHEET_NAME,
    module_identity: str | None = None,
    expected_sha256: str | None = None,
    source_id: str = "s7_measurement_book",
    record_id: str = "workbook",
) -> LoadedMeasurementBook:
    """Read an .xlsx measurement workbook from disk while preserving its exact bytes."""
    raw_bytes, digest = read_measurement_book_bytes(path, expected_sha256=expected_sha256)
    return load_measurement_book_bytes(
        raw_bytes,
        info_sheet_name=info_sheet_name,
        module_identity=module_identity,
        expected_sha256=digest,
        source_id=source_id,
        record_id=record_id,
        source_path=path,
    )


def _normalize_confirmation_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_folded = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(ascii_folded.strip().casefold().split())


def _is_valid_user_confirmation(user_confirmation: object) -> bool:
    if user_confirmation is None:
        return False
    if not isinstance(user_confirmation, str):
        raise PlateIdentityError(
            "user_confirmation must be the exact confirmation text "
            f"{USER_SAME_MODULE_CONFIRMATION!r} (R-04)"
        )
    return _normalize_confirmation_text(user_confirmation) == USER_SAME_MODULE_CONFIRMATION


def missing_plate_identity_fields(
    book: LoadedMeasurementBook,
    *,
    plate_identity: str | None = None,
) -> tuple[str, ...]:
    """Return missing R-04 module plate identity fields for a workbook and target plate."""
    normalized_plate_id = plate_identity.strip() if plate_identity is not None else None
    if plate_identity is not None and not normalized_plate_id:
        raise PlateIdentityError("plate_identity cannot be blank")
    missing: list[str] = []
    if book.module_identity is None:
        missing.append("workbook.module_identity")
    if normalized_plate_id is None:
        missing.append("plate_identity")
    return tuple(missing)


def _format_missing_plate_warning(
    missing_fields: tuple[str, ...],
    *,
    rejected_confirmation: str | None = None,
) -> str:
    listed = "; ".join(_MISSING_FIELD_DESCRIPTIONS.get(field, field) for field in missing_fields)
    prefix = (
        f"Confirmacion recibida ({rejected_confirmation!r}) no valida. "
        if rejected_confirmation is not None
        else ""
    )
    return (
        f"{prefix}Faltan datos de placa del modulo para verificar identidad (R-04): {listed}. "
        "No se verifico contra placa. "
        "Para continuar bajo su responsabilidad, confirme exactamente: "
        f"{USER_SAME_MODULE_CONFIRMATION!r}."
    )


def validate_plate_workbook_identity(
    book: LoadedMeasurementBook,
    placa: Placa,
    *,
    plate_identity: str | None = None,
    require_explicit_identity: bool = False,
    user_confirmation: str | None = None,
    voc_ratio_bounds: tuple[float, float] = (0.65, 1.25),
    isc_ratio_bounds: tuple[float, float] = (0.60, 1.40),
    power_ratio_bounds: tuple[float, float] = (0.50, 1.40),
) -> PlateIdentityValidation:
    """Validate R-04 plate-to-workbook identity via strict plate match or user confirmation.

    Strict mode verifies both explicit ``module_identity`` vs ``plate_identity`` and electrical
    consistency (``Voc``, irradiance-scaled ``Isc``, irradiance-scaled ``Pmp``) against ``Placa``.
    When module plate identity data are missing (and ``require_explicit_identity`` is False),
    never returns ``passed=True`` silently: requires explicit confirmation
    ``'si, las mediciones son del mismo modulo'`` and records which path was used.
    """
    missing_fields = missing_plate_identity_fields(book, plate_identity=plate_identity)
    normalized_plate_id = plate_identity.strip() if plate_identity is not None else None
    wb_id = book.module_identity

    if require_explicit_identity and missing_fields:
        raise PlateIdentityError(
            "Explicit module identity is required for both workbook and Placa (R-04): "
            f"missing {', '.join(missing_fields)}"
        )
    if not missing_fields:
        assert wb_id is not None and normalized_plate_id is not None
        if wb_id != normalized_plate_id:
            raise PlateIdentityError(
                f"Workbook module identity {wb_id!r} does not match plate identity "
                f"{normalized_plate_id!r} (R-04)"
            )

    pairs = list(zip(book.info_rows, book.curves, strict=True))
    high_irrad_pairs = [(row, curve) for row, curve in pairs if row.irrad1_w_m2 >= 100.0]
    selected_pairs = (
        high_irrad_pairs
        if high_irrad_pairs
        else [(row, curve) for row, curve in pairs if row.irrad1_w_m2 > 0.0]
    )
    if not selected_pairs:
        raise PlateIdentityError(
            "Cannot validate plate-workbook electrical identity without positive Irrad1 rows (R-04)"
        )

    voc_ratios: list[float] = []
    isc_stc_ratios: list[float] = []
    pmax_stc_ratios: list[float] = []

    for row, curve in selected_pairs:
        irrad_factor = 1000.0 / row.irrad1_w_m2
        voc_ratios.append(row.voc_v / placa.v_oc_v)
        isc_stc_ratios.append((curve.i_sc_a * irrad_factor) / placa.i_sc_a)
        pmax_stc_ratios.append((curve.p_mp_w * irrad_factor) / placa.p_max_w)

    med_voc = median(voc_ratios)
    med_isc = median(isc_stc_ratios)
    med_pmax = median(pmax_stc_ratios)

    failures: list[str] = []
    if not (voc_ratio_bounds[0] <= med_voc <= voc_ratio_bounds[1]):
        failures.append(
            f"Voc ratio {med_voc:.3f} outside [{voc_ratio_bounds[0]}, {voc_ratio_bounds[1]}] "
            f"(plate Voc={placa.v_oc_v} V)"
        )
    if not (isc_ratio_bounds[0] <= med_isc <= isc_ratio_bounds[1]):
        failures.append(
            f"STC-scaled Isc ratio {med_isc:.3f} outside "
            f"[{isc_ratio_bounds[0]}, {isc_ratio_bounds[1]}] (plate Isc={placa.i_sc_a} A)"
        )
    if not (power_ratio_bounds[0] <= med_pmax <= power_ratio_bounds[1]):
        failures.append(
            f"STC-scaled Pmax ratio {med_pmax:.3f} outside "
            f"[{power_ratio_bounds[0]}, {power_ratio_bounds[1]}] (plate Pmax={placa.p_max_w} W)"
        )

    if failures:
        raise PlateIdentityError(
            "Workbook measurements do not match Placa nameplate (R-04): " + "; ".join(failures)
        )

    if not missing_fields:
        return PlateIdentityValidation(
            passed=True,
            module_identity_checked=True,
            plate_identity=normalized_plate_id,
            workbook_identity=wb_id,
            compared_curves=len(selected_pairs),
            median_voc_ratio=med_voc,
            median_isc_stc_ratio=med_isc,
            median_pmax_stc_ratio=med_pmax,
            verification_mode="strict_plate_verified",
            verified_against_plate=True,
            confirmed_by_user=False,
            requires_user_confirmation=False,
            missing_plate_fields=(),
            warning=None,
            required_confirmation_phrase=None,
        )

    if _is_valid_user_confirmation(user_confirmation):
        return PlateIdentityValidation(
            passed=True,
            module_identity_checked=False,
            plate_identity=normalized_plate_id,
            workbook_identity=wb_id,
            compared_curves=len(selected_pairs),
            median_voc_ratio=med_voc,
            median_isc_stc_ratio=med_isc,
            median_pmax_stc_ratio=med_pmax,
            verification_mode="user_confirmed_unverified",
            verified_against_plate=False,
            confirmed_by_user=True,
            requires_user_confirmation=False,
            missing_plate_fields=missing_fields,
            warning=(
                f"Identidad confirmada por el usuario ({USER_SAME_MODULE_CONFIRMATION!r}) "
                "y no verificada contra placa (R-04); datos de placa faltantes: "
                f"{', '.join(missing_fields)}."
            ),
            required_confirmation_phrase=USER_SAME_MODULE_CONFIRMATION,
        )

    return PlateIdentityValidation(
        passed=False,
        module_identity_checked=False,
        plate_identity=normalized_plate_id,
        workbook_identity=wb_id,
        compared_curves=len(selected_pairs),
        median_voc_ratio=med_voc,
        median_isc_stc_ratio=med_isc,
        median_pmax_stc_ratio=med_pmax,
        verification_mode="unverified_pending_confirmation",
        verified_against_plate=False,
        confirmed_by_user=False,
        requires_user_confirmation=True,
        missing_plate_fields=missing_fields,
        warning=_format_missing_plate_warning(
            missing_fields,
            rejected_confirmation=user_confirmation if user_confirmation is not None else None,
        ),
        required_confirmation_phrase=USER_SAME_MODULE_CONFIRMATION,
    )
