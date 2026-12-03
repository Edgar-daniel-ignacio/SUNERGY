"""Unit, contract, and structural tests for S6 I-V curve families (F2-018)."""

import ast
import io
import zipfile
from collections.abc import Sequence
from math import expm1
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.contracts import Placa
from sunergy.iv import (
    CI2_MEASURED_CONDITION_LABEL,
    CI2_TABLE_COLUMNS,
    CI_TABLE_COLUMNS,
    DEFAULT_VE_GRID,
    IV_METHODS,
    LEGACY_IV_GRID_POINTS,
    LEGACY_VE_GAMMA_PMP_PERCENT_PER_C,
    PE_INPUT_COLUMNS,
    PE_TABLE_COLUMNS,
    VE_TABLE_COLUMNS,
    IVCalculationError,
    IVCorrectionUnavailableError,
    IVValidationError,
    PECondition,
    VECondition,
    calculate_ci2_iv,
    calculate_ci_iv,
    calculate_pe_iv,
    calculate_ve_iv,
    normalize_pe_conditions,
    normalize_ve_grid,
)
from sunergy.measurements import (
    INFO_LEGACY_COLUMNS,
    LoadedMeasurementBook,
    MeasuredCurve,
    PlateIdentityError,
    load_measurement_book_bytes,
)
from sunergy.model import (
    LegacyCondition,
    LegacyModuleParameters,
    fit_legacy_iv,
    solve_legacy_iv,
)
from sunergy.plate import ManualPlateInput, build_manual_plate, build_preset_plate

ROOT = Path(__file__).resolve().parents[2]
IV_MODULE_PATH = ROOT / "backend/src/sunergy/iv.py"


def _col_letter(zero_based_col: int) -> str:
    idx = zero_based_col + 1
    letters: list[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def _build_synthetic_xlsx_bytes(
    sheets: Sequence[tuple[str, Sequence[Sequence[object]]]],
) -> bytes:
    """Create a minimal valid OOXML .xlsx buffer using only stdlib."""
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
                        s_idx = _intern(str(value))
                        cell_parts.append(f'<c r="{ref}" t="s"><v>{s_idx}</v></c>')
                row_xml_parts.append(f'<row r="{r_idx}">{"".join(cell_parts)}</row>')

            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData>{''.join(row_xml_parts)}</sheetData>"
                "</worksheet>"
            )
            zf.writestr(f"xl/{target}", sheet_xml.encode("utf-8"))

        ss_rid = f"rId{len(sheets) + 1}"
        rels_xml.append(
            f'<Relationship Id="{ss_rid}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/sharedStrings" '
            'Target="sharedStrings.xml"/>'
        )
        overrides_xml.append(
            '<Override PartName="/xl/sharedStrings.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sharedStrings+xml"/>'
        )
        si_items = "".join(f"<si><t>{escape(text)}</t></si>" for text in shared_strings)
        ss_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            f'count="{len(shared_strings)}" uniqueCount="{len(shared_strings)}">'
            f"{si_items}</sst>"
        )
        zf.writestr("xl/sharedStrings.xml", ss_xml.encode("utf-8"))

        zf.writestr(
            "[Content_Types].xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="rels" '
                'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                '<Default Extension="xml" ContentType="application/xml"/>'
                f"{''.join(overrides_xml)}</Types>"
            ).encode(),
        )
        zf.writestr(
            "_rels/.rels",
            (
                b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                b'<Relationship Id="rId1" '
                b'Type="http://schemas.openxmlformats.org/officeDocument/'
                b'2006/relationships/officeDocument" '
                b'Target="xl/workbook.xml"/>'
                b"</Relationships>"
            ),
        )
        zf.writestr(
            "xl/workbook.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                f"<sheets>{''.join(wb_sheets_xml)}</sheets></workbook>"
            ).encode(),
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f"{''.join(rels_xml)}</Relationships>"
            ).encode(),
        )
    return buf.getvalue()


def _make_secondary_plate() -> Placa:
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
            noct_c=45.0,
        )
    )


def _sample_pe_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Condiciones": "Potencia maxima",
                "Geff": 1000.0,
                "Tcell": 45.0,
                "Voc": 35.1,
                "Isc": 8.7,
                "Potencia": 226.5,
                "Vm": 27.6,
                "Im": 8.21,
            },
            {
                "Condiciones": "Irradiancia minima",
                "Geff": 220.0,
                "Tcell": 21.0,
                "Voc": 35.4,
                "Isc": 1.9,
                "Potencia": 50.2,
                "Vm": 28.8,
                "Im": 1.74,
            },
        ],
        columns=list(PE_INPUT_COLUMNS),
    )


