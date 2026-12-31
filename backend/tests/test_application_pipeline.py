"""Offline end-to-end tests for F3-001 (``sunergy.application.run_pipeline``)."""

from __future__ import annotations

import ast
import io
import json
import socket
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.application import (
    PipelineOptions,
    PipelineRequest,
    PipelineResult,
    S7CorrectionOptions,
    run_pipeline,
)
from sunergy.contracts import Placa
from sunergy.iv import simulate_iv_for_correction
from sunergy.measurements import (
    INFO_LEGACY_COLUMNS,
    USER_SAME_MODULE_CONFIRMATION,
    load_measurement_book_bytes,
)
from sunergy.plate import ManualPlateInput, PresetPlateInput, build_preset_plate

ROOT = Path(__file__).resolve().parents[2]
APPLICATION_PATH = ROOT / "backend/src/sunergy/application.py"
TMY_RAW_CSV = ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"
MVP_G_CSV = ROOT / "tests/fixtures/legacy/mvp/g_2019_8760.csv"
MVP_PE_CSV = ROOT / "tests/fixtures/legacy/mvp/PE_2019_8760.csv"
S0_TEMIXCO_JSON = ROOT / "tests/fixtures/legacy/s0/s0_placa_temixco.json"
S5_RESUME_IV_CSV = ROOT / "tests/fixtures/legacy/s5/resume_IV.csv"
S5_RESUME_DF_CSV = ROOT / "tests/fixtures/legacy/s5/resume_df.csv"
S6_PE_TABLE_CSV = ROOT / "tests/fixtures/legacy/s6/PE_table.csv"


def _block_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Network socket access is forbidden in offline F3-001 tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)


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


def _build_measurement_book_bytes_for_plate(
    placa: Placa,
    *,
    module_identity: str | None = "MOD-TEMIXCO-250",
    curve_count: int = 12,
    points_per_curve: int = 160,
) -> bytes:
    sheets: list[tuple[str, Sequence[Sequence[object]]]] = []
    info_headers: list[object] = [*INFO_LEGACY_COLUMNS, "Module"]
    info_rows: list[list[object]] = [info_headers]

    for idx in range(1, curve_count + 1):
        sheet_name = f"IV{idx}"
        irrad = 820.0 + (idx % 4) * 55.0
        temp_sensor = 42.0 + (idx % 3) * 3.0
        sim = simulate_iv_for_correction(
            placa,
            irradiance_w_m2=irrad,
            cell_temperature_c=temp_sensor,
            point_count=points_per_curve,
        )
        volts = np.asarray(sim.voltage_v, dtype=np.float64) * 0.992
        amps = np.asarray(sim.current_a, dtype=np.float64) * 0.988
        watts = volts * amps

        curve_rows: list[list[object]] = [["Volts", "Amps", "Watts"]]
        for v_val, i_val, w_val in zip(volts, amps, watts, strict=True):
            curve_rows.append([float(v_val), float(i_val), float(w_val)])
        sheets.append((sheet_name, curve_rows))

        mpp_idx = int(np.argmax(watts))
        info_rows.append(
            [
                sheet_name,
                "No",
                f"2024-08-11 11:{idx:02d}:00",
                float(watts[mpp_idx]),
                float(amps[0]),
                float(volts[-1]),
                float(amps[mpp_idx]),
                float(volts[mpp_idx]),
                0.75,
                irrad,
                temp_sensor - 1.0,
                temp_sensor + 1.0,
                module_identity,
            ]
        )

    # Place Info intentionally at the end (matching R-03 positional hazard).
    sheets.append(("Info", info_rows))
    return _build_xlsx_bytes(sheets)


