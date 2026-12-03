"""Tests for S7 measurement workbook loading, byte preservation, and R-04 identity checks."""

import io
import socket
import zipfile
from hashlib import sha256
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import pytest

from sunergy.contracts import MeasurementBook, Placa
from sunergy.iv import calculate_ci_iv
from sunergy.measurements import (
    INFO_LEGACY_COLUMNS,
    MEASUREMENTS_BOOK_ENV_VAR,
    USER_SAME_MODULE_CONFIRMATION,
    LoadedMeasurementBook,
    MeasurementBookError,
    MeasurementBookNotFoundError,
    MissingSheetError,
    PlateIdentityError,
    load_measurement_book,
    load_measurement_book_bytes,
    missing_plate_identity_fields,
    resolve_measurement_book_path,
    validate_plate_workbook_identity,
)
from sunergy.plate import ManualPlateInput, build_manual_plate, build_preset_plate


def _col_letter(zero_based_col: int) -> str:
    idx = zero_based_col + 1
    letters: list[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def _build_synthetic_xlsx_bytes(
    sheets: list[tuple[str, list[list[object]]]],
    *,
    use_shared_strings: bool = True,
    sparse_trailing_empty: bool = False,
) -> bytes:
    """Create a minimal valid OOXML .xlsx byte payload in memory using only stdlib."""
    shared_strings: list[str] = []
    shared_index: dict[str, int] = {}

    def _intern(text: str) -> int:
        if text not in shared_index:
            shared_index[text] = len(shared_strings)
            shared_strings.append(text)
        return shared_index[text]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        wb_sheets_xml: list[str] = []
        rels_xml: list[str] = []
        overrides_xml: list[str] = [
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        ]

        for idx, (sheet_name, rows) in enumerate(sheets, start=1):
            rid = f"rId{idx}"
            target = f"worksheets/sheet{idx}.xml"
            wb_sheets_xml.append(
                f'<sheet name="{escape(sheet_name)}" sheetId="{idx}" r:id="{rid}"/>'
            )
            rels_xml.append(
                f'<Relationship Id="{rid}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/worksheet" '
                f'Target="{target}"/>'
            )
            overrides_xml.append(
                f'<Override PartName="/xl/{target}" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )

            row_xml_parts: list[str] = []
            for r_idx, row in enumerate(rows, start=1):
                cell_parts: list[str] = []
                for c_idx, value in enumerate(row):
                    if value is None:
                        continue
                    ref = f"{_col_letter(c_idx)}{r_idx}"
                    if isinstance(value, bool):
                        cell_parts.append(f'<c r="{ref}" t="b"><v>{int(value)}</v></c>')
                    elif isinstance(value, (int, float)):
                        cell_parts.append(f'<c r="{ref}" t="n"><v>{value}</v></c>')
                    else:
                        text = str(value)
                        if use_shared_strings:
                            s_idx = _intern(text)
                            cell_parts.append(f'<c r="{ref}" t="s"><v>{s_idx}</v></c>')
                        else:
                            cell_parts.append(
                                f'<c r="{ref}" t="inlineStr"><is><t>{escape(text)}</t></is></c>'
                            )
                if sparse_trailing_empty:
                    empty_ref = f"{_col_letter(len(row))}{r_idx}"
                    cell_parts.append(f'<c r="{empty_ref}"/>')
                row_xml_parts.append(f'<row r="{r_idx}">{"".join(cell_parts)}</row>')

            if sparse_trailing_empty:
                trailing_r = len(rows) + 1
                row_xml_parts.append(f'<row r="{trailing_r}"><c r="A{trailing_r}"/></row>')

            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData>{''.join(row_xml_parts)}</sheetData>"
                "</worksheet>"
            )
            zf.writestr(f"xl/{target}", sheet_xml.encode("utf-8"))

        if use_shared_strings:
            ss_rid = f"rId{len(sheets) + 1}"
            rels_xml.append(
                f'<Relationship Id="{ss_rid}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/sharedStrings" '
                'Target="sharedStrings.xml"/>'
            )
            overrides_xml.append(
                '<Override PartName="/xl/sharedStrings.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
            )
            si_parts = "".join(f"<si><t>{escape(s)}</t></si>" for s in shared_strings)
            ss_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                f'count="{len(shared_strings)}" uniqueCount="{len(shared_strings)}">'
                f"{si_parts}</sst>"
            )
            zf.writestr("xl/sharedStrings.xml", ss_xml.encode("utf-8"))

        wb_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<sheets>{''.join(wb_sheets_xml)}</sheets>"
            "</workbook>"
        )
        zf.writestr("xl/workbook.xml", wb_xml.encode("utf-8"))

        wb_rels_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{''.join(rels_xml)}"
            "</Relationships>"
        )
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml.encode("utf-8"))

        root_rels_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/>'
            "</Relationships>"
        )
        zf.writestr("_rels/.rels", root_rels_xml.encode("utf-8"))

        content_types_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" '
            'ContentType="application/vnd.openxmlformats-officedocument.package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f"{''.join(overrides_xml)}"
            "</Types>"
        )
        zf.writestr("[Content_Types].xml", content_types_xml.encode("utf-8"))

    return buf.getvalue()