def _sample_measured_curve(placa: Placa, *, sheet_name: str = "IV1") -> MeasuredCurve:
    v = np.linspace(0.0, placa.v_oc_v * 0.96, 25)
    # Smooth convex-decreasing curve with realistic Isc at index 0 and Voc at index -1.
    i = placa.i_sc_a * (1.0 - (v / v[-1]) ** 6)
    i[-1] = 0.0
    p = v * i
    return MeasuredCurve(
        sheet_name=sheet_name,
        curve_id=sheet_name,
        volts=tuple(float(val) for val in v),
        amps=tuple(float(val) for val in i),
        watts=tuple(float(val) for val in p),
    )


def _make_measurement_book(placa: Placa) -> LoadedMeasurementBook:
    curve1 = _sample_measured_curve(placa, sheet_name="IV1")
    curve2 = MeasuredCurve(
        sheet_name="IV2",
        curve_id="IV2",
        volts=curve1.volts,
        amps=tuple(a * 0.85 for a in curve1.amps),
        watts=tuple(w * 0.85 for w in curve1.watts),
    )
    info_headers: list[object] = [*INFO_LEGACY_COLUMNS, "Module"]
    info_rows: list[list[object]] = [
        [
            "IV1",
            "No",
            "2024-05-01 12:00:00",
            curve1.p_mp_w,
            curve1.i_sc_a,
            curve1.v_oc_v,
            curve1.amps[int(np.argmax(curve1.watts))],
            curve1.volts[int(np.argmax(curve1.watts))],
            0.75,
            980.0,
            42.0,
            44.0,
            "MOD-250",
        ],
        [
            "IV2",
            "No",
            "2024-05-01 13:00:00",
            curve2.p_mp_w,
            curve2.i_sc_a,
            curve2.v_oc_v,
            curve2.amps[int(np.argmax(curve2.watts))],
            curve2.volts[int(np.argmax(curve2.watts))],
            0.74,
            830.0,
            39.0,
            41.0,
            "MOD-250",
        ],
    ]
    raw = _build_synthetic_xlsx_bytes(
        [
            # Put Info first and curve sheets reversed to verify F2-021 name-based resolution.
            ("Info", [info_headers, *info_rows]),
            (
                "IV2",
                [
                    ["Volts", "Amps", "Watts"],
                    *zip(curve2.volts, curve2.amps, curve2.watts, strict=True),
                ],
            ),
            (
                "IV1",
                [
                    ["Volts", "Amps", "Watts"],
                    *zip(curve1.volts, curve1.amps, curve1.watts, strict=True),
                ],
            ),
        ]
    )
    return load_measurement_book_bytes(raw)


def _sample_annual_df() -> pd.DataFrame:
    index = pd.date_range("2019-06-01 10:00:00-06:00", periods=5, freq="h")
    return pd.DataFrame(
        {
            "Poa_global": [300.0, 600.0, 850.0, 990.0, 1050.0],
            "Year": [2019] * 5,
            "Month": [6] * 5,
            "Pmax_F": [70.0, 145.0, 208.0, 232.0, 245.0],
            "T_Feinman": [28.0, 38.0, 46.0, 51.0, 54.0],
            "Pmax_S": [69.0, 142.0, 205.0, 229.0, 242.0],
            "T_Sandia": [27.5, 37.5, 45.5, 50.5, 53.5],
            "Pmax_NOCT": [68.0, 140.0, 201.0, 225.0, 238.0],
            "T_NOCT": [29.0, 39.0, 47.0, 52.0, 55.0],
        },
        index=index,
    )


# ---------------------------------------------------------------------------
# Architecture & import boundaries
# ---------------------------------------------------------------------------


def test_iv_module_forbids_dash_plotly_legacy_and_http_imports() -> None:
    tree = ast.parse(IV_MODULE_PATH.read_text(encoding="utf-8"))
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])

    forbidden = {"dash", "plotly", "legacy", "CurvaIV", "fastapi", "starlette"}
    assert imported_roots.isdisjoint(forbidden), imported_roots & forbidden
    assert set(IV_METHODS) == {"PE", "VE", "CI"}
    assert IV_METHODS["PE"].table_columns == PE_TABLE_COLUMNS
    assert IV_METHODS["VE"].table_columns == VE_TABLE_COLUMNS
    assert IV_METHODS["CI"].table_columns == CI_TABLE_COLUMNS