def _make_sy_weather_df(periods: int = 24, interval_minutes: int = 60) -> pd.DataFrame:
    index = pd.date_range(
        "2024-06-21 06:00:00-06:00",
        periods=periods,
        freq=f"{interval_minutes}min",
        name="Time",
    )
    return pd.DataFrame(
        {
            "Year": index.year.to_numpy(dtype=np.int64),
            "Month": index.month.to_numpy(dtype=np.int64),
            "Day": index.day.to_numpy(dtype=np.int64),
            "Hour": index.hour.to_numpy(dtype=np.int64),
            "Minute": index.minute.to_numpy(dtype=np.int64),
            "temp_air": np.full(periods, 24.0, dtype=np.float64),
            "temp_dew": np.full(periods, 9.0, dtype=np.float64),
            "dhi": np.full(periods, 120.0, dtype=np.float64),
            "dni": np.full(periods, 700.0, dtype=np.float64),
            "ghi": np.full(periods, 650.0, dtype=np.float64),
            "albedo": np.full(periods, 0.16, dtype=np.float64),
            "pressure": np.full(periods, 880.0, dtype=np.float64),
            "wind_direction": np.full(periods, 180.0, dtype=np.float64),
            "wind_speed": np.full(periods, 1.8, dtype=np.float64),
        },
        index=index,
    )


def _manual_plate_570() -> ManualPlateInput:
    return ManualPlateInput(
        p_max_w=570.0,
        v_mp_v=42.3,
        i_mp_a=13.48,
        v_oc_v=50.8,
        i_sc_a=14.25,
        alpha_sc_percent_per_c=0.045,
        beta_voc_percent_per_c=-0.26,
        gamma_pmp_percent_per_c=-0.34,
        cells_in_series=144,
        temp_ref_c=25.0,
        cell_type="monoSi",
        noct_c=45.0,
    )


def test_application_has_no_dash_http_legacy_or_disk_io() -> None:
    """application.py must never import Dash/HTTP/legacy or perform disk reads."""
    source = APPLICATION_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(APPLICATION_PATH))

    forbidden_roots = {
        "dash",
        "plotly",
        "dash_bootstrap_components",
        "dash_leaflet",
        "frontend_dash",
        "legacy",
        "fastapi",
        "httpx",
        "httpx2",
        "requests",
        "urllib",
    }
    forbidden_calls = {"open", "read_csv", "read_bytes", "read_text", "read_excel"}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots = {alias.name.split(".")[0] for alias in node.names}
            assert not (roots & forbidden_roots), f"Forbidden import: {roots & forbidden_roots}"
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            assert root not in forbidden_roots, f"Forbidden import from {node.module}"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in forbidden_calls:
                raise AssertionError(f"Forbidden disk I/O call {node.func.id} in application.py")
            if isinstance(node.func, ast.Attribute) and node.func.attr in forbidden_calls:
                raise AssertionError(
                    f"Forbidden disk I/O method .{node.func.attr} in application.py"
                )