def _synthetic_sheets_for_250w_module(
    *,
    info_position: str = "last",
    reverse_curves: bool = False,
    omit_info: bool = False,
    omit_curve: str | None = None,
    include_module_col: str | None = None,
) -> list[tuple[str, list[list[object]]]]:
    """Build synthetic Info + IV1/IV2 sheets matching a 250 W (Prueba_Temixco-like) module."""
    headers: list[object] = list(INFO_LEGACY_COLUMNS)
    row1: list[object] = [
        1,
        0,
        "2024-05-01T12:00:00",
        210.0,
        7.78,
        36.10,
        7.30,
        28.77,
        0.748,
        900.0,
        42.0,
        44.0,
    ]
    row2: list[object] = [
        2,
        0,
        "2024-05-01T12:15:00",
        186.0,
        6.92,
        35.40,
        6.50,
        28.62,
        0.759,
        800.0,
        45.0,
        47.0,
    ]
    if include_module_col is not None:
        headers.append("Module")
        row1.append(include_module_col)
        row2.append(include_module_col)

    info_sheet: tuple[str, list[list[object]]] = ("Info", [headers, row1, row2])
    iv1_sheet: tuple[str, list[list[object]]] = (
        "IV1",
        [
            ["Volts", "Amps", "Watts"],
            [0.0, 7.78, 0.0],
            [28.77, 7.30, 210.02],
            [36.10, 0.0, 0.0],
        ],
    )
    iv2_sheet: tuple[str, list[list[object]]] = (
        "IV2",
        [
            ["Volts", "Amps", "Watts"],
            [0.0, 6.92, 0.0],
            [28.62, 6.50, 186.03],
            [35.40, 0.0, 0.0],
        ],
    )

    curve_sheets: list[tuple[str, list[list[object]]]] = (
        [iv2_sheet, iv1_sheet] if reverse_curves else [iv1_sheet, iv2_sheet]
    )
    if omit_curve is not None:
        curve_sheets = [(name, rows) for name, rows in curve_sheets if name != omit_curve]

    if omit_info:
        return curve_sheets
    if info_position == "first":
        return [info_sheet, *curve_sheets]
    if info_position == "middle":
        return [curve_sheets[0], info_sheet, *curve_sheets[1:]]
    return [*curve_sheets, info_sheet]


def _make_570w_plate() -> Placa:
    """570 W nameplate matching the legacy UI mismatch example (227/250 W vs 570 W)."""
    return build_manual_plate(
        ManualPlateInput(
            p_max_w=570.0,
            v_mp_v=38.5,
            i_mp_a=14.79,
            v_oc_v=45.8,
            i_sc_a=15.85,
            alpha_sc_percent_per_c=0.04,
            beta_voc_percent_per_c=-0.25,
            gamma_pmp_percent_per_c=-0.34,
            cells_in_series=66,
            temp_ref_c=25.0,
            cell_type="monoSi",
        )
    )