# ---------------------------------------------------------------------------
# Family 1: PE (IV_R, IV_R1, IV_R2)
# ---------------------------------------------------------------------------


def test_pe_single_module_matches_model_core_and_single_diode_equation() -> None:
    placa = build_preset_plate()
    pe_df = _sample_pe_df()
    pe_df_before = pe_df.copy(deep=True)

    result = calculate_pe_iv(placa, pe_df)

    pd.testing.assert_frame_equal(pe_df, pe_df_before)
    assert result.method == "PE"
    assert result.module_count == 1
    assert result.secondary is None
    mod = result.primary
    assert mod.module_index == 1
    assert mod.legacy_variant == "IV_R"
    assert mod.table_columns == PE_TABLE_COLUMNS

    legacy_mod = LegacyModuleParameters(
        v_mp_v=placa.v_mp_v,
        i_mp_a=placa.i_mp_a,
        v_oc_v=placa.v_oc_v,
        i_sc_a=placa.i_sc_a,
        alpha_sc_percent_per_c=placa.alpha_sc_percent_per_c,
        beta_voc_percent_per_c=placa.beta_voc_percent_per_c,
        gamma_pmp_percent_per_c=placa.gamma_pmp_percent_per_c,
        cells_in_series=placa.cells_in_series,
    )
    expected_fit = fit_legacy_iv(legacy_mod)
    assert dict(mod.fit_parameters) == expected_fit

    for idx, row in pe_df.iterrows():
        expected_curve = solve_legacy_iv(
            legacy_mod,
            expected_fit,
            LegacyCondition(
                condition_id=str(row["Condiciones"]),
                irradiance_w_m2=float(row["Geff"]),
                cell_temperature_c=float(row["Tcell"]),
                comparison=(
                    float(row["Isc"]),
                    float(row["Voc"]),
                    float(row["Im"]),
                    float(row["Vm"]),
                    float(row["Potencia"]),
                ),
            ),
        )
        actual_curve = mod.curves[int(idx)]
        assert len(actual_curve.voltage_v) == LEGACY_IV_GRID_POINTS
        assert len(actual_curve.current_a) == LEGACY_IV_GRID_POINTS
        assert actual_curve.voltage_v == expected_curve.voltage_v
        assert actual_curve.current_a == expected_curve.current_a
        assert dict(actual_curve.metrics) == expected_curve.metrics
        assert dict(actual_curve.desoto_parameters) == expected_curve.parameters
        assert mod.table_records[int(idx)] == (str(row["Condiciones"]), *expected_curve.error_row)

        p = actual_curve.desoto_parameters
        residuals = [
            curr
            - p["photocurrent"]
            + p["saturation_current"] * expm1((volt + curr * p["resistance_series"]) / p["nNsVth"])
            + (volt + curr * p["resistance_series"]) / p["resistance_shunt"]
            for volt, curr in zip(actual_curve.voltage_v, actual_curve.current_a, strict=True)
        ]
        assert max(abs(r) for r in residuals) < 1e-10
        assert actual_curve.voltage_v[0] == 0.0
        assert actual_curve.voltage_v[-1] == actual_curve.v_oc_v
        assert abs(actual_curve.current_a[-1]) < 1e-10

    table_df = mod.table_dataframe()
    assert list(table_df.columns) == list(PE_TABLE_COLUMNS)
    assert len(table_df) == len(pe_df)


def test_pe_two_modules_covers_iv_r1_and_iv_r2_without_b02_cross_wiring() -> None:
    placa_1 = build_preset_plate()
    placa_2 = _make_secondary_plate()
    df_1 = _sample_pe_df()
    df_2 = pd.DataFrame(
        [
            {
                "Condiciones": "Potencia maxima",
                "Geff": 950.0,
                "Tcell": 42.0,
                "Voc": 42.9,
                "Isc": 15.1,
                "Potencia": 495.0,
                "Vm": 35.1,
                "Im": 14.1,
            }
        ],
        columns=list(PE_INPUT_COLUMNS),
    )

    result = calculate_pe_iv(placa_1, df_1, second_placa=placa_2, second_conditions=df_2)

    assert result.module_count == 2
    assert result.primary.module_index == 1
    assert result.primary.legacy_variant == "IV_R1"
    assert result.secondary is not None
    assert result.secondary.module_index == 2
    assert result.secondary.legacy_variant == "IV_R2"
    assert len(result.primary.curves) == 2
    assert len(result.secondary.curves) == 1
    assert result.secondary.table_records[0][-2:] == (950.0, 42.0)
    assert result.secondary.curves[0].i_sc_a > result.primary.curves[0].i_sc_a
    assert result.secondary.table_records != result.primary.table_records


