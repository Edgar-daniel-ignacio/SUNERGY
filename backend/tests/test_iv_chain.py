"""Contract and fidelity tests for F2-022 (sensor -> derivado -> correccion)."""

import ast
import io
import zipfile
from collections.abc import Sequence
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib
import pytest
from scipy import constants  # type: ignore[import-untyped]

from sunergy.contracts import Placa
from sunergy.iv import (
    IV_CORRECTION_CHAIN_CONTRACTS,
    IV_CORRECTION_CHAIN_STAGES,
    CorrectionChainLink,
    IVCalculationError,
    IVValidationError,
    SensorThermalCondition,
    derive_tmod_from_voc,
    prepare_correction_chain,
    prepare_correction_chain_item,
    sensor_condition_from_info_row,
    simulate_iv_for_correction,
)
from sunergy.measurements import (
    INFO_LEGACY_COLUMNS,
    USER_SAME_MODULE_CONFIRMATION,
    MeasuredCurve,
    MeasurementInfoRow,
    PlateIdentityError,
    load_measurement_book_bytes,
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


def _sample_measured_curve(
    placa: Placa,
    *,
    sheet_name: str = "IV1",
    points: int = 37,
    voc_scale: float = 0.94,
) -> MeasuredCurve:
    v = np.linspace(0.0, placa.v_oc_v * voc_scale, points)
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


def test_chain_contracts_and_module_import_boundaries() -> None:
    assert IV_CORRECTION_CHAIN_STAGES == ("sensor", "derivado", "correccion")
    assert tuple(IV_CORRECTION_CHAIN_CONTRACTS.keys()) == IV_CORRECTION_CHAIN_STAGES

    sensor_contract = IV_CORRECTION_CHAIN_CONTRACTS["sensor"]
    derived_contract = IV_CORRECTION_CHAIN_CONTRACTS["derivado"]
    corr_contract = IV_CORRECTION_CHAIN_CONTRACTS["correccion"]

    assert sensor_contract.data_origin == "sensor"
    assert sensor_contract.temperature_role == "sensor_mean"
    assert derived_contract.data_origin == "derived"
    assert derived_contract.temperature_role == "voc_derived"
    assert corr_contract.data_origin == "simulated"
    assert corr_contract.temperature_role == "effective_for_correction"
    assert all(c.preserves_measured_isolation for c in IV_CORRECTION_CHAIN_CONTRACTS.values())

    tree = ast.parse(IV_MODULE_PATH.read_text(encoding="utf-8"))
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module.split(".")[0])
    assert not (set(imported) & {"legacy", "dash", "plotly", "CurvaIV"})


def test_sensor_link_contract_and_info_row_conversion() -> None:
    info_row = MeasurementInfoRow(
        row_index=0,
        curve_sheet_name="IV1",
        curve_id="IV1",
        voc_v=35.42,
        irrad1_w_m2=965.0,
        temp1_c=42.0,
        temp2_c=45.0,
        isc_a=8.4,
        power_w=228.0,
        normalized="No",
        date_time="2024-08-11 11:04:00",
        raw_fields={"Voc": 35.42},
    )
    sensor = sensor_condition_from_info_row(info_row)
    assert sensor.stage == "sensor"
    assert sensor.data_origin == "sensor"
    assert sensor.sensor_mean_temperature_c == pytest.approx(43.5, rel=0.0, abs=1e-12)
    assert sensor.row_index == 0
    assert sensor.curve_id == "IV1"
    assert sensor.curve_sheet_name == "IV1"

    with pytest.raises(IVValidationError):
        SensorThermalCondition(irradiance_w_m2=0.0, temp1_c=40.0, temp2_c=42.0, voc_measured_v=35.0)
    with pytest.raises(IVValidationError):
        SensorThermalCondition(
            irradiance_w_m2=900.0, temp1_c=-273.15, temp2_c=42.0, voc_measured_v=35.0
        )
    with pytest.raises(IVValidationError):
        SensorThermalCondition(
            irradiance_w_m2=900.0, temp1_c=40.0, temp2_c=42.0, voc_measured_v=0.0
        )
    with pytest.raises(IVValidationError):
        SensorThermalCondition(
            irradiance_w_m2=True,
            temp1_c=40.0,
            temp2_c=42.0,
            voc_measured_v=35.0,
        )