def test_run_pipeline_e2e_prueba_temixco_faiman_offline_matches_fixtures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Offline in-memory e2e run for Prueba(Temixco)/Faiman chains S0-S6 against fixtures."""
    _block_sockets(monkeypatch)
    tmy_df = pd.read_csv(TMY_RAW_CSV)
    tmy_snapshot = tmy_df.copy(deep=True)

    result = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="tmy",
                iv_method="PE",
                summary_months=tuple(range(1, 13)),
                summary_drop_zeros=True,
            ),
            weather=tmy_df,
        )
    )

    # Caller's DataFrame must not be mutated.
    pd.testing.assert_frame_equal(tmy_df, tmy_snapshot)

    assert isinstance(result, PipelineResult)
    assert result.ok is True
    assert result.status == "ok"
    assert result.error is None
    assert result.executed_stages == ("S0", "S1", "S2", "S3", "S4", "S5", "S6")
    assert result.s7 is None

    # S0 against s0_placa_temixco.json
    s0_fixture = json.loads(S0_TEMIXCO_JSON.read_text(encoding="utf-8"))
    assert len(result.plates) == 1
    assert result.plates_c06[0]["Pmax"] == float(s0_fixture["fields"]["Pmax"]["value"])
    assert result.plates_c06[0]["Voc"] == float(s0_fixture["fields"]["Voc"]["value"])

    # S2 POA & S3 Faiman against mvp/g_2019_8760.csv
    g_ref = pd.read_csv(MVP_G_CSV)
    assert result.poa_frame is not None
    assert result.thermal_frame is not None
    assert len(result.thermal_frame) == 8760
    for col in (
        "Poa_global",
        "Poa_direct",
        "Poa_diffuse",
        "Poa_sky_diffuse",
        "Poa_ground_diffuse",
        "TFeinman",
    ):
        np.testing.assert_allclose(
            result.thermal_frame[col].to_numpy(dtype=np.float64),
            g_ref[col].to_numpy(dtype=np.float64),
            rtol=1e-12,
            atol=1e-12,
        )

    # S4 against mvp/PE_2019_8760.csv
    pe_ref = pd.read_csv(MVP_PE_CSV)
    assert result.electrical is not None
    pe_actual = result.electrical.primary.frame
    for col in ("Poa_global", "Gamma_F", "Isc0_F", "Voc_F", "Imax_F", "Vmax_F", "Pmax_F", "AF"):
        np.testing.assert_allclose(
            pe_actual[col].to_numpy(dtype=np.float64),
            pe_ref[col].to_numpy(dtype=np.float64),
            rtol=1e-9,
            atol=1e-12,
        )

    # S5 against s5/resume_IV.csv and s5/resume_df.csv
    assert result.summary is not None
    resume_iv_ref = pd.read_csv(S5_RESUME_IV_CSV)
    resume_iv_actual = result.summary.resume
    assert list(resume_iv_actual["Condiciones"]) == list(resume_iv_ref["Condiciones"])
    for col in ("Geff", "Tcell", "Voc", "Isc", "Potencia", "Vm", "Im"):
        np.testing.assert_allclose(
            resume_iv_actual[col].to_numpy(dtype=np.float64),
            resume_iv_ref[col].to_numpy(dtype=np.float64),
            rtol=1e-9,
            atol=1e-12,
        )

    resume_df_ref = pd.read_csv(S5_RESUME_DF_CSV)
    assert [pd.Timestamp(val).isoformat() for val in result.summary.extrema_primary["Fechas"]] == [
        pd.Timestamp(val).isoformat() for val in resume_df_ref["Fechas"]
    ]
    assert list(result.summary.extrema_primary["Parametros Electricos"]) == list(
        resume_df_ref["Parametros Electricos"]
    )

    # S6 PE against s6/PE_table.csv
    assert result.iv is not None
    assert result.iv.method == "PE"
    assert len(result.iv.primary.curves) == 5
    assert all(len(curve.voltage_v) == 100 for curve in result.iv.primary.curves)
    pe_table_ref = pd.read_csv(S6_PE_TABLE_CSV)
    pe_table_actual = result.iv.primary.table_dataframe()
    assert list(pe_table_actual["Condiciones"]) == list(pe_table_ref["Condiciones"])
    for col in (
        "ISC (Error %)",
        "VOC (Error %)",
        "IM (Error %)",
        "VM (Error %)",
        "POT (Error %)",
        "Irradiancia",
        "T_cell",
    ):
        np.testing.assert_allclose(
            pe_table_actual[col].to_numpy(dtype=np.float64),
            pe_table_ref[col].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=0.0,
        )


def test_run_pipeline_explicit_typed_failures_and_unavailable_branches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing inputs, disk paths, bad options, and unavailable branches fail explicitly."""
    _block_sockets(monkeypatch)
    sy_df = _make_sy_weather_df()

    # 1. Invalid options at input boundary.
    bad_opts = run_pipeline(
        {
            "options": {
                "latitude_deg": 95.0,
                "longitude_deg": -99.23625,
                "modules": [{"kind": "preset"}],
            },
            "weather": sy_df,
        }
    )
    assert bad_opts.ok is False
    assert bad_opts.status == "error"
    assert bad_opts.error is not None
    assert bad_opts.error.stage == "input"
    assert bad_opts.error.code == "ValidationError"

    # 2. Missing weather input -> S1 typed error.
    no_weather = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
            ),
            weather=None,
        )
    )
    assert no_weather.ok is False
    assert no_weather.status == "error"
    assert no_weather.executed_stages == ("S0",)
    assert no_weather.error is not None
    assert no_weather.error.stage == "S1"
    assert no_weather.error.code == "MISSING_WEATHER_INPUT"

    # 3. Disk path rejected explicitly (in-memory only).
    path_weather = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
            ),
            weather=TMY_RAW_CSV,
        )
    )
    assert path_weather.ok is False
    assert path_weather.status == "error"
    assert path_weather.error is not None
    assert path_weather.error.stage == "S1"
    assert path_weather.error.code == "DISK_IO_FORBIDDEN"

    # 4. Manual module without explicit thermal_profiles -> S3 typed error (no silent defaults).
    no_thermal = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(_manual_plate_570(),),
                weather_mode="sy",
                sy_interval_minutes=60,
            ),
            weather=sy_df,
        )
    )
    assert no_thermal.ok is False
    assert no_thermal.status == "error"
    assert no_thermal.error is not None
    assert no_thermal.error.stage == "S3"
    assert no_thermal.error.code == "MISSING_THERMAL_PROFILES"

    # 5. Unavailable general module_iv branch (501 equivalent) -> status="unavailable".
    unavail_mod = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                iv_method="module_iv",
                module_iv_model_id="unimplemented-v1",
            ),
            weather=sy_df,
        )
    )
    assert unavail_mod.ok is False
    assert unavail_mod.status == "unavailable"
    assert unavail_mod.executed_stages == ("S0", "S1", "S2", "S3", "S4", "S5")
    assert unavail_mod.error is not None
    assert unavail_mod.error.stage == "S6"
    assert unavail_mod.error.code == "SimulationUnavailable"
    assert unavail_mod.iv is None

    # 6. VE without ve_grid -> explicit S6 error.
    no_ve_grid = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                iv_method="VE",
            ),
            weather=sy_df,
        )
    )
    assert no_ve_grid.ok is False
    assert no_ve_grid.status == "error"
    assert no_ve_grid.error is not None
    assert no_ve_grid.error.stage == "S6"
    assert no_ve_grid.error.code == "MISSING_VE_GRID"

    # 7. CI without measured conditions or with correction_enabled=True -> explicit failure/unavail.
    ci_missing = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                iv_method="CI",
            ),
            weather=sy_df,
        )
    )
    assert ci_missing.ok is False
    assert ci_missing.status == "error"
    assert ci_missing.error is not None
    assert ci_missing.error.stage == "S6"
    assert ci_missing.error.code == "MISSING_CI_INPUTS"

    book_bytes = _build_measurement_book_bytes_for_plate(build_preset_plate(), curve_count=2)
    ci_corr_unavail = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                iv_method="CI",
                ci_irradiance_w_m2=900.0,
                ci_temperature_c=42.0,
                ci_correction_enabled=True,
                ci_plate_identity="MOD-TEMIXCO-250",
            ),
            weather=sy_df,
            measurement_book=book_bytes,
        )
    )
    assert ci_corr_unavail.ok is False
    assert ci_corr_unavail.status == "unavailable"
    assert ci_corr_unavail.error is not None
    assert ci_corr_unavail.error.stage == "S6"
    assert ci_corr_unavail.error.code == "IVCorrectionUnavailableError"

    # 8. S7 enabled without measurement_book -> explicit S7 error.
    s7_missing_book = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                iv_method="PE",
                s7=S7CorrectionOptions(enabled=True),
            ),
            weather=sy_df,
            measurement_book=None,
        )
    )
    assert s7_missing_book.ok is False
    assert s7_missing_book.status == "error"
    assert s7_missing_book.executed_stages == ("S0", "S1", "S2", "S3", "S4", "S5", "S6")
    assert s7_missing_book.error is not None
    assert s7_missing_book.error.stage == "S7"
    assert s7_missing_book.error.code == "MISSING_MEASUREMENT_BOOK"