def test_pe_accepts_sequence_inputs_and_rejects_invalid_contracts() -> None:
    placa = build_preset_plate()
    cond = PECondition("C1", 800.0, 35.0, 36.0, 7.0, 190.0, 28.0, 6.8)
    assert normalize_pe_conditions([cond]) == (cond,)

    result = calculate_pe_iv(placa, [cond])
    assert result.primary.curves[0].condition_id == "C1"

    with pytest.raises(IVValidationError):
        calculate_pe_iv(placa, _sample_pe_df().iloc[0:0])
    with pytest.raises(IVValidationError):
        calculate_pe_iv(placa, pd.DataFrame({"Condiciones": ["x"], "Geff": [1000.0]}))
    with pytest.raises(IVValidationError):
        PECondition("bad", 0.0, 25.0, 37.0, 8.0, 250.0, 30.0, 8.3)
    with pytest.raises(IVValidationError):
        PECondition("bad_t", 1000.0, -273.15, 37.0, 8.0, 250.0, 30.0, 8.3)
    with pytest.raises(IVValidationError):
        PECondition("nan", float("nan"), 25.0, 37.0, 8.0, 250.0, 30.0, 8.3)
    with pytest.raises(IVValidationError):
        calculate_pe_iv(placa, [cond], second_placa=_make_secondary_plate())
    with pytest.raises(IVValidationError):
        calculate_pe_iv(placa, [cond], second_conditions=[cond])


# ---------------------------------------------------------------------------
# Family 2: VE (IV_R_VE)
# ---------------------------------------------------------------------------


def test_ve_uses_legacy_gamma_by_default_and_supports_override_and_ui_columns() -> None:
    placa = build_preset_plate()  # plate gamma is -0.5 %/degC
    grid_df = pd.DataFrame(DEFAULT_VE_GRID, columns=["Geff", "Tcell"])
    grid_before = grid_df.copy(deep=True)

    default_ve = calculate_ve_iv(placa, grid_df)
    pd.testing.assert_frame_equal(grid_df, grid_before)

    assert default_ve.method == "VE"
    assert default_ve.module_count == 1
    assert default_ve.secondary is None
    assert default_ve.secondary_table() is None
    primary = default_ve.primary
    assert primary.legacy_variant == "IV_R_VE"
    assert primary.plate_gamma_pmp_percent_per_c == -0.5
    assert primary.effective_gamma_pmp_percent_per_c == LEGACY_VE_GAMMA_PMP_PERCENT_PER_C
    assert primary.fit_inputs["gamma_pmp"] == LEGACY_VE_GAMMA_PMP_PERCENT_PER_C
    assert primary.effective_assumptions["gamma_overridden"] is True
    assert len(primary.curves) == len(DEFAULT_VE_GRID)
    assert primary.table_columns == VE_TABLE_COLUMNS

    table_df = default_ve.primary_table()
    assert list(table_df.columns) == list(VE_TABLE_COLUMNS)
    assert len(table_df) == len(DEFAULT_VE_GRID)
    assert primary.curves[0].label == "T :57.447914, I :1098.160944"

    # Explicit override using plate's own gamma changes fit_inputs and fit_parameters.
    ui_df = pd.DataFrame([{"irradiancia": g, "temperatura": t} for g, t in DEFAULT_VE_GRID[:2]])
    overridden = calculate_ve_iv(
        placa, ui_df, gamma_pmp_percent_per_c=placa.gamma_pmp_percent_per_c
    )
    assert overridden.primary.effective_gamma_pmp_percent_per_c == -0.5
    assert overridden.primary.effective_assumptions["gamma_overridden"] is False
    assert overridden.primary.fit_parameters["Adjust"] != primary.fit_parameters["Adjust"]


