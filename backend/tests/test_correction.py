"""Contract, legacy-parity, and orchestration tests for F2-023 (S7 M2 / M2N correction)."""

import ast
import io
import os
import warnings
import zipfile
from collections.abc import Sequence
from hashlib import file_digest
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib
import pytest
from scipy import constants  # type: ignore[import-untyped]

from sunergy.contracts import Placa
from sunergy.correction import (
    ANALYSIS_ACTIONS,
    CORRECTION_METHODS,
    LEGACY_REFERENCE_CURVE_POINTS,
    MEASUREMENT_MODES,
    MEDIDOS_TABLE_COLUMNS,
    ORIGIN_CORRECTION_SPECS,
    REPRESENTATIVE_CURVE_DISABLED_CODE,
    REPRESENTATIVE_CURVE_ENABLED_CODE,
    SIMU_MED_COMPARISON_TABLE_COLUMNS,
    SIMU_MED_MEASURED_TABLE_COLUMNS,
    SIMU_MED_SIMULATED_TABLE_COLUMNS,
    SIMULADOS_TABLE_COLUMNS,
    SUMMARY_AVERAGE_COLUMNS,
    SUMMARY_SIMU_MED_MEASURED_LABELS,
    SUMMARY_SIMU_MED_PARAM_LABELS,
    SUMMARY_SIMU_MED_SIMULATED_LABELS,
    SUMMARY_SINGLE_PARAM_LABELS,
    CorrectionCalculationError,
    CorrectionValidationError,
    RepresentativeCurveUnavailableError,
    Rs_e,
    Temperature_coeffs,
    compute_representative_curve,
    correct_curve,
    find_k_sweep,
    linear_fit,
    minimos,
    minimos_s,
    resolve_representative_curve_switch,
    run_correction,
    select_correction_table,
)
from sunergy.iv import IVError, prepare_correction_chain, simulate_iv_for_correction
from sunergy.measurements import (
    INFO_LEGACY_COLUMNS,
    MEASUREMENTS_BOOK_ENV_VAR,
    USER_SAME_MODULE_CONFIRMATION,
    LoadedMeasurementBook,
    MeasuredCurve,
    MeasurementBookError,
    PlateIdentityError,
    load_measurement_book,
    load_measurement_book_bytes,
    resolve_measurement_book_path,
)
from sunergy.plate import ManualPlateInput, build_manual_plate, build_preset_plate

ROOT = Path(__file__).resolve().parents[2]
CORRECTION_MODULE_PATH = ROOT / "backend/src/sunergy/correction.py"
LEGACY_MODULE_PATH = ROOT / "legacy/Input_File_DIV_Mac_Informe.py"

_LEGACY_FUNCTION_NAMES = (
    "Rs_e",
    "find_k_sweep",
    "Temperature_coeffs",
    "linear_fit",
    "correction_IV",
    "correction_IV_s",
    "minimos",
    "minimos_s",
)


def _load_legacy_correction_namespace() -> dict[str, Any]:
    source = LEGACY_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    selected_nodes: list[ast.stmt] = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in _LEGACY_FUNCTION_NAMES
    ]
    assert len(selected_nodes) == len(_LEGACY_FUNCTION_NAMES)
    module_ast = ast.Module(body=selected_nodes, type_ignores=[])
    namespace: dict[str, Any] = {
        "np": np,
        "pd": pd,
        "pvlib": pvlib,
        "constants": constants,
    }
    exec(compile(module_ast, str(LEGACY_MODULE_PATH), "exec"), namespace)
    return namespace