def test_real_measurement_book_from_env_or_skip(monkeypatch: pytest.MonkeyPatch) -> None:
    """Validate real local workbook when SUNERGY_MEASUREMENTS_BOOK is provided; otherwise skip."""

    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in measurement workbook tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    book_path = resolve_measurement_book_path()
    if book_path is None:
        pytest.skip(
            f"{MEASUREMENTS_BOOK_ENV_VAR} is not set; local real measurement workbook not provided"
        )
    if not book_path.is_file():
        pytest.skip(f"{MEASUREMENTS_BOOK_ENV_VAR} target does not exist: {book_path}")

    original_bytes = book_path.read_bytes()
    original_mtime_ns = book_path.stat().st_mtime_ns
    expected_sha = sha256(original_bytes).hexdigest()

    book = load_measurement_book(book_path)

    assert book.info_sheet_name == "Info"
    assert "Info" in book.sheet_names
    assert book.raw_bytes == original_bytes
    assert book.sha256 == expected_sha
    assert book.byte_length == len(original_bytes)
    assert book_path.read_bytes() == original_bytes
    assert book_path.stat().st_mtime_ns == original_mtime_ns

    assert len(book.info_rows) > 0
    assert len(book.curves) == len(book.info_rows)
    assert book.contract.capture_validation_status == "unvalidated_against_capture"
    assert book.contract.source_record is not None
    assert book.contract.source_record.snapshot_sha256 == expected_sha

    # Verify R-04 rejects an obviously mismatched synthetic Placa without assuming real nameplate.
    sample_voc = book.info_rows[0].voc_v
    sample_isc = max(curve.i_sc_a for curve in book.curves)
    sample_pmax = max(curve.p_mp_w for curve in book.curves)
    absurd_plate = build_manual_plate(
        ManualPlateInput(
            p_max_w=max(sample_pmax * 10.0, 5000.0),
            v_mp_v=max(sample_voc * 8.0, 320.0),
            i_mp_a=max(sample_isc * 2.0, 20.0),
            v_oc_v=max(sample_voc * 10.0, 400.0),
            i_sc_a=max(sample_isc * 2.2, 22.0),
            alpha_sc_percent_per_c=0.04,
            beta_voc_percent_per_c=-0.30,
            gamma_pmp_percent_per_c=-0.40,
            cells_in_series=60,
            temp_ref_c=25.0,
            cell_type="monoSi",
        )
    )
    with pytest.raises(PlateIdentityError, match="R-04"):
        validate_plate_workbook_identity(book, absurd_plate)


@pytest.mark.parametrize("info_position", ["last", "first", "middle"])
def test_synthetic_workbook_locates_info_by_name_even_when_sheets_reordered(
    tmp_path: Path,
    info_position: str,
) -> None:
    """Hojas desordenadas: Info and IV1/IV2 resolve by name regardless of workbook tab order."""
    raw_bytes = _build_synthetic_xlsx_bytes(
        _synthetic_sheets_for_250w_module(
            info_position=info_position,
            reverse_curves=(info_position != "last"),
        ),
        use_shared_strings=(info_position != "middle"),
        sparse_trailing_empty=(info_position == "middle"),
    )
    xlsx_path = tmp_path / f"reordered_{info_position}.xlsx"
    xlsx_path.write_bytes(raw_bytes)
    mtime_before = xlsx_path.stat().st_mtime_ns

    book: LoadedMeasurementBook = load_measurement_book(xlsx_path)

    assert book.info_sheet_name == "Info"
    assert book.raw_bytes == raw_bytes
    assert book.sha256 == sha256(raw_bytes).hexdigest()
    assert xlsx_path.read_bytes() == raw_bytes
    assert xlsx_path.stat().st_mtime_ns == mtime_before

    assert len(book.info_rows) == 2
    assert [row.curve_sheet_name for row in book.info_rows] == ["IV1", "IV2"]
    assert [curve.sheet_name for curve in book.curves] == ["IV1", "IV2"]
    assert book.curves[0].p_mp_w == pytest.approx(210.02)
    assert book.curves[1].p_mp_w == pytest.approx(186.03)
    assert book.curve_by_name("IV1").v_oc_v == pytest.approx(36.10)
    assert book.curve_by_name("IV2").v_oc_v == pytest.approx(35.40)

    info_df = book.info_dataframe()
    assert list(info_df.columns) == list(INFO_LEGACY_COLUMNS)
    assert len(info_df) == 2
    assert list(book.curve_by_name("IV1").to_dataframe().columns) == ["Volts", "Amps", "Watts"]

    assert isinstance(book.contract, MeasurementBook)
    assert book.contract.sheet_names == book.sheet_names
    assert book.contract.source_record is not None
    assert book.contract.source_record.snapshot_sha256 == book.sha256

    validation = validate_plate_workbook_identity(book, build_preset_plate())
    assert validation.passed is False
    assert validation.verification_mode == "unverified_pending_confirmation"
    assert validation.requires_user_confirmation is True
    assert validation.missing_plate_fields == ("workbook.module_identity", "plate_identity")
    assert validation.warning is not None
    assert USER_SAME_MODULE_CONFIRMATION in validation.warning
    assert validation.compared_curves == 2