def test_ve_two_modules_returns_second_module_curves_and_desoto_table() -> None:
    placa_1 = build_preset_plate()
    placa_2 = _make_secondary_plate()

    result = calculate_ve_iv(
        placa_1,
        [(1000.0, 25.0), (600.0, 40.0)],
        second_placa=placa_2,
        second_gamma_pmp_percent_per_c=-0.34,
    )

    assert result.module_count == 2
    assert result.secondary is not None
    assert result.secondary.module_index == 2
    assert result.secondary.effective_gamma_pmp_percent_per_c == -0.34
    t1 = result.primary_table()
    t2 = result.secondary_table()
    assert t2 is not None
    assert list(t2.columns) == list(VE_TABLE_COLUMNS)
    assert len(t1) == len(t2) == 2
    assert t2["photocurrent"].iloc[0] > t1["photocurrent"].iloc[0]


def test_ve_rejects_invalid_grids_and_gamma_values() -> None:
    placa = build_preset_plate()
    assert len(normalize_ve_grid([VECondition(1000.0, 25.0, condition_id="STC")])) == 1

    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa, [])
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa, pd.DataFrame({"G": [1000.0], "T": [25.0]}))
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa, [(0.0, 25.0)])
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa, [(1000.0, -273.15)])
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa, [(float("nan"), 25.0)])
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa, [(1000.0, 25.0)], gamma_pmp_percent_per_c=-1.5)
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa, [(1000.0, 25.0)], gamma_pmp_percent_per_c=True)
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa, [(1000.0, 25.0)], second_gamma_pmp_percent_per_c=-0.4)


# ---------------------------------------------------------------------------
# Family 3: CI (IV_CI, IV_CI2, uncorrected path)
# ---------------------------------------------------------------------------


def test_ci_single_module_uncorrected_integrates_f2_021_workbook_and_r04() -> None:
    placa = build_preset_plate()
    book = _make_measurement_book(placa)

    result = calculate_ci_iv(
        placa,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measurement_book=book,
        correction_enabled=False,
        plate_identity="MOD-250",
    )

    assert result.method == "CI"
    assert result.correction_enabled is False
    assert result.module_count == 1
    assert result.secondary is None
    primary = result.primary
    assert primary.legacy_variant == "IV_CI"
    assert primary.measurement_book_sha256 == book.sha256
    assert primary.identity_validation is not None
    assert primary.identity_validation.passed is True
    assert len(primary.simulated_curve.voltage_v) == LEGACY_IV_GRID_POINTS
    assert primary.simulated_curve.label == "Temp:42.00, Irr: 980.00"
    assert primary.table_columns == CI_TABLE_COLUMNS
    assert [row[0] for row in primary.table_records] == ["IV1", "IV2"]
    df_table = primary.table_dataframe()
    assert list(df_table.columns) == list(CI_TABLE_COLUMNS)
    assert df_table["PMP"].iloc[0] > df_table["PMP"].iloc[1]

    # R-04 rejects mismatched plate unless explicitly bypassed.
    wrong_placa = _make_secondary_plate()
    with pytest.raises(PlateIdentityError):
        calculate_ci_iv(
            wrong_placa,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measurement_book=book,
            plate_identity="OTHER-570",
        )
    bypassed = calculate_ci_iv(
        wrong_placa,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measurement_book=book,
        validate_identity=False,
    )
    assert bypassed.primary.identity_validation is None