def _col_letter(zero_based_col: int) -> str:
    idx = zero_based_col + 1
    letters: list[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def _build_xlsx_bytes(sheets: Sequence[tuple[str, Sequence[Sequence[object]]]]) -> bytes:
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
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.main+xml"/>'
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
                f"<sheetData>{''.join(row_xml_parts)}</sheetData></worksheet>"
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


def _realistic_curve(
    placa: Placa,
    *,
    irradiance_w_m2: float,
    temperature_c: float,
    points: int = 160,
    sheet_name: str = "IV1",
    voltage_scale: float = 1.0,
    current_scale: float = 1.0,
) -> MeasuredCurve:
    sim = simulate_iv_for_correction(
        placa,
        irradiance_w_m2=irradiance_w_m2,
        cell_temperature_c=temperature_c,
        point_count=points,
    )
    volts = np.asarray(sim.voltage_v, dtype=np.float64) * voltage_scale
    amps = np.asarray(sim.current_a, dtype=np.float64) * current_scale
    watts = volts * amps
    return MeasuredCurve(
        sheet_name=sheet_name,
        curve_id=sheet_name,
        volts=tuple(float(x) for x in volts),
        amps=tuple(float(x) for x in amps),
        watts=tuple(float(x) for x in watts),
    )


def _synthetic_measurement_book(
    placa: Placa, *, count: int = 3, module_identity: str | None = "MOD-TEST"
) -> tuple[LoadedMeasurementBook, list[MeasuredCurve]]:
    conditions = [
        (920.0, 44.0, 46.0, 0.992, 0.985),
        (860.0, 48.0, 50.0, 0.988, 0.980),
        (985.0, 39.0, 41.0, 0.995, 0.990),
        (910.0, 42.0, 43.0, 0.990, 0.987),
        (950.0, 41.0, 43.0, 0.993, 0.988),
    ]
    curves: list[MeasuredCurve] = []
    info_headers: list[object] = [*INFO_LEGACY_COLUMNS, "Module"]
    info_rows: list[list[object]] = []
    for idx in range(count):
        geff, t1, t2, v_sc, i_sc = conditions[idx % len(conditions)]
        t_mean = (t1 + t2) / 2.0
        sheet = f"IV{idx + 1}"
        curve = _realistic_curve(
            placa,
            irradiance_w_m2=geff,
            temperature_c=t_mean,
            points=160,
            sheet_name=sheet,
            voltage_scale=v_sc,
            current_scale=i_sc,
        )
        curves.append(curve)
        idx_mpp = int(np.argmax(curve.watts))
        info_rows.append(
            [
                sheet,
                "No",
                f"2024-08-11 11:{idx + 4:02d}:00",
                curve.p_mp_w,
                curve.i_sc_a,
                curve.v_oc_v,
                curve.amps[idx_mpp],
                curve.volts[idx_mpp],
                0.75,
                geff,
                t1,
                t2,
                module_identity,
            ]
        )

    # Deliberately place Info first and reverse curve sheets to preserve R-03 coverage.
    sheets: list[tuple[str, list[list[object]]]] = [("Info", [info_headers, *info_rows])]
    for curve in reversed(curves):
        curve_rows: list[list[object]] = [["Volts", "Amps", "Watts"]]
        curve_rows.extend(
            [v, i, w] for v, i, w in zip(curve.volts, curve.amps, curve.watts, strict=True)
        )
        sheets.append((curve.sheet_name, curve_rows))
    raw = _build_xlsx_bytes(sheets)
    book = load_measurement_book_bytes(raw)
    return book, curves


def test_correction_module_architectural_isolation() -> None:
    source = CORRECTION_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    called_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Attribute):
            called_names.add(node.attr)
        elif isinstance(node, ast.Name):
            called_names.add(node.id)

    forbidden_imports = {"dash", "plotly", "fastapi", "httpx", "requests", "urllib", "legacy"}
    assert not (imported & forbidden_imports)
    assert "read_excel" not in called_names
    assert "open" not in called_names
    assert set(ORIGIN_CORRECTION_SPECS.keys()) == {"measured", "simulated"}