def test_missing_info_or_curve_sheet_raises_missing_sheet_error(tmp_path: Path) -> None:
    """Hoja ausente: missing 'Info' or missing referenced curve sheet fails explicitly."""
    no_info_path = tmp_path / "no_info.xlsx"
    no_info_path.write_bytes(
        _build_synthetic_xlsx_bytes(_synthetic_sheets_for_250w_module(omit_info=True))
    )
    with pytest.raises(MissingSheetError, match="Info"):
        load_measurement_book(no_info_path)

    no_iv2_path = tmp_path / "missing_iv2.xlsx"
    no_iv2_path.write_bytes(
        _build_synthetic_xlsx_bytes(_synthetic_sheets_for_250w_module(omit_curve="IV2"))
    )
    with pytest.raises(MissingSheetError, match="IV2"):
        load_measurement_book(no_iv2_path)

    with pytest.raises(MeasurementBookNotFoundError):
        load_measurement_book(tmp_path / "does_not_exist.xlsx")


def test_wrong_plate_rejected_by_electrical_and_explicit_identity(tmp_path: Path) -> None:
    """Placa equivocada (R-04): rejects mismatched power/Voc/Isc and mismatched identity."""
    workbook_path = tmp_path / "measured_250w.xlsx"
    workbook_path.write_bytes(
        _build_synthetic_xlsx_bytes(_synthetic_sheets_for_250w_module(info_position="first"))
    )
    book_250w = load_measurement_book(workbook_path)

    wrong_570w_plate = _make_570w_plate()
    with pytest.raises(PlateIdentityError, match="R-04"):
        validate_plate_workbook_identity(book_250w, wrong_570w_plate)

    # Without explicit identity in workbook, require_explicit_identity=True must also reject.
    with pytest.raises(PlateIdentityError, match="Explicit module identity is required"):
        validate_plate_workbook_identity(
            book_250w,
            build_preset_plate(),
            plate_identity="Prueba-250W",
            require_explicit_identity=True,
        )

    # With explicit Module column in Info, matching identity passes and wrong identity fails.
    identified_path = tmp_path / "identified_250w.xlsx"
    identified_path.write_bytes(
        _build_synthetic_xlsx_bytes(
            _synthetic_sheets_for_250w_module(include_module_col="Prueba-250W")
        )
    )
    identified_book = load_measurement_book(identified_path)
    assert identified_book.module_identity == "Prueba-250W"

    ok = validate_plate_workbook_identity(
        identified_book,
        build_preset_plate(),
        plate_identity="Prueba-250W",
        require_explicit_identity=True,
    )
    assert ok.passed is True
    assert ok.module_identity_checked is True
    assert ok.workbook_identity == "Prueba-250W"

    with pytest.raises(PlateIdentityError, match="does not match plate identity"):
        validate_plate_workbook_identity(
            identified_book,
            build_preset_plate(),
            plate_identity="OtherBrand-250W",
        )


def test_bytes_integrity_and_malformed_workbook_errors(tmp_path: Path) -> None:
    """Rejects hash mismatch, corrupt ZIP bytes, and malformed Info/curve columns."""
    raw_bytes = _build_synthetic_xlsx_bytes(_synthetic_sheets_for_250w_module())
    expected_sha = sha256(raw_bytes).hexdigest()

    loaded = load_measurement_book_bytes(raw_bytes, expected_sha256=expected_sha)
    assert loaded.raw_bytes == raw_bytes

    with pytest.raises(MeasurementBookError, match="SHA-256 mismatch"):
        load_measurement_book_bytes(raw_bytes, expected_sha256="0" * 64)

    bad_zip = tmp_path / "corrupt.xlsx"
    bad_zip.write_bytes(b"not-a-zip-archive")
    with pytest.raises(MeasurementBookError, match="ZIP"):
        load_measurement_book(bad_zip)

    bad_curve_bytes = _build_synthetic_xlsx_bytes(
        [
            (
                "Info",
                [
                    ["CurveID", "Voc", "Irrad1", "Temp1", "Temp2"],
                    ["IV1", 36.1, 900.0, 42.0, 44.0],
                ],
            ),
            ("IV1", [["ColA", "ColB"], [1.0, 2.0]]),
        ]
    )
    with pytest.raises(MeasurementBookError, match="invalid columns"):
        load_measurement_book_bytes(bad_curve_bytes)