def test_run_pipeline_optional_s7_and_r04_identity_enforcement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Optional S7 chains M2 correction + Bootstrap and enforces R-04 plate-workbook identity."""
    _block_sockets(monkeypatch)
    sy_df = _make_sy_weather_df()
    temixco_placa = build_preset_plate()

    strict_book = _build_measurement_book_bytes_for_plate(
        temixco_placa,
        module_identity="MOD-TEMIXCO-250",
        curve_count=12,
    )
    ok_strict = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                iv_method="PE",
                s7=S7CorrectionOptions(
                    enabled=True,
                    method="M2",
                    measurement_mode="Completos",
                    analysis_action="Simu_Med",
                    representative_curve=True,
                    table_selection="Med_i/Sim_u",
                    validate_identity=True,
                    plate_identity="MOD-TEMIXCO-250",
                    require_explicit_identity=True,
                ),
            ),
            weather=sy_df,
            measurement_book=strict_book,
        )
    )
    assert ok_strict.ok is True
    assert ok_strict.status == "ok"
    assert ok_strict.executed_stages == ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7")
    assert ok_strict.s7 is not None
    assert ok_strict.s7.identity_validation is not None
    assert ok_strict.s7.identity_validation.passed is True
    assert ok_strict.s7.identity_validation.verification_mode == "strict_plate_verified"
    assert ok_strict.s7.correction.method == "M2"
    assert len(ok_strict.s7.correction.measured_results) == 12
    assert len(ok_strict.s7.correction.simulated_results) == 12
    assert ok_strict.s7.table_selection is not None
    assert ok_strict.s7.bootstrap is not None
    assert ok_strict.s7.bootstrap.enabled is True
    assert ok_strict.s7.bootstrap.measured is not None
    assert ok_strict.s7.bootstrap.simulated is not None

    # R-04: missing plate/workbook identity without user confirmation must fail explicitly.
    unidentified_book = _build_measurement_book_bytes_for_plate(
        temixco_placa,
        module_identity=None,
        curve_count=6,
    )
    unconfirmed = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                s7=S7CorrectionOptions(
                    enabled=True,
                    validate_identity=True,
                    plate_identity=None,
                    user_confirmation=None,
                ),
            ),
            weather=sy_df,
            measurement_book=unidentified_book,
        )
    )
    assert unconfirmed.ok is False
    assert unconfirmed.status == "error"
    assert unconfirmed.error is not None
    assert unconfirmed.error.stage == "S7"
    assert unconfirmed.error.code == "PlateIdentityError"
    assert unconfirmed.error.identity_validation is not None
    assert unconfirmed.error.identity_validation["requires_user_confirmation"] is True

    # R-04: explicit user confirmation succeeds with recorded unverified warning.
    confirmed = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                s7=S7CorrectionOptions(
                    enabled=True,
                    validate_identity=True,
                    plate_identity=None,
                    require_explicit_identity=False,
                    user_confirmation=USER_SAME_MODULE_CONFIRMATION,
                ),
            ),
            weather=sy_df,
            measurement_book=unidentified_book,
        )
    )
    assert confirmed.ok is True
    assert confirmed.s7 is not None
    assert confirmed.s7.identity_validation is not None
    assert confirmed.s7.identity_validation.verification_mode == "user_confirmed_unverified"
    assert confirmed.s7.identity_validation.warning is not None

    # R-04: mismatched plate_identity fails explicitly.
    mismatch_id = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                s7=S7CorrectionOptions(
                    enabled=True,
                    validate_identity=True,
                    plate_identity="OTHER-MODULE-999",
                ),
            ),
            weather=sy_df,
            measurement_book=strict_book,
        )
    )
    assert mismatch_id.ok is False
    assert mismatch_id.error is not None
    assert mismatch_id.error.stage == "S7"
    assert mismatch_id.error.code == "PlateIdentityError"

    # R-04: wrong-module electrical curves (570 W book vs 250 W Temixco plate) fail explicitly.
    wrong_module_book = _build_measurement_book_bytes_for_plate(
        Placa(
            p_max_w=570.0,
            v_mp_v=42.3,
            i_mp_a=13.48,
            v_oc_v=50.8,
            i_sc_a=14.25,
            alpha_sc_percent_per_c=0.045,
            beta_voc_percent_per_c=-0.26,
            gamma_pmp_percent_per_c=-0.34,
            cells_in_series=144,
            temp_ref_c=25.0,
            cell_type="monoSi",
        ),
        module_identity="MOD-TEMIXCO-250",
        curve_count=6,
    )
    mismatch_elec = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                s7=S7CorrectionOptions(
                    enabled=True,
                    validate_identity=True,
                    plate_identity="MOD-TEMIXCO-250",
                ),
            ),
            weather=sy_df,
            measurement_book=wrong_module_book,
        )
    )
    assert mismatch_elec.ok is False
    assert mismatch_elec.error is not None
    assert mismatch_elec.error.stage == "S7"
    assert mismatch_elec.error.code == "PlateIdentityError"


def _make_two_year_distinguishable_sy_df() -> pd.DataFrame:
    """Build a continuous 48-hour SY DataFrame spanning 2020-12-31 and 2021-01-01."""
    index = pd.date_range(
        "2020-12-31 00:00:00-06:00",
        periods=48,
        freq="60min",
        name="Time",
    )
    years = index.year.to_numpy(dtype=np.int64)
    is_2021 = years == 2021
    hours = index.hour.to_numpy(dtype=np.int64)
    is_day = (hours >= 8) & (hours <= 16)

    ghi = np.where(is_day, np.where(is_2021, 860.0, 390.0), 0.0)
    dni = np.where(is_day, np.where(is_2021, 920.0, 420.0), 0.0)
    dhi = np.where(is_day, np.where(is_2021, 140.0, 80.0), 0.0)
    temp_air = np.where(is_2021, 33.0, 17.0)

    return pd.DataFrame(
        {
            "Year": years,
            "Month": index.month.to_numpy(dtype=np.int64),
            "Day": index.day.to_numpy(dtype=np.int64),
            "Hour": hours,
            "Minute": index.minute.to_numpy(dtype=np.int64),
            "temp_air": temp_air,
            "temp_dew": np.full(48, 8.0, dtype=np.float64),
            "dhi": dhi,
            "dni": dni,
            "ghi": ghi,
            "albedo": np.full(48, 0.18, dtype=np.float64),
            "pressure": np.full(48, 880.0, dtype=np.float64),
            "wind_direction": np.full(48, 180.0, dtype=np.float64),
            "wind_speed": np.full(48, 1.5, dtype=np.float64),
        },
        index=index,
    )


def test_run_pipeline_summary_year_filters_sy_s5_pe_without_mutating_s4(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Year-Time-IV (summary_year) filters SY S5/PE (1 & 2 modules) without altering S4."""
    _block_sockets(monkeypatch)
    sy_two_years = _make_two_year_distinguishable_sy_df()

    res_default = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                iv_method="PE",
            ),
            weather=sy_two_years,
        )
    )
    res_2020 = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                summary_year=2020,
                iv_method="PE",
            ),
            weather=sy_two_years,
        )
    )
    res_2021 = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                summary_year=2021,
                iv_method="PE",
            ),
            weather=sy_two_years,
        )
    )

    for res in (res_default, res_2020, res_2021):
        assert res.ok is True
        assert res.electrical is not None
        assert res.summary is not None
        assert res.iv is not None and res.iv.method == "PE"
        assert len(res.electrical.primary.frame) == 48
        assert sorted(int(y) for y in res.electrical.primary.frame["Year"].unique()) == [2020, 2021]

    # S4 annual series must remain bit-identical regardless of summary_year.
    pd.testing.assert_frame_equal(
        res_2020.electrical.primary.frame,  # type: ignore[union-attr]
        res_default.electrical.primary.frame,  # type: ignore[union-attr]
    )
    pd.testing.assert_frame_equal(
        res_2021.electrical.primary.frame,  # type: ignore[union-attr]
        res_default.electrical.primary.frame,  # type: ignore[union-attr]
    )

    # S5 extrema timestamps must belong exclusively to the selected SY year.
    fechas_2020 = [pd.Timestamp(ts).year for ts in res_2020.summary.extrema_primary["Fechas"]]  # type: ignore[union-attr]
    fechas_2021 = [pd.Timestamp(ts).year for ts in res_2021.summary.extrema_primary["Fechas"]]  # type: ignore[union-attr]
    fechas_default = [
        pd.Timestamp(ts).year
        for ts in res_default.summary.extrema_primary["Fechas"]  # type: ignore[union-attr]
    ]
    assert set(fechas_2020) == {2020}
    assert set(fechas_2021) == {2021}
    assert set(fechas_default) == {2020, 2021}

    # S5 resume_IV and S6 PE table & curves must differ clearly between 2020 and 2021.
    resume_2020 = res_2020.summary.resume  # type: ignore[union-attr]
    resume_2021 = res_2021.summary.resume  # type: ignore[union-attr]
    assert float(resume_2021["Potencia"].max()) > float(resume_2020["Potencia"].max())
    assert float(resume_2021["Geff"].max()) > float(resume_2020["Geff"].max())

    pe_2020 = res_2020.iv.primary.table_dataframe()  # type: ignore[union-attr]
    pe_2021 = res_2021.iv.primary.table_dataframe()  # type: ignore[union-attr]
    assert float(pe_2021["Irradiancia"].max()) > float(pe_2020["Irradiancia"].max())
    assert not np.allclose(
        np.asarray(res_2020.iv.primary.curves[0].current_a),  # type: ignore[union-attr]
        np.asarray(res_2021.iv.primary.curves[0].current_a),  # type: ignore[union-attr]
    )

    # 2-module check: both primary and secondary S5/PE reflect summary_year (no B-01 gap).
    from sunergy.thermal_contracts import FaimanProfile

    second_mod = _manual_plate_570()
    faiman_profile = FaimanProfile(
        profile_id="legacy-faiman-v1",
        u0_w_m2_k=25.0,
        u1_w_m2_k_per_m_s=6.84,
    )

    two_2020 = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(), second_mod),
                weather_mode="sy",
                sy_interval_minutes=60,
                thermal_profiles=(faiman_profile,),
                summary_year=2020,
                iv_method="PE",
            ),
            weather=sy_two_years,
        )
    )
    two_2021 = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(), second_mod),
                weather_mode="sy",
                sy_interval_minutes=60,
                thermal_profiles=(faiman_profile,),
                summary_year=2021,
                iv_method="PE",
            ),
            weather=sy_two_years,
        )
    )
    assert two_2020.ok is True and two_2021.ok is True
    assert two_2020.summary is not None and two_2020.summary.extrema_secondary is not None
    assert two_2021.summary is not None and two_2021.summary.extrema_secondary is not None
    assert {pd.Timestamp(ts).year for ts in two_2020.summary.extrema_secondary["Fechas"]} == {2020}
    assert {pd.Timestamp(ts).year for ts in two_2021.summary.extrema_secondary["Fechas"]} == {2021}
    assert two_2020.iv is not None and two_2020.iv.secondary is not None
    assert two_2021.iv is not None and two_2021.iv.secondary is not None
    assert float(two_2021.iv.secondary.table_dataframe()["Irradiancia"].max()) > float(
        two_2020.iv.secondary.table_dataframe()["Irradiancia"].max()
    )

    # Invalid summary_year not present in SY -> explicit S5 error.
    bad_year = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(),),
                weather_mode="sy",
                sy_interval_minutes=60,
                summary_year=2025,
                iv_method="PE",
            ),
            weather=sy_two_years,
        )
    )
    assert bad_year.ok is False
    assert bad_year.error is not None
    assert bad_year.error.stage == "S5"
    assert bad_year.error.code == "INVALID_SUMMARY_YEAR"

    # summary_year with weather_mode='tmy' -> explicit input ValidationError.
    tmy_with_year = run_pipeline(
        {
            "options": {
                "latitude_deg": 18.84045,
                "longitude_deg": -99.23625,
                "modules": [{"kind": "preset"}],
                "weather_mode": "tmy",
                "summary_year": 2019,
            },
            "weather": pd.read_csv(TMY_RAW_CSV),
        }
    )
    assert tmy_with_year.ok is False
    assert tmy_with_year.error is not None
    assert tmy_with_year.error.stage == "input"
    assert tmy_with_year.error.code == "ValidationError"