def test_linear_fit_and_rs_e_match_legacy_exact_math() -> None:
    legacy = _load_legacy_correction_namespace()
    x = pd.Series([25.0, 30.0, 40.0, 50.0, 60.0, 70.0])
    y = pd.Series([45.8, 45.2, 44.1, 42.9, 41.7, 40.6])

    leg_slope, leg_int, leg_r2, leg_fit = legacy["linear_fit"](x, y)
    mod_slope, mod_int, mod_r2, mod_fit = linear_fit(x, y)
    assert mod_slope == pytest.approx(leg_slope, rel=1e-12, abs=1e-12)
    assert mod_int == pytest.approx(leg_int, rel=1e-12, abs=1e-12)
    assert mod_r2 == pytest.approx(leg_r2, rel=1e-12, abs=1e-12)
    np.testing.assert_allclose(mod_fit, leg_fit.to_numpy(), rtol=1e-12, atol=1e-12)

    placa = build_preset_plate()
    curve = _realistic_curve(placa, irradiance_w_m2=940.0, temperature_c=46.0, points=160)
    df = curve.to_dataframe()
    # Inject a non-monotonic dip before the final Voc ramp to exercise multi-run Rs_e grouping.
    df.loc[150, "Volts"] = df.loc[149, "Volts"] - 0.05
    df_before = df.copy(deep=True)

    leg_rs_o, leg_ri = legacy["Rs_e"](df, 0.31)
    mod_rs_o, mod_ri = Rs_e(df, 0.31)
    pd.testing.assert_frame_equal(df, df_before)
    assert mod_rs_o == pytest.approx(leg_rs_o, rel=1e-12, abs=1e-12)
    assert mod_ri == pytest.approx(leg_ri, rel=1e-12, abs=1e-12)


def test_temperature_coeffs_and_find_k_sweep_match_legacy() -> None:
    legacy = _load_legacy_correction_namespace()
    placa = build_preset_plate()

    leg_coeffs = legacy["Temperature_coeffs"](
        placa.cell_type,
        placa.v_mp_v,
        placa.i_mp_a,
        placa.v_oc_v,
        placa.i_sc_a,
        placa.p_max_w,
        placa.alpha_sc_percent_per_c,
        placa.beta_voc_percent_per_c,
        placa.gamma_pmp_percent_per_c,
        placa.cells_in_series,
        25.0,
    )
    mod_coeffs = Temperature_coeffs(
        placa.cell_type,
        placa.v_mp_v,
        placa.i_mp_a,
        placa.v_oc_v,
        placa.i_sc_a,
        placa.p_max_w,
        placa.alpha_sc_percent_per_c,
        placa.beta_voc_percent_per_c,
        placa.gamma_pmp_percent_per_c,
        placa.cells_in_series,
        25.0,
    )
    np.testing.assert_allclose(mod_coeffs, leg_coeffs, rtol=1e-12, atol=1e-12)

    # Verify find_k_sweep across mismatched lengths (255 measured vs 100 STC) and clamping.
    meas = _realistic_curve(placa, irradiance_w_m2=880.0, temperature_c=52.0, points=255)
    stc = _realistic_curve(placa, irradiance_w_m2=1000.0, temperature_c=25.0, points=100)
    v_s = pd.Series(meas.volts)
    i_s = pd.Series(meas.amps)
    iv_stc = {"V": pd.Series(stc.volts), "I": pd.Series(stc.amps)}

    leg_k = legacy["find_k_sweep"](
        v_s,
        i_s,
        880.0,
        52.0,
        placa.alpha_sc_percent_per_c / 100.0,
        placa.beta_voc_percent_per_c / 100.0,
        0.30,
        placa.v_oc_v,
        -0.05,
        -0.01,
        iv_stc,
    )
    mod_k = find_k_sweep(
        v_s,
        i_s,
        880.0,
        52.0,
        placa.alpha_sc_percent_per_c / 100.0,
        placa.beta_voc_percent_per_c / 100.0,
        0.30,
        placa.v_oc_v,
        -0.05,
        -0.01,
        iv_stc,
    )
    assert mod_k == pytest.approx(leg_k, rel=1e-12, abs=1e-12)
    assert 0.0003 <= mod_k <= 0.002