def test_resolve_measurement_book_path_from_env(tmp_path: Path) -> None:
    """Resolve SUNERGY_MEASUREMENTS_BOOK from environment mapping cleanly."""
    assert resolve_measurement_book_path({}) is None
    assert resolve_measurement_book_path({MEASUREMENTS_BOOK_ENV_VAR: "   "}) is None
    sample_path = tmp_path / "book.xlsx"
    assert resolve_measurement_book_path({MEASUREMENTS_BOOK_ENV_VAR: str(sample_path)}) == (
        sample_path
    )


def test_r04_strict_matching_plate_and_mismatched_plate_in_measurements_and_ci(
    tmp_path: Path,
) -> None:
    """R-04 strict mode: matching plate runs as plate-verified; distinct plate is rejected."""
    placa = build_preset_plate()
    matched_path = tmp_path / "matched_250w.xlsx"
    matched_path.write_bytes(
        _build_synthetic_xlsx_bytes(
            _synthetic_sheets_for_250w_module(include_module_col="Prueba-250W")
        )
    )
    matched_book = load_measurement_book(matched_path)
    assert matched_book.missing_plate_fields == ()

    strict_val = validate_plate_workbook_identity(
        matched_book,
        placa,
        plate_identity="Prueba-250W",
        require_explicit_identity=True,
    )
    assert strict_val.passed is True
    assert strict_val.module_identity_checked is True
    assert strict_val.verification_mode == "strict_plate_verified"
    assert strict_val.verified_against_plate is True
    assert strict_val.confirmed_by_user is False
    assert strict_val.requires_user_confirmation is False
    assert strict_val.missing_plate_fields == ()
    assert strict_val.warning is None

    ci_strict = calculate_ci_iv(
        placa,
        measurement_irradiance_w_m2=900.0,
        measurement_temperature_c=42.0,
        measurement_book=matched_book,
        plate_identity="Prueba-250W",
        require_explicit_identity=True,
    )
    assert ci_strict.identity_verification_mode == "strict_plate_verified"
    assert ci_strict.identity_verified_against_plate is True
    assert ci_strict.identity_confirmed_by_user is False
    assert ci_strict.missing_plate_fields == ()
    assert ci_strict.identity_warning is None
    assert ci_strict.primary.effective_assumptions["identity_verification_mode"] == (
        "strict_plate_verified"
    )
    assert ci_strict.primary.effective_assumptions["identity_verified_against_plate"] is True
    assert ci_strict.primary.effective_assumptions["identity_confirmed_by_user"] is False

    # Distinct plate identity (even with user_confirmation) and distinct electrical ratings fail.
    with pytest.raises(PlateIdentityError, match="does not match plate identity"):
        validate_plate_workbook_identity(
            matched_book,
            placa,
            plate_identity="OtroModulo-250W",
            user_confirmation=USER_SAME_MODULE_CONFIRMATION,
        )
    with pytest.raises(PlateIdentityError, match="does not match plate identity"):
        calculate_ci_iv(
            placa,
            measurement_irradiance_w_m2=900.0,
            measurement_temperature_c=42.0,
            measurement_book=matched_book,
            plate_identity="OtroModulo-250W",
            user_confirmation=USER_SAME_MODULE_CONFIRMATION,
        )
    with pytest.raises(PlateIdentityError, match="R-04"):
        calculate_ci_iv(
            _make_570w_plate(),
            measurement_irradiance_w_m2=900.0,
            measurement_temperature_c=42.0,
            measurement_book=matched_book,
            plate_identity="Prueba-250W",
        )