def test_voc_derived_tmod_matches_legacy_formula_and_preserves_sensor_mean() -> None:
    placa = build_preset_plate()
    sensor = SensorThermalCondition(
        irradiance_w_m2=940.0,
        temp1_c=41.2,
        temp2_c=43.8,
        voc_measured_v=35.15,
    )
    derived = derive_tmod_from_voc(placa, sensor)

    # Independent legacy IV_CI_cor (5830-5841, 5957-5989) reference calculation.
    fit_params = pvlib.ivtools.sdm.fit_cec_sam(
        celltype="monoSi",
        v_mp=placa.v_mp_v,
        i_mp=placa.i_mp_a,
        v_oc=placa.v_oc_v,
        i_sc=placa.i_sc_a,
        alpha_sc=(placa.alpha_sc_percent_per_c / 100.0) * placa.i_sc_a,
        beta_voc=(placa.beta_voc_percent_per_c / 100.0) * placa.v_oc_v,
        gamma_pmp=placa.gamma_pmp_percent_per_c,
        cells_in_series=float(placa.cells_in_series),
        temp_ref=25.0,
    )
    _, _, _, _, n_ns_vth = pvlib.pvsystem.calcparams_desoto(
        effective_irradiance=sensor.irradiance_w_m2,
        temp_cell=42.5,
        alpha_sc=placa.alpha_sc_percent_per_c,
        a_ref=fit_params[4],
        I_L_ref=fit_params[0],
        I_o_ref=fit_params[1],
        R_sh_ref=fit_params[3],
        R_s=fit_params[2],
        EgRef=1.121,
        dEgdT=-0.0002677,
    )
    expected_delta = (
        n_ns_vth * constants.Boltzmann * (42.5 + 273.15)
    ) / constants.elementary_charge
    expected_tmod = 25.0 + (
        (1.0 / (placa.beta_voc_percent_per_c / 100.0))
        * (
            (sensor.voc_measured_v / placa.v_oc_v)
            - 1.0
            - ((expected_delta / 100.0) * np.log(sensor.irradiance_w_m2 / 1000.0))
        )
    )

    assert derived.stage == "derivado"
    assert derived.data_origin == "derived"
    assert derived.sensor_mean_temperature_c == pytest.approx(42.5, abs=1e-12)
    assert derived.reported_temperature_c == pytest.approx(42.5, abs=1e-12)
    assert sensor.sensor_mean_temperature_c == pytest.approx(42.5, abs=1e-12)
    assert derived.delta_thermal_voltage_v == pytest.approx(expected_delta, rel=1e-12, abs=1e-12)
    assert derived.derived_temperature_c == pytest.approx(expected_tmod, rel=1e-12, abs=1e-12)
    assert derived.derived_temperature_c != pytest.approx(derived.reported_temperature_c, abs=1e-3)

    zero_beta_placa = placa.model_copy(update={"beta_voc_percent_per_c": 0.0})
    with pytest.raises(IVValidationError):
        derive_tmod_from_voc(zero_beta_placa, sensor)

    extreme_voc_sensor = SensorThermalCondition(
        irradiance_w_m2=940.0,
        temp1_c=40.0,
        temp2_c=42.0,
        voc_measured_v=120.0,
    )
    with pytest.raises(IVCalculationError):
        derive_tmod_from_voc(placa, extreme_voc_sensor)