def test_minimos_and_minimos_s_match_legacy_both_branches() -> None:
    legacy = _load_legacy_correction_namespace()
    placa = build_preset_plate()
    curve = _realistic_curve(placa, irradiance_w_m2=960.0, temperature_c=42.0, points=120)

    df_m = pd.DataFrame({"V3": list(curve.volts), "I3": list(curve.amps)})
    df_m_before = df_m.copy(deep=True)
    leg_dn, leg_isc, leg_lista = legacy["minimos"](df_m.copy(), placa.i_sc_a)
    mod_dn, mod_isc, mod_lista = minimos(df_m, placa.i_sc_a)
    pd.testing.assert_frame_equal(df_m, df_m_before)
    assert mod_isc == pytest.approx(leg_isc, rel=1e-12, abs=1e-12)
    pd.testing.assert_frame_equal(mod_dn, leg_dn, check_exact=False, rtol=1e-12, atol=1e-12)
    pd.testing.assert_frame_equal(mod_lista, leg_lista, check_exact=False, rtol=1e-12, atol=1e-12)

    # Branch 1 of minimos_s: flat current near Isc -> pendiente <= 0.0001.
    v_flat = np.linspace(0.5, 45.0, 120)
    i_flat = placa.i_sc_a * (1.0 - (v_flat / 45.0) ** 12)
    dt_flat = pd.DataFrame({"V3_s": v_flat, "I3_s": i_flat})
    leg_s1_dn, leg_s1_isc = legacy["minimos_s"](dt_flat.copy(), placa.i_sc_a)
    mod_s1_dn, mod_s1_isc = minimos_s(dt_flat, placa.i_sc_a)
    assert mod_s1_isc == pytest.approx(leg_s1_isc, rel=1e-12, abs=1e-12)
    pd.testing.assert_frame_equal(mod_s1_dn, leg_s1_dn, check_exact=False, rtol=1e-12, atol=1e-12)

    # Branch 2 of minimos_s: noticeable slope near Isc -> pendiente > 0.0001 -> uses idx min.
    v_steep = np.linspace(0.5, 45.0, 120)
    i_steep = placa.i_sc_a - 0.05 * v_steep - 10.0 * (v_steep / 45.0) ** 8
    dt_steep = pd.DataFrame({"V3_s": v_steep, "I3_s": i_steep})
    dt_steep_before = dt_steep.copy(deep=True)
    leg_s2_dn, leg_s2_isc = legacy["minimos_s"](dt_steep.copy(), placa.i_sc_a)
    mod_s2_dn, mod_s2_isc = minimos_s(dt_steep, placa.i_sc_a)
    pd.testing.assert_frame_equal(dt_steep, dt_steep_before)
    assert mod_s2_isc == pytest.approx(leg_s2_isc, rel=1e-12, abs=1e-12)
    pd.testing.assert_frame_equal(mod_s2_dn, leg_s2_dn, check_exact=False, rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("method", CORRECTION_METHODS)
@pytest.mark.parametrize("origin", ("measured", "simulated"))
def test_correct_curve_matches_legacy_correction_iv_and_s(method: str, origin: str) -> None:
    legacy = _load_legacy_correction_namespace()
    placa = build_preset_plate()
    geff = 915.0
    t_eff = 47.25
    curve = _realistic_curve(
        placa,
        irradiance_w_m2=geff,
        temperature_c=t_eff,
        points=160,
        voltage_scale=0.992,
        current_scale=0.988,
    )
    voc_med = curve.v_oc_v
    raw_df = curve.to_dataframe()
    raw_before = raw_df.copy(deep=True)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        if origin == "measured":
            legacy_out = legacy["correction_IV"](
                raw_df.copy(),
                placa.cell_type,
                placa.v_mp_v,
                placa.i_mp_a,
                placa.v_oc_v,
                placa.i_sc_a,
                placa.p_max_w,
                placa.alpha_sc_percent_per_c,
                placa.beta_voc_percent_per_c,
                placa.gamma_pmp_percent_per_c,
                placa.cells_in_series,
                t_eff,
                geff,
                voc_med,
                method,
            )
            leg_v = legacy_out["V3"].to_numpy()
            leg_i = legacy_out["I3"].to_numpy()
            leg_p = legacy_out["P3"].to_numpy()
        else:
            legacy_out = legacy["correction_IV_s"](
                raw_df.copy(),
                placa.cell_type,
                placa.v_mp_v,
                placa.i_mp_a,
                placa.v_oc_v,
                placa.i_sc_a,
                placa.p_max_w,
                placa.alpha_sc_percent_per_c,
                placa.beta_voc_percent_per_c,
                placa.gamma_pmp_percent_per_c,
                placa.cells_in_series,
                t_eff,
                geff,
                voc_med,
                method,
            )
            leg_v = legacy_out["V3_s"].to_numpy()
            leg_i = legacy_out["I3_s"].to_numpy()
            leg_p = legacy_out["P3_s"].to_numpy()

    modern = correct_curve(
        placa,
        curve=raw_df,
        irradiance_w_m2=geff,
        effective_temperature_c=t_eff,
        voc_measured_v=voc_med,
        method=method,  # type: ignore[arg-type]
        origin=origin,  # type: ignore[arg-type]
        reported_temperature_c=45.0,
    )
    pd.testing.assert_frame_equal(raw_df, raw_before)
    np.testing.assert_allclose(modern.corrected_voltage_v, leg_v, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(modern.corrected_current_a, leg_i, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(modern.corrected_power_w, leg_p, rtol=1e-12, atol=1e-12)
    assert modern.reported_temperature_c == pytest.approx(45.0)
    assert modern.effective_temperature_c == pytest.approx(t_eff)
    assert len(modern.extrapolated.voltage_v) == len(curve.volts) + 95

    if method == "M2N" and origin == "measured":
        assert modern.ks_statistic is not None
        assert modern.ks_pvalue is not None
        assert modern.k_ohm_per_c is not None
    else:
        assert modern.ks_statistic is None
        if method == "M2N":
            assert modern.k_ohm_per_c == pytest.approx(modern.ri_2_ohm / 100.0, rel=1e-12)


def test_m2n_measured_and_simulated_preserve_legacy_grid_and_k_distinction() -> None:
    placa = build_preset_plate()
    curve = _realistic_curve(placa, irradiance_w_m2=870.0, temperature_c=50.0, points=160)
    meas = correct_curve(
        placa,
        curve=curve,
        irradiance_w_m2=870.0,
        effective_temperature_c=50.0,
        voc_measured_v=curve.v_oc_v,
        method="M2N",
        origin="measured",
    )
    sim = correct_curve(
        placa,
        curve=curve,
        irradiance_w_m2=870.0,
        effective_temperature_c=50.0,
        voc_measured_v=curve.v_oc_v,
        method="M2N",
        origin="simulated",
    )
    assert meas.b1 != pytest.approx(sim.b1, abs=1e-9)
    assert not np.allclose(meas.corrected_voltage_v, sim.corrected_voltage_v, rtol=1e-7, atol=1e-7)


@pytest.mark.parametrize("method", CORRECTION_METHODS)
@pytest.mark.parametrize("action", ANALYSIS_ACTIONS)
@pytest.mark.parametrize("mode", MEASUREMENT_MODES)
def test_run_correction_all_action_mode_method_combinations(
    method: str, action: str, mode: str
) -> None:
    placa = build_preset_plate()
    book, _ = _synthetic_measurement_book(placa, count=3)
    chain = prepare_correction_chain(placa, measurement_book=book, plate_identity="MOD-TEST")

    res = run_correction(
        chain=chain,
        method=method,  # type: ignore[arg-type]
        measurement_mode=mode,  # type: ignore[arg-type]
        analysis_action=action,  # type: ignore[arg-type]
        reference_irradiance_w_m2=950.0,
        reference_temperature_c=40.0,
    )
    assert res.measurement_book_sha256 == book.sha256
    assert res.reference_curve is not None
    assert len(res.reference_curve.voltage_v) == LEGACY_REFERENCE_CURVE_POINTS

    tabla = res.primary_table()
    tabla_m = res.measured_table()
    tabla_s = res.simulated_table()

    expected_temps = [link.reported_temperature_c for link in chain.items]
    assert all(
        link.reported_temperature_c != pytest.approx(link.effective_correction_temperature_c)
        for link in chain.items
    )

    if action == "Medidos":
        assert len(res.measured_results) == 3
        assert len(res.simulated_results) == 0
        assert res.table_selector_visible is False
        assert tabla_m.empty and tabla_s.empty
        if mode == "Completos":
            assert tuple(tabla.columns) == MEDIDOS_TABLE_COLUMNS
            assert len(tabla) == 3
            assert tabla["Temperatura_m"].tolist() == pytest.approx(expected_temps)
        else:
            assert tuple(tabla.columns) == SUMMARY_AVERAGE_COLUMNS
            assert tuple(tabla["Parametros"]) == SUMMARY_SINGLE_PARAM_LABELS
            assert len(tabla) == 6
    elif action == "Simulados":
        assert len(res.measured_results) == 0
        assert len(res.simulated_results) == 3
        assert res.table_selector_visible is False
        assert tabla_m.empty and tabla_s.empty
        if mode == "Completos":
            assert tuple(tabla.columns) == SIMULADOS_TABLE_COLUMNS
            assert len(tabla) == 3
            assert tabla["Temperatura_m"].tolist() == pytest.approx(expected_temps)
        else:
            assert tuple(tabla.columns) == SUMMARY_AVERAGE_COLUMNS
            assert tuple(tabla["Parametros"]) == SUMMARY_SINGLE_PARAM_LABELS
            assert len(tabla) == 6
    else:
        assert len(res.measured_results) == 3
        assert len(res.simulated_results) == 3
        assert res.table_selector_visible is True
        if mode == "Completos":
            assert tuple(tabla.columns) == SIMU_MED_COMPARISON_TABLE_COLUMNS
            assert tuple(tabla_m.columns) == SIMU_MED_MEASURED_TABLE_COLUMNS
            assert tuple(tabla_s.columns) == SIMU_MED_SIMULATED_TABLE_COLUMNS
            assert len(tabla) == 3 and len(tabla_m) == 3 and len(tabla_s) == 3
            # Legacy denominator for Simu_Med comparison errors is the corrected measured value.
            expected_voc_err = (
                abs(tabla["Voc_m"].iloc[0] - tabla["Voc_s"].iloc[0])
                / tabla["Voc_m"].iloc[0]
                * 100.0
            )
            assert tabla["Error%Voc_m vs Voc_s"].iloc[0] == pytest.approx(expected_voc_err)
        else:
            assert tuple(tabla.columns) == SUMMARY_AVERAGE_COLUMNS
            assert tuple(tabla["Parametros"]) == SUMMARY_SIMU_MED_PARAM_LABELS
            assert tuple(tabla_m["Parametros"]) == SUMMARY_SIMU_MED_MEASURED_LABELS
            assert tuple(tabla_s["Parametros"]) == SUMMARY_SIMU_MED_SIMULATED_LABELS
            assert len(tabla) == 9 and len(tabla_m) == 6 and len(tabla_s) == 6


def test_table_selection_and_representative_curve_switch() -> None:
    placa = build_preset_plate()
    book, _ = _synthetic_measurement_book(placa, count=5)

    res_sm = run_correction(
        placa=placa,
        measurement_book=book,
        plate_identity="MOD-TEST",
        method="M2",
        measurement_mode="Completos",
        analysis_action="Simu_Med",
        representative_curve=[REPRESENTATIVE_CURVE_ENABLED_CODE],
    )
    sel_m = select_correction_table(res_sm, "Med_i")
    sel_s = select_correction_table(res_sm, "Sim_u")
    sel_ms = res_sm.select_table("Med_i/Sim_u")
    sel_none = res_sm.select_table(None)

    assert sel_m.visible is True and tuple(sel_m.table.columns) == SIMU_MED_MEASURED_TABLE_COLUMNS
    assert sel_s.visible is True and tuple(sel_s.table.columns) == SIMU_MED_SIMULATED_TABLE_COLUMNS
    assert (
        sel_ms.visible is True and tuple(sel_ms.table.columns) == SIMU_MED_COMPARISON_TABLE_COLUMNS
    )
    assert sel_none.visible is False and sel_none.table.empty

    rep = res_sm.representative_curve
    assert rep.enabled is True
    assert rep.legacy_value == (1,)
    assert rep.active_origins == ("measured", "simulated")
    assert rep.available_curve_count == 5
    assert rep.meets_minimum_curves is True
    assert rep.meets_preferred_curves is False
    assert rep.meets_ideal_curves is False
    assert rep.status == "pending_f2_024_bootstrap"
    t_meas, t_sim = rep.to_legacy_tables()
    assert tuple(t_meas.keys()) == ("Df1", "Df2", "Df3", "Df4", "Df5")
    assert tuple(t_sim.keys()) == ("Df1", "Df2", "Df3", "Df4", "Df5")
    assert len(t_meas["Df1"][0]) == 160 + 95

    with pytest.raises(RepresentativeCurveUnavailableError, match="F2-024"):
        compute_representative_curve(res_sm)

    # Disabled switch variants (including [1, 2] where 2 takes precedence per legacy :4053).
    for off_val in (
        REPRESENTATIVE_CURVE_DISABLED_CODE,
        [2],
        [1, 2],
        False,
        [],
        "Sin curva representativa",
    ):
        enabled, _, label = resolve_representative_curve_switch(off_val)
        assert enabled is False
        assert label == "Sin curva representativa"

    off_state = compute_representative_curve(res_sm, switch=[2])
    assert off_state.enabled is False
    assert off_state.active_origins == ()
    assert off_state.status == "disabled"

    # Secondary selector stays hidden when action is Medidos or Simulados.
    res_med = run_correction(
        placa=placa,
        measurement_book=book,
        plate_identity="MOD-TEST",
        method="M2",
        measurement_mode="Promedio",
        analysis_action="Medidos",
    )
    assert res_med.select_table("Med_i").visible is False
    assert res_med.select_table("Med_i").table.empty


def test_run_correction_on_local_measurements() -> None:
    """Opt in with a workbook and independently documented R-04 identifiers."""
    book_path = resolve_measurement_book_path()
    if book_path is None:
        pytest.skip(f"{MEASUREMENTS_BOOK_ENV_VAR} is not set; local measurement workbook required")

    try:
        with book_path.open("rb") as workbook_file:
            expected_sha256 = file_digest(workbook_file, "sha256").hexdigest()
        book = load_measurement_book(book_path, expected_sha256=expected_sha256)
        if book.module_identity is None:
            book_identity = os.environ.get("SUNERGY_MEASUREMENTS_BOOK_IDENTITY", "").strip()
            if not book_identity:
                pytest.skip(
                    "Workbook lacks module identity; set SUNERGY_MEASUREMENTS_BOOK_IDENTITY"
                )
            book = load_measurement_book_bytes(
                book.raw_bytes,
                module_identity=book_identity,
                expected_sha256=expected_sha256,
                source_path=book_path,
            )
    except (FileNotFoundError, PermissionError):
        pytest.skip(f"{MEASUREMENTS_BOOK_ENV_VAR} is missing or unreadable")
    except MeasurementBookError as error:
        pytest.fail(f"Local workbook could not be loaded ({type(error).__name__})", pytrace=False)

    # This ID belongs to the preset's actual nameplate, independently of the workbook.
    plate_identity = os.environ.get("SUNERGY_MEASUREMENTS_PLATE_IDENTITY", "").strip()
    if not plate_identity:
        pytest.skip("Set SUNERGY_MEASUREMENTS_PLATE_IDENTITY for the Prueba(Temixco) nameplate")

    try:
        chain = prepare_correction_chain(
            build_preset_plate(),
            measurement_book=book,
            plate_identity=plate_identity,
            require_explicit_identity=True,
        )
    except (IVError, PlateIdentityError) as error:
        pytest.fail(f"Local R-04 correction chain rejected ({type(error).__name__})", pytrace=False)

    identity = chain.identity_validation
    identity_verified = (
        identity is not None and identity.verified_against_plate and identity.compared_curves > 0
    )
    assert identity_verified, "R-04 must verify the module against the preset nameplate"

    curve_count = len(book.curves)
    assert curve_count > 0
    for method in CORRECTION_METHODS:
        try:
            result = run_correction(chain=chain, method=method, analysis_action="Medidos")
        except (CorrectionCalculationError, CorrectionValidationError) as error:
            pytest.fail(
                f"{method} failed on local measured curves ({type(error).__name__})", pytrace=False
            )

        provenance_matches = result.measurement_book_sha256 == expected_sha256
        assert provenance_matches, f"{method} lost workbook provenance"
        result_count = len(result.measured_results)
        table_rows = len(result.primary_table())
        assert result_count == table_rows == curve_count
        for measured, corrected in zip(book.curves, result.measured_results, strict=True):
            matches_curve = (
                corrected.origin == "measured" and corrected.curve_id == measured.curve_id
            )
            assert matches_curve, f"{method} changed measured curve identity or order"
            points = corrected.corrected_dataframe().to_numpy()
            has_finite_points = points.size > 0 and bool(np.isfinite(points).all())
            assert has_finite_points, f"{method} must produce finite corrected I–V points"


def test_run_correction_requires_confirmation_for_missing_identity() -> None:
    placa = build_preset_plate()
    book, _ = _synthetic_measurement_book(placa, count=2, module_identity=None)
    assert book.module_identity is None

    with pytest.raises(PlateIdentityError, match=USER_SAME_MODULE_CONFIRMATION):
        run_correction(placa=placa, measurement_book=book)

    result = run_correction(
        placa=placa,
        measurement_book=book,
        user_confirmation=USER_SAME_MODULE_CONFIRMATION,
    )
    assert result.measurement_book_sha256 == book.sha256
    assert len(result.measured_results) == len(book.curves)
    assert not result.primary_table().empty


def test_correction_validation_and_r04_errors() -> None:
    placa = build_preset_plate()
    book, _ = _synthetic_measurement_book(placa, count=2)

    wrong_placa = build_manual_plate(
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
            temp_ref_c=27.5,
            cell_type="monoSi",
        )
    )
    with pytest.raises(PlateIdentityError, match="do not match Placa nameplate"):
        run_correction(
            placa=wrong_placa,
            measurement_book=book,
            plate_identity="MOD-TEST",
            user_confirmation=USER_SAME_MODULE_CONFIRMATION,
        )

    with pytest.raises(CorrectionValidationError):
        run_correction(placa=placa, measurement_book=book, method="M1")  # type: ignore[arg-type]
    with pytest.raises(CorrectionValidationError):
        run_correction(
            placa=placa,
            measurement_book=book,
            measurement_mode="Otro",  # type: ignore[arg-type]
        )
    with pytest.raises(CorrectionValidationError):
        run_correction(
            placa=placa,
            measurement_book=book,
            analysis_action="Otro",  # type: ignore[arg-type]
        )
    with pytest.raises(CorrectionValidationError):
        run_correction(
            placa=placa,
            measurement_book=book,
            plate_identity="MOD-TEST",
            reference_irradiance_w_m2=1000.0,
        )
    with pytest.raises(CorrectionValidationError):
        resolve_representative_curve_switch(3)

    res_ok = run_correction(placa=placa, measurement_book=book, plate_identity="MOD-TEST")
    with pytest.raises(CorrectionValidationError):
        select_correction_table(res_ok, "Bad")  # type: ignore[arg-type]

    with pytest.raises(CorrectionCalculationError):
        linear_fit([1.0, 1.0, 1.0], [2.0, 3.0, 4.0])
    with pytest.raises(CorrectionValidationError):
        minimos(pd.DataFrame({"V3": [0.0, 1.0, 2.0], "I3": [8.0, 8.0, 7.9]}), 8.5)
    with pytest.raises(CorrectionCalculationError):
        Rs_e(pd.DataFrame({"Volts": [0.0, 10.0, 20.0], "Amps": [8.0, 7.0, 0.0]}), 0.3)