def test_r04_missing_plate_data_requires_user_confirmation_and_marks_unverified(
    tmp_path: Path,
) -> None:
    """R-04 owner design: missing plate data warns, blocks if unconfirmed, runs if confirmed."""
    placa = build_preset_plate()
    no_plate_path = tmp_path / "no_plate_250w.xlsx"
    no_plate_path.write_bytes(_build_synthetic_xlsx_bytes(_synthetic_sheets_for_250w_module()))
    book_no_plate = load_measurement_book(no_plate_path)
    assert book_no_plate.module_identity is None
    assert book_no_plate.missing_plate_fields == ("workbook.module_identity",)
    assert missing_plate_identity_fields(book_no_plate, plate_identity="Prueba-250W") == (
        "workbook.module_identity",
    )
    assert missing_plate_identity_fields(book_no_plate, plate_identity=None) == (
        "workbook.module_identity",
        "plate_identity",
    )

    # 1-3, 5: Without confirmation, never pass silently; list missing fields and block CI.
    pending_only_wb = validate_plate_workbook_identity(
        book_no_plate,
        placa,
        plate_identity="Prueba-250W",
    )
    assert pending_only_wb.passed is False
    assert pending_only_wb.verification_mode == "unverified_pending_confirmation"
    assert pending_only_wb.verified_against_plate is False
    assert pending_only_wb.confirmed_by_user is False
    assert pending_only_wb.requires_user_confirmation is True
    assert pending_only_wb.missing_plate_fields == ("workbook.module_identity",)
    assert pending_only_wb.required_confirmation_phrase == USER_SAME_MODULE_CONFIRMATION
    assert pending_only_wb.warning is not None
    assert "workbook.module_identity" in pending_only_wb.warning
    assert USER_SAME_MODULE_CONFIRMATION in pending_only_wb.warning

    # Wrong/partial confirmation is rejected and does not run CI.
    wrong_confirm = validate_plate_workbook_identity(
        book_no_plate,
        placa,
        user_confirmation="si",
    )
    assert wrong_confirm.passed is False
    assert wrong_confirm.missing_plate_fields == ("workbook.module_identity", "plate_identity")
    assert wrong_confirm.warning is not None
    assert "workbook.module_identity" in wrong_confirm.warning
    assert "plate_identity" in wrong_confirm.warning

    bad_bool_confirm: Any = True
    with pytest.raises(PlateIdentityError, match=USER_SAME_MODULE_CONFIRMATION):
        validate_plate_workbook_identity(
            book_no_plate,
            placa,
            user_confirmation=bad_bool_confirm,
        )

    with pytest.raises(PlateIdentityError) as exc_info:
        calculate_ci_iv(
            placa,
            measurement_irradiance_w_m2=900.0,
            measurement_temperature_c=42.0,
            measurement_book=book_no_plate,
            plate_identity="Prueba-250W",
        )
    assert "workbook.module_identity" in str(exc_info.value)
    assert USER_SAME_MODULE_CONFIRMATION in str(exc_info.value)
    assert exc_info.value.validation is not None
    assert exc_info.value.validation.passed is False

    # 4: With exact user confirmation, CI analysis runs and declares user-confirmed unverified path.
    confirmed_val = validate_plate_workbook_identity(
        book_no_plate,
        placa,
        plate_identity="Prueba-250W",
        user_confirmation="si, las mediciones son del mismo modulo",
    )
    assert confirmed_val.passed is True
    assert confirmed_val.module_identity_checked is False
    assert confirmed_val.verification_mode == "user_confirmed_unverified"
    assert confirmed_val.verified_against_plate is False
    assert confirmed_val.confirmed_by_user is True
    assert confirmed_val.requires_user_confirmation is False
    assert confirmed_val.missing_plate_fields == ("workbook.module_identity",)
    assert confirmed_val.warning is not None
    assert "confirmada por el usuario" in confirmed_val.warning

    ci_confirmed = calculate_ci_iv(
        placa,
        measurement_irradiance_w_m2=900.0,
        measurement_temperature_c=42.0,
        measurement_book=book_no_plate,
        plate_identity="Prueba-250W",
        user_confirmation="si, las mediciones son del mismo modulo",
    )
    assert ci_confirmed.identity_verification_mode == "user_confirmed_unverified"
    assert ci_confirmed.identity_verified_against_plate is False
    assert ci_confirmed.identity_confirmed_by_user is True
    assert ci_confirmed.missing_plate_fields == ("workbook.module_identity",)
    assert ci_confirmed.identity_warning is not None
    assert "no verificada contra placa" in ci_confirmed.identity_warning
    assert ci_confirmed.primary.identity_validation is not None
    assert ci_confirmed.primary.identity_validation.passed is True
    assert ci_confirmed.primary.effective_assumptions["identity_verification_mode"] == (
        "user_confirmed_unverified"
    )
    assert ci_confirmed.primary.effective_assumptions["identity_verified_against_plate"] is False
    assert ci_confirmed.primary.effective_assumptions["identity_confirmed_by_user"] is True
    assert len(ci_confirmed.primary.table_records) == 2