def test_iv_sim_preserves_legacy_temp_ref_alpha_grid_and_origin() -> None:
    # Use temp_ref_c != 25.0 to verify IV_sim uses placa.temp_ref_c (5784) and (alpha/100)*Isc.
    placa = build_manual_plate(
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
            temp_ref_c=45.0,
            cell_type="monoSi",
            noct_c=45.0,
        )
    )
    geff = 910.0
    tmod = 48.25
    n_points = 41

    sim = simulate_iv_for_correction(
        placa,
        irradiance_w_m2=geff,
        cell_temperature_c=tmod,
        point_count=n_points,
    )

    assert sim.data_origin == "simulated"
    assert sim.point_count == n_points
    assert sim.fit_inputs["temp_ref"] == 45.0
    assert sim.effective_assumptions["desoto_temp_ref_c"] == 25.0
    assert "desoto_alpha_sc_legacy_raw" not in sim.effective_assumptions
    assert sim.effective_assumptions["desoto_alpha_sc_a_per_c"] == sim.fit_inputs["alpha_sc"]
    assert sim.curve.desoto_inputs["alpha_sc"] == sim.fit_inputs["alpha_sc"]

    # Independent legacy IV_sim (5771-5815) reference calculation.
    fit = pvlib.ivtools.sdm.fit_cec_sam(
        celltype="monoSi",
        v_mp=placa.v_mp_v,
        i_mp=placa.i_mp_a,
        v_oc=placa.v_oc_v,
        i_sc=placa.i_sc_a,
        alpha_sc=(placa.alpha_sc_percent_per_c / 100.0) * placa.i_sc_a,
        beta_voc=(placa.beta_voc_percent_per_c / 100.0) * placa.v_oc_v,
        gamma_pmp=placa.gamma_pmp_percent_per_c,
        cells_in_series=float(placa.cells_in_series),
        temp_ref=placa.temp_ref_c,
    )
    il, i0, rs, rsh, n_ns_vth = pvlib.pvsystem.calcparams_desoto(
        effective_irradiance=geff,
        temp_cell=tmod,
        alpha_sc=(placa.alpha_sc_percent_per_c / 100.0) * placa.i_sc_a,
        a_ref=fit[4],
        I_L_ref=fit[0],
        I_o_ref=fit[1],
        R_sh_ref=fit[3],
        R_s=fit[2],
        EgRef=1.121,
        dEgdT=-0.0002677,
    )
    sde = {
        "photocurrent": il,
        "saturation_current": i0,
        "resistance_series": rs,
        "resistance_shunt": rsh,
        "nNsVth": n_ns_vth,
    }
    info = pvlib.pvsystem.singlediode(method="lambertw", **sde)
    v_ref = np.linspace(0.0, info["v_oc"], n_points)
    i_ref = pvlib.pvsystem.i_from_v(voltage=v_ref, method="lambertw", **sde)
    p_ref = v_ref * i_ref

    np.testing.assert_allclose(sim.voltage_v, v_ref, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(sim.current_a, i_ref, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(sim.power_w, p_ref, rtol=1e-12, atol=1e-12)

    sim_df = sim.to_dataframe()
    assert tuple(sim_df.columns) == ("Volts", "Amps", "Watts")
    assert len(sim_df) == n_points

    with pytest.raises(IVValidationError):
        simulate_iv_for_correction(
            placa, irradiance_w_m2=geff, cell_temperature_c=tmod, point_count=1
        )
    with pytest.raises(IVValidationError):
        simulate_iv_for_correction(
            placa,
            irradiance_w_m2=geff,
            cell_temperature_c=tmod,
            point_count=True,
        )


def test_correction_chain_item_isolates_measured_and_simulated_origins() -> None:
    placa = build_preset_plate()
    sensor = SensorThermalCondition(
        irradiance_w_m2=960.0,
        temp1_c=40.0,
        temp2_c=44.0,
        voc_measured_v=35.05,
        curve_id="IV1",
        curve_sheet_name="IV1",
    )
    measured = _sample_measured_curve(placa, sheet_name="IV1", points=33)
    measured_df = measured.to_dataframe()
    measured_before = measured_df.copy(deep=True)

    link = prepare_correction_chain_item(placa, sensor=sensor, measured_curve=measured_df)

    # Caller's measured DataFrame is untouched (no V_sim/I_sim/P_sim columns injected).
    pd.testing.assert_frame_equal(measured_df, measured_before)
    assert link.stage == "correccion"
    assert link.measured_data_origin == "measured"
    assert link.simulated_data_origin == "simulated"
    assert link.correction_applied is False
    assert link.reported_temperature_c == pytest.approx(42.0, abs=1e-12)
    assert link.effective_correction_temperature_c == link.derived.derived_temperature_c
    assert link.simulated_curve.cell_temperature_c == link.derived.derived_temperature_c
    assert link.simulated_curve.point_count == len(measured.volts)
    assert link.measured_curve.volts == measured.volts

    # Guard prevents wiring sensor-mean temperature into IV_sim inside CorrectionChainLink.
    wrong_temp_sim = simulate_iv_for_correction(
        placa,
        irradiance_w_m2=sensor.irradiance_w_m2,
        cell_temperature_c=sensor.sensor_mean_temperature_c,
        point_count=len(measured.volts),
    )
    with pytest.raises(IVValidationError):
        CorrectionChainLink(
            sensor=sensor,
            derived=link.derived,
            measured_curve=link.measured_curve,
            simulated_curve=wrong_temp_sim,
        )


@pytest.mark.parametrize("module_identity", ["MOD-250", None])
def test_prepare_correction_chain_from_measurement_book_and_r04_guard(
    module_identity: str | None,
) -> None:
    placa = build_preset_plate()
    curve1 = _sample_measured_curve(placa, sheet_name="IV1", points=29, voc_scale=0.93)
    curve2 = _sample_measured_curve(placa, sheet_name="IV2", points=35, voc_scale=0.91)
    info_headers: list[object] = [*INFO_LEGACY_COLUMNS, "Module"]
    info_rows: list[list[object]] = [
        [
            "IV1",
            "No",
            "2024-08-11 11:04:00",
            curve1.p_mp_w,
            curve1.i_sc_a,
            curve1.v_oc_v,
            curve1.amps[int(np.argmax(curve1.watts))],
            curve1.volts[int(np.argmax(curve1.watts))],
            0.75,
            960.0,
            40.0,
            44.0,
            module_identity,
        ],
        [
            "IV2",
            "No",
            "2024-08-11 11:10:00",
            curve2.p_mp_w,
            curve2.i_sc_a,
            curve2.v_oc_v,
            curve2.amps[int(np.argmax(curve2.watts))],
            curve2.volts[int(np.argmax(curve2.watts))],
            0.74,
            880.0,
            46.0,
            48.0,
            module_identity,
        ],
    ]
    raw = _build_xlsx_bytes(
        [
            # Deliberately put Info first to assert R-03 sheet resolution by name.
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
    book = load_measurement_book_bytes(raw)
    assert book.module_identity == module_identity

    if module_identity is None:
        with (
            patch(
                "sunergy.iv.prepare_correction_chain_item",
                side_effect=AssertionError("Correction chain calculated before confirmation"),
            ),
            pytest.raises(PlateIdentityError, match=USER_SAME_MODULE_CONFIRMATION) as error,
        ):
            prepare_correction_chain(placa, measurement_book=book)
        rejection = error.value.validation
        assert rejection is not None and not rejection.passed
        assert rejection.requires_user_confirmation
        assert rejection.missing_plate_fields == ("workbook.module_identity", "plate_identity")
    else:
        with pytest.raises(PlateIdentityError, match="does not match plate identity"):
            prepare_correction_chain(
                placa,
                measurement_book=book,
                plate_identity="OTHER-570",
                user_confirmation=USER_SAME_MODULE_CONFIRMATION,
            )

    chain = prepare_correction_chain(
        placa,
        measurement_book=book,
        plate_identity=module_identity,
        user_confirmation=USER_SAME_MODULE_CONFIRMATION if module_identity is None else None,
    )
    assert chain.stages == IV_CORRECTION_CHAIN_STAGES
    assert chain.measurement_book_sha256 == book.sha256
    assert chain.identity_validation is not None and chain.identity_validation.passed
    assert chain.identity_validation.confirmed_by_user == (module_identity is None)
    assert chain.identity_validation.verified_against_plate == (module_identity is not None)
    assert len(chain.items) == 2

    item0, item1 = chain.items
    assert item0.measured_curve.sheet_name == "IV1"
    assert item0.simulated_curve.point_count == len(curve1.volts)
    assert item0.reported_temperature_c == pytest.approx(42.0, abs=1e-12)
    assert item1.measured_curve.sheet_name == "IV2"
    assert item1.simulated_curve.point_count == len(curve2.volts)
    assert item1.reported_temperature_c == pytest.approx(47.0, abs=1e-12)