@pytest.mark.parametrize(
    ("selector", "expected_labels"),
    [
        ("F", [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima Feynman"]),
        ([1], [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima Feynman"]),
        ("S", [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima Sandia"]),
        ([2], [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima Sandia"]),
        ("N", [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima NOCT"]),
        ([3], [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima NOCT"]),
        (
            "F+S",
            [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima Feynman", "Potencia Maxima Sandia"],
        ),
        (
            "F+N",
            [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima Feynman", "Potencia Maxima NOCT"],
        ),
        (
            "S+N",
            [CI2_MEASURED_CONDITION_LABEL, "Potencia Maxima Sandia", "Potencia Maxima NOCT"],
        ),
        (
            "F+S+N",
            [
                CI2_MEASURED_CONDITION_LABEL,
                "Potencia Maxima Feynman",
                "Potencia Maxima Sandia",
                "Potencia Maxima NOCT",
            ],
        ),
    ],
)
def test_ci2_covers_all_seven_thermal_combinations_without_mutation_or_b09(
    selector: Any,
    expected_labels: list[str],
) -> None:
    placa = build_preset_plate()
    annual_df = _sample_annual_df()
    annual_before = annual_df.copy(deep=True)
    measured = _sample_measured_curve(placa)
    measured_df = measured.to_dataframe()
    measured_before = measured_df.copy(deep=True)

    ci2 = calculate_ci2_iv(
        placa,
        annual_df,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measured_curve=measured_df,
        selection=selector,
        correction_enabled=False,
    )

    pd.testing.assert_frame_equal(annual_df, annual_before)
    pd.testing.assert_frame_equal(measured_df, measured_before)
    assert ci2.legacy_variant == "IV_CI2"
    assert ci2.table_columns == CI2_TABLE_COLUMNS
    assert [row[0] for row in ci2.table_records] == expected_labels
    assert len(ci2.simulated_curves) == len(expected_labels)
    for model_key, matched_ts in ci2.matched_annual_indices.items():
        assert matched_ts in annual_df.index
        assert model_key in ci2.selection.models

    # Verify exact IV_CI2 error formula against measured endpoints (MISC, MVOC) and MPP.
    first_sim = ci2.simulated_curves[0]
    meas_isc = ci2.measured_curve.endpoint_i_sc_a
    expected_isc_err = float(np.round((abs(meas_isc - first_sim.i_sc_a) / meas_isc) * 100.0, 2))
    assert ci2.table_records[0][1] == expected_isc_err


def test_ci_two_modules_and_explicit_failures() -> None:
    placa_1 = build_preset_plate()
    placa_2 = _make_secondary_plate()
    book = _make_measurement_book(placa_1)
    annual_2 = _sample_annual_df()
    measured_2 = _sample_measured_curve(placa_2, sheet_name="MOD2")

    two_mod = calculate_ci_iv(
        placa_1,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measurement_book=book,
        plate_identity="MOD-250",
        second_placa=placa_2,
        second_annual_series=annual_2,
        second_measured_curve=measured_2,
        second_selection="F+S",
    )
    assert two_mod.module_count == 2
    assert two_mod.primary.legacy_variant == "IV_CI"
    assert two_mod.secondary is not None
    assert two_mod.secondary.legacy_variant == "IV_CI2"
    assert two_mod.secondary.module_index == 2
    assert len(two_mod.secondary.table_records) == 3

    # Correction path is reserved for F2-022/F2-023 and must fail explicitly.
    with pytest.raises(IVCorrectionUnavailableError):
        calculate_ci_iv(
            placa_1,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measurement_book=book,
            correction_enabled=True,
        )
    with pytest.raises(IVCorrectionUnavailableError):
        calculate_ci2_iv(
            placa_2,
            annual_2,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=measured_2,
            selection="F",
            correction_enabled=True,
        )

    # Validation & calculation failures
    with pytest.raises(IVValidationError):
        calculate_ci_iv(
            placa_1,
            measurement_irradiance_w_m2=0.0,
            measurement_temperature_c=25.0,
            measurement_book=book,
        )
    with pytest.raises(IVValidationError):
        calculate_ci_iv(
            placa_1,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=-273.15,
            measurement_book=book,
        )
    with pytest.raises(IVValidationError):
        calculate_ci_iv(
            placa_1,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measurement_book=book,
            second_placa=placa_2,
        )
    with pytest.raises(IVValidationError):
        calculate_ci2_iv(
            placa_2,
            annual_2.drop(columns=["Pmax_S"]),
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=measured_2,
            selection="F+S",
        )

    zero_poa_annual = annual_2.copy(deep=True)
    zero_poa_annual.loc[:, "Poa_global"] = 0.0
    with pytest.raises(IVCalculationError):
        calculate_ci2_iv(
            placa_2,
            zero_poa_annual,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=measured_2,
            selection="F",
        )

    zero_endpoint_curve = MeasuredCurve(
        sheet_name="BAD",
        curve_id="BAD",
        volts=(0.0, 10.0, 0.0),
        amps=(0.0, 5.0, 0.0),
        watts=(0.0, 50.0, 0.0),
    )
    with pytest.raises(IVCalculationError):
        calculate_ci2_iv(
            placa_2,
            annual_2,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=zero_endpoint_curve,
            selection="F",
        )