def test_s7_slot_two_checks_request_book_even_when_ci_has_second_curve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R-04. Identical ratings, distinct specimen IDs. A CI curve carries no S7 book."""
    _block_sockets(monkeypatch)
    plate = build_preset_plate()
    first, second = (
        _build_measurement_book_bytes_for_plate(plate, module_identity=key, curve_count=6)
        for key in ("MOD-1", "MOD-2")
    )
    result = run_pipeline(
        PipelineRequest(
            options=PipelineOptions(
                latitude_deg=18.84045,
                longitude_deg=-99.23625,
                modules=(PresetPlateInput(), PresetPlateInput()),
                weather_mode="sy",
                sy_interval_minutes=60,
                iv_method="CI",
                ci_irradiance_w_m2=875,
                ci_temperature_c=45,
                ci_plate_identity="MOD-1",
                ci_require_explicit_identity=True,
                ci_second_selection="F",
                s7=S7CorrectionOptions(
                    module_slot=2, plate_identity="MOD-2", require_explicit_identity=True
                ),
            ),
            weather=_make_sy_weather_df(),
            measurement_book=first,
            ci_second_measured_curve=load_measurement_book_bytes(second).curves[0],
        )
    )
    assert result.executed_stages[-1] == "S6"
    assert result.error is not None and result.error.stage == "S7"
    assert result.error.code == "PlateIdentityError"
    assert "MOD-1" in result.error.message and "MOD-2" in result.error.message
