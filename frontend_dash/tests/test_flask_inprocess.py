"""Real Dash + Flask in-process E2E tests (no stubs, no external HTTP, no persistent server)."""

from __future__ import annotations

import base64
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

from frontend_dash import adapter, create_app
from sunergy.iv import simulate_iv_for_correction
from sunergy.measurements import INFO_LEGACY_COLUMNS
from sunergy.plate import build_preset_plate

REPO_ROOT = Path(__file__).resolve().parents[2]
TMY_RAW_CSV = REPO_ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"
S5_RESUME_IV_CSV = REPO_ROOT / "tests/fixtures/legacy/s5/resume_IV.csv"
S5_RESUME_DF_CSV = REPO_ROOT / "tests/fixtures/legacy/s5/resume_df.csv"
S6_PE_TABLE_CSV = REPO_ROOT / "tests/fixtures/legacy/s6/PE_table.csv"
# docs/tolerancias.md §S5 (2026-12-10 bounded signature for S0->S5 MVP: Voc/Potencia/Vm rtol=7e-11)
_S5_RESUME_IV_LEGACY_TOLS: dict[str, tuple[float, float]] = {
    "Geff": (1e-13, 0.0),
    "Tcell": (1e-12, 1e-12),
    "Voc": (7e-11, 0.0),
    "Isc": (1e-13, 0.0),
    "Potencia": (7e-11, 0.0),
    "Vm": (7e-11, 0.0),
    "Im": (1e-13, 0.0),
}


def _block_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("External network socket access is forbidden in in-process tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)


def _find_callback_entry(app: Any, target_output_id: str) -> tuple[str, dict[str, Any]]:
    for key, spec in app.callback_map.items():
        raw_out = spec.get("output")
        outputs = raw_out if isinstance(raw_out, (list, tuple)) else [raw_out]
        if any(getattr(out, "component_id", None) == target_output_id for out in outputs):
            return key, spec
    raise KeyError(f"Callback for output id {target_output_id!r} not found")


def _post_callback(
    client: Any,
    app: Any,
    target_output_id: str,
    *,
    input_overrides: dict[tuple[str, str], Any] | None = None,
    state_overrides: dict[tuple[str, str], Any] | None = None,
    changed_prop_ids: list[str] | None = None,
) -> dict[str, Any]:
    output_key, spec = _find_callback_entry(app, target_output_id)
    in_ovr = input_overrides or {}
    st_ovr = state_overrides or {}

    inputs_payload = [
        {
            "id": item["id"],
            "property": item["property"],
            "value": in_ovr.get((item["id"], item["property"])),
        }
        for item in spec["inputs"]
    ]
    state_payload = [
        {
            "id": item["id"],
            "property": item["property"],
            "value": st_ovr.get((item["id"], item["property"])),
        }
        for item in spec["state"]
    ]
    raw_out = spec["output"]
    is_multi = isinstance(raw_out, (list, tuple))
    outputs_list = [
        {"id": out.component_id, "property": out.component_property}
        for out in (raw_out if is_multi else [raw_out])
    ]
    payload: dict[str, Any] = {
        "output": output_key,
        "outputs": outputs_list if is_multi else outputs_list[0],
        "inputs": inputs_payload,
        "state": state_payload,
        "changedPropIds": changed_prop_ids
        or [f"{item['id']}.{item['property']}" for item in spec["inputs"][:1]],
    }
    resp = client.post(
        "/_dash-update-component",
        data=json.dumps(payload),
        content_type="application/json",
    )
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return json.loads(resp.get_data(as_text=True))


def _find_component_in_layout(node: Any, target_id: str) -> dict[str, Any] | None:
    if isinstance(node, dict):
        props = node.get("props")
        if isinstance(props, dict):
            if props.get("id") == target_id:
                return node
            found = _find_component_in_layout(props.get("children"), target_id)
            if found is not None:
                return found
    elif isinstance(node, list):
        for child in node:
            found = _find_component_in_layout(child, target_id)
            if found is not None:
                return found
    return None


def _extract_datatables_by_id(node: Any) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}

    def _walk(item: Any) -> None:
        if isinstance(item, dict):
            props = item.get("props")
            if isinstance(props, dict):
                comp_id = props.get("id")
                if item.get("type") == "DataTable" and isinstance(comp_id, str):
                    found[comp_id] = props
                _walk(props.get("children"))
        elif isinstance(item, list):
            for child in item:
                _walk(child)

    _walk(node)
    return found


def _collect_text(node: Any) -> str:
    parts: list[str] = []

    def _walk(item: Any) -> None:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict):
            props = item.get("props")
            if isinstance(props, dict):
                _walk(props.get("children"))
        elif isinstance(item, list):
            for child in item:
                _walk(child)

    _walk(node)
    return " ".join(parts)


def _make_xlsx_bytes(
    *,
    module_identity: str | None = "MOD-TEMIXCO-250",
    target_placa: Any | None = None,
) -> bytes:
    placa = target_placa if target_placa is not None else build_preset_plate()
    sheets: list[tuple[str, Sequence[Sequence[object]]]] = []
    info_rows: list[list[object]] = [[*INFO_LEGACY_COLUMNS, "Module"]]
    for idx in range(1, 7):
        sheet_name = f"IV{idx}"
        irrad = 840.0 + idx * 25.0
        temp_c = 40.0 + idx * 1.5
        sim = simulate_iv_for_correction(
            placa, irradiance_w_m2=irrad, cell_temperature_c=temp_c, point_count=120
        )
        curve_rows: list[list[object]] = [["Volts", "Amps", "Watts"]]
        watts_list: list[float] = []
        for v_val, i_val in zip(sim.voltage_v, sim.current_a, strict=True):
            w_val = float(v_val * i_val)
            watts_list.append(w_val)
            curve_rows.append([float(v_val), float(i_val), w_val])
        sheets.append((sheet_name, curve_rows))
        mpp_idx = max(range(len(watts_list)), key=watts_list.__getitem__)
        info_rows.append(
            [
                sheet_name,
                "No",
                f"2024-08-11 11:{idx:02d}:00",
                watts_list[mpp_idx],
                float(sim.current_a[0]),
                float(sim.voltage_v[-1]),
                float(sim.current_a[mpp_idx]),
                float(sim.voltage_v[mpp_idx]),
                0.75,
                irrad,
                temp_c - 1.0,
                temp_c + 1.0,
                module_identity,
            ]
        )
    sheets.append(("Info", info_rows))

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
            row_xml: list[str] = []
            for r_idx, row in enumerate(rows, start=1):
                cells: list[str] = []
                for c_idx, value in enumerate(row):
                    if value is None:
                        continue
                    ref = f"{chr(ord('A') + c_idx)}{r_idx}"
                    if isinstance(value, (int, float)):
                        cells.append(f'<c r="{ref}" t="n"><v>{value}</v></c>')
                    else:
                        s_idx = _intern(str(value))
                        cells.append(f'<c r="{ref}" t="s"><v>{s_idx}</v></c>')
                row_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
            zf.writestr(
                f"xl/{target}",
                (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                    f"<sheetData>{''.join(row_xml)}</sheetData></worksheet>"
                ).encode(),
            )

        ss_rid = f"rId{len(sheets) + 1}"
        rels_xml.append(
            f'<Relationship Id="{ss_rid}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
        )
        overrides_xml.append(
            '<Override PartName="/xl/sharedStrings.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sharedStrings+xml"/>'
        )
        si_items = "".join(f"<si><t>{escape(t)}</t></si>" for t in shared_strings)
        zf.writestr(
            "xl/sharedStrings.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                f'count="{len(shared_strings)}" uniqueCount="{len(shared_strings)}">'
                f"{si_items}</sst>"
            ).encode(),
        )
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
                b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
                b'2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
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


def test_flask_inprocess_layout_has_no_runtime_fixtures_and_fails_without_weather(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real Flask test_client proves no runtime weather fixture and failure without climate."""
    _block_sockets(monkeypatch)
    app = create_app()
    client = app.server.test_client()

    index_resp = client.get("/")
    assert index_resp.status_code == 200
    layout_resp = client.get("/_dash-layout")
    assert layout_resp.status_code == 200
    layout_json = json.loads(layout_resp.get_data(as_text=True))

    for store_id in ("weather-data-store", "measurement-book-store", "s4-series-store"):
        comp = _find_component_in_layout(layout_json, store_id)
        assert comp is not None
        assert comp["props"]["data"] is None

    preset_modules = adapter.build_preset_module_view().modules
    res = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): None,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "PE",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )
    resp_map = res["response"]
    alert_text = _collect_text(resp_map["pipeline-status-alert"]["children"])
    assert "MISSING_WEATHER_INPUT" in alert_text
    fig = resp_map["pipeline-iv-graph"]["figure"]
    assert fig["data"] == []


def test_flask_inprocess_prueba_temixco_faiman_tmy_e2e_numeric_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real Flask callbacks run Prueba(Temixco)/Faiman with injected TMY CSV and verify numerics."""
    _block_sockets(monkeypatch)
    app = create_app()
    client = app.server.test_client()

    tmy_b64 = base64.b64encode(TMY_RAW_CSV.read_bytes()).decode("ascii")
    upload_res = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-upload", "contents"): f"data:text/csv;base64,{tmy_b64}",
            ("weather-clear-btn", "n_clicks"): 0,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
        },
        state_overrides={
            ("weather-upload", "filename"): "tmy.csv",
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-upload.contents"],
    )
    weather_store = upload_res["response"]["weather-data-store"]["data"]
    assert weather_store is not None
    assert weather_store["row_count"] == 8760
    assert weather_store["mode_compatible"] is True

    preset_modules = adapter.build_preset_module_view().modules
    run_res = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): weather_store,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("poa-tilt", "value"): 18.84045,
            ("poa-azimuth", "value"): 180.0,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("sandia-mounting", "value"): 1,
            ("noct-temp", "value"): 43.0,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "PE",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )
    resp_map = run_res["response"]
    assert "Ejecución completada" in _collect_text(resp_map["pipeline-status-alert"]["children"])

    # Verify S6 I-V curves (5 curves x 100 numeric points).
    iv_fig = resp_map["pipeline-iv-graph"]["figure"]
    assert len(iv_fig["data"]) == 5
    for trace in iv_fig["data"]:
        assert len(trace["x"]) == 100
        assert len(trace["y"]) == 100
        assert np.isfinite(np.asarray(trace["x"], dtype=np.float64)).all()
        assert np.isfinite(np.asarray(trace["y"], dtype=np.float64)).all()

    # Verify S6 PE table matches s6/PE_table.csv numerically.
    s6_tables = _extract_datatables_by_id(resp_map["s6-tables-container"]["children"])
    pe_rows = s6_tables["s6-iv-table-primary"]["data"]
    pe_ref = pd.read_csv(S6_PE_TABLE_CSV)
    assert [row["Condiciones"] for row in pe_rows] == list(pe_ref["Condiciones"])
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
            np.asarray([row[col] for row in pe_rows], dtype=np.float64),
            pe_ref[col].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=0.0,
        )

    # Verify S5 resume_IV and resume_df tables match fixtures numerically.
    s5_tables = _extract_datatables_by_id(resp_map["s5-results-container"]["children"])
    resume_rows = s5_tables["s5-resume-primary-table"]["data"]
    resume_ref = pd.read_csv(S5_RESUME_IV_CSV)
    assert [row["Condiciones"] for row in resume_rows] == list(resume_ref["Condiciones"])
    for col, (rtol, atol) in _S5_RESUME_IV_LEGACY_TOLS.items():
        np.testing.assert_allclose(
            np.asarray([row[col] for row in resume_rows], dtype=np.float64),
            resume_ref[col].to_numpy(dtype=np.float64),
            rtol=rtol,
            atol=atol,
        )
    extrema_rows = s5_tables["s5-extrema-primary-table"]["data"]
    extrema_ref = pd.read_csv(S5_RESUME_DF_CSV)
    assert [row["Parametros Electricos"] for row in extrema_rows] == list(
        extrema_ref["Parametros Electricos"]
    )

    # Verify S4/S8 store and real S8 callback charts.
    s4_store = resp_map["s4-series-store"]["data"]
    assert s4_store["row_count"] == 8760
    assert s4_store["combination_key"] == "F"
    s8_years = resp_map["s8-year-dropdown"]["value"]
    s8_col = resp_map["s8-column-dropdown"]["value"]
    s8_vi_yr = resp_map["s8-vi-year-dropdown"]["value"]
    assert s8_col == ["Pmax_F"]

    s8_res = _post_callback(
        client,
        app,
        "s8-cluster-graph",
        input_overrides={
            ("s4-series-store", "data"): s4_store,
            ("s8-year-dropdown", "value"): s8_years,
            ("s8-column-dropdown", "value"): s8_col,
            ("s8-month-slider", "value"): [1, 12],
            ("s8-vi-year-dropdown", "value"): s8_vi_yr,
        },
        changed_prop_ids=["s4-series-store.data"],
    )
    s8_map = s8_res["response"]
    assert len(s8_map["s8-cluster-graph"]["figure"]["data"]) == 1
    assert len(s8_map["s8-histogram-graph"]["figure"]["data"]) == 2
    assert len(s8_map["s8-volt-corr-1"]["figure"]["data"]) == 5


def test_flask_inprocess_manual_cec_sy_ve_ci_module_iv_and_s7(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real Flask callbacks cover Manual, CEC, SY, Pos_e, Sandia/NOCT, VE, CI, module_iv, S7."""
    _block_sockets(monkeypatch)
    app = create_app()
    client = app.server.test_client()

    # Upload 24-row SY climate slice via real weather-upload callback.
    sy_lines = TMY_RAW_CSV.read_text(encoding="utf-8").splitlines()[:25]
    sy_b64 = base64.b64encode("\n".join(sy_lines).encode("utf-8")).decode("ascii")
    sy_upload = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-upload", "contents"): f"data:text/csv;base64,{sy_b64}",
            ("weather-clear-btn", "n_clicks"): 0,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
        },
        state_overrides={("weather-upload", "filename"): "sy24.csv"},
        changed_prop_ids=["weather-upload.contents"],
    )
    sy_store = sy_upload["response"]["weather-data-store"]["data"]
    assert sy_store["row_count"] == 24

    # 1) Manual 570 W + SY + Pos_e + Sandia/NOCT + VE.
    manual_view = adapter.build_manual_module_view(
        {
            "p_max_w": 570.0,
            "v_mp_v": 42.3,
            "i_mp_a": 13.48,
            "v_oc_v": 50.8,
            "i_sc_a": 14.25,
            "alpha_sc_percent_per_c": 0.045,
            "beta_voc_percent_per_c": -0.26,
            "gamma_pmp_percent_per_c": -0.34,
            "cells_in_series": 144,
            "temp_ref_c": 25.0,
            "cell_type": "monoSi",
            "noct_c": 45.0,
        }
    )
    assert manual_view.modules[0]["Pmax"] == 570.0

    ve_res = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_MANUAL,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): manual_view.modules,
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
            ("poa-mode-radio", "value"): adapter.POA_MODE_EXPLICIT,
            ("poa-tilt", "value"): 25.0,
            ("poa-azimuth", "value"): 180.0,
            ("thermal-models-checklist", "value"): [2, 3],
            ("sandia-mounting", "value"): 1,
            ("noct-temp", "value"): 43.0,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "VE",
            ("ve-gamma-input", "value"): -0.36,
            ("ve-grid-table", "data"): [{"irradiancia": 1000.0, "temperatura": 25.0}],
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )
    ve_map = ve_res["response"]
    assert "Ejecución completada" in _collect_text(ve_map["pipeline-status-alert"]["children"])
    assert len(ve_map["pipeline-iv-graph"]["figure"]["data"]) == 1
    ve_tables = _extract_datatables_by_id(ve_map["s6-tables-container"]["children"])
    assert len(ve_tables["s6-iv-table-primary"]["data"]) == 1
    assert "photocurrent" in ve_tables["s6-iv-table-primary"]["data"][0]

    # 2) module_iv -> declared SimulationUnavailable without synthetic curves.
    mod_iv_res = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_MANUAL,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): manual_view.modules,
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "module_iv",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )
    mod_iv_map = mod_iv_res["response"]
    assert "SimulationUnavailable" in _collect_text(mod_iv_map["pipeline-status-alert"]["children"])
    assert mod_iv_map["pipeline-iv-graph"]["figure"]["data"] == []

    # 3) Upload in-memory .xlsx workbook and run Preset + CI + S7 (M2 + Simu_Med + Bootstrap).
    xlsx_b64 = base64.b64encode(_make_xlsx_bytes(module_identity="MOD-TEMIXCO-250")).decode("ascii")
    book_res = _post_callback(
        client,
        app,
        "measurement-book-store",
        input_overrides={
            ("book-upload", "contents"): (
                "data:application/vnd.openxmlformats-officedocument."
                f"spreadsheetml.sheet;base64,{xlsx_b64}"
            ),
            ("book-clear-btn", "n_clicks"): 0,
        },
        state_overrides={("book-upload", "filename"): "curves.xlsx"},
        changed_prop_ids=["book-upload.contents"],
    )
    book_store = book_res["response"]["measurement-book-store"]["data"]
    assert book_store is not None
    assert book_store["curve_count"] == 6

    preset_modules = adapter.build_preset_module_view().modules
    ci_s7_res = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "CI",
            ("ci-irradiance", "value"): 890.0,
            ("ci-temperature", "value"): 43.0,
            ("ci-plate-identity", "value"): "MOD-TEMIXCO-250",
            ("ci-correction-check", "value"): [],
            ("ci-user-confirm-check", "value"): [],
            ("measurement-book-store", "data"): book_store,
            ("s7-enabled-check", "value"): [1],
            ("s7-module-slot", "value"): 1,
            ("s7-method-radio", "value"): "M2",
            ("s7-measurement-mode", "value"): "Completos",
            ("s7-analysis-action", "value"): "Simu_Med",
            ("s7-table-selection", "value"): "Med_i/Sim_u",
            ("s7-representative-check", "value"): [1],
            ("s7-plate-identity", "value"): "MOD-TEMIXCO-250",
            ("s7-require-identity-check", "value"): [1],
            ("s7-user-confirm-check", "value"): [],
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )
    ci_s7_map = ci_s7_res["response"]
    assert "Ejecución completada" in _collect_text(ci_s7_map["pipeline-status-alert"]["children"])
    assert len(ci_s7_map["pipeline-iv-graph"]["figure"]["data"]) == 7  # 1 sim + 6 measured
    s7_tables = _extract_datatables_by_id(ci_s7_map["s7-results-container"]["children"])
    assert "s7-primary-table" in s7_tables
    assert "s7-selected-table" in s7_tables
    assert "s7-bootstrap-measured-comp" in s7_tables

    # 4) Each slot in the two-module CEC PE run must match its single-module run.
    cec_rows, _ = adapter.search_cec_catalog(model_numbers=["6MN6A270", "PL-SUNP-SPR-215"])
    first, second = adapter.build_cec_modules_view([r.model_dump() for r in cec_rows]).modules

    def run_cec(
        modules: list[dict[str, float | int | str]],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        response = _post_callback(
            client,
            app,
            "pipeline-status-alert",
            input_overrides={("run-pipeline-btn", "n_clicks"): 1},
            state_overrides={
                ("module-mode-tabs", "value"): adapter.MODE_CEC,
                ("site-latitude", "value"): 18.84045,
                ("site-longitude", "value"): -99.23625,
                ("active-c06-store", "data"): modules,
                ("weather-data-store", "data"): sy_store,
                ("weather-mode-radio", "value"): "sy",
                ("sy-interval-dropdown", "value"): 60,
                ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
                ("thermal-models-checklist", "value"): [1],
                ("faiman-u0", "value"): 25.0,
                ("faiman-u1", "value"): 6.84,
                ("s5-months-slider", "value"): [1, 12],
                ("iv-method-radio", "value"): "PE",
            },
            changed_prop_ids=["run-pipeline-btn.n_clicks"],
        )["response"]
        assert "Ejecución completada" in _collect_text(
            response["pipeline-status-alert"]["children"]
        )
        tables = _extract_datatables_by_id(response["s5-results-container"]["children"])
        tables.update(_extract_datatables_by_id(response["s6-tables-container"]["children"]))
        charts = _post_callback(
            client,
            app,
            "s8-cluster-graph",
            input_overrides={
                ("s4-series-store", "data"): response["s4-series-store"]["data"],
                ("s8-year-dropdown", "value"): response["s8-year-dropdown"]["value"],
                ("s8-column-dropdown", "value"): response["s8-column-dropdown"]["value"],
                ("s8-month-slider", "value"): [1, 12],
                ("s8-vi-year-dropdown", "value"): response["s8-vi-year-dropdown"]["value"],
            },
            changed_prop_ids=["s4-series-store.data"],
        )["response"]
        return tables, charts

    first_tables, first_charts = run_cec([first])
    second_tables, second_charts = run_cec([second])
    pair_tables, pair_charts = run_cec([first, second])
    for table_id in ("s5-extrema-{}-table", "s5-resume-{}-table", "s6-iv-table-{}"):
        primary_id, secondary_id = table_id.format("primary"), table_id.format("secondary")
        first_rows = first_tables[primary_id]["data"]
        second_rows = second_tables[primary_id]["data"]
        assert first_rows and second_rows and first_rows != second_rows, primary_id
        assert pair_tables[primary_id]["data"] == first_rows
        assert pair_tables[secondary_id]["data"] == second_rows

    first_traces = first_charts["s8-volt-corr-1"]["figure"]["data"]
    second_traces = second_charts["s8-volt-corr-1"]["figure"]["data"]
    assert len(first_traces) == len(second_traces) == 5
    assert first_traces[0]["y"] != second_traces[0]["y"]
    assert pair_charts["s8-volt-corr-1"]["figure"]["data"] == first_traces
    assert pair_charts["s8-volt-corr-2"]["figure"]["data"] == second_traces


def _run_preset_faiman_pe_and_s8(
    client: Any,
    app: Any,
    *,
    weather_store: dict[str, Any],
    weather_mode: str,
    sy_interval: str | int,
    expected_rows: int,
    expected_years: list[int] | None = None,
) -> dict[str, Any]:
    """Execute real Flask pipeline + S8 callbacks and verify non-empty finite numeric outputs."""
    preset_modules = adapter.build_preset_module_view().modules
    pipe_res = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): weather_store,
            ("weather-mode-radio", "value"): weather_mode,
            ("sy-interval-dropdown", "value"): sy_interval,
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "PE",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )
    resp_map = pipe_res["response"]
    assert "Ejecución completada" in _collect_text(resp_map["pipeline-status-alert"]["children"])

    iv_fig = resp_map["pipeline-iv-graph"]["figure"]
    assert len(iv_fig["data"]) == 5
    for trace in iv_fig["data"]:
        assert len(trace["x"]) == 100
        assert len(trace["y"]) == 100
        assert np.isfinite(np.asarray(trace["x"], dtype=np.float64)).all()
        assert np.isfinite(np.asarray(trace["y"], dtype=np.float64)).all()

    s6_tables = _extract_datatables_by_id(resp_map["s6-tables-container"]["children"])
    pe_rows = s6_tables["s6-iv-table-primary"]["data"]
    assert len(pe_rows) == 5
    for col in (
        "ISC (Error %)",
        "VOC (Error %)",
        "IM (Error %)",
        "VM (Error %)",
        "POT (Error %)",
        "Irradiancia",
        "T_cell",
    ):
        vals = np.asarray([row[col] for row in pe_rows], dtype=np.float64)
        assert np.isfinite(vals).all()

    s5_tables = _extract_datatables_by_id(resp_map["s5-results-container"]["children"])
    resume_rows = s5_tables["s5-resume-primary-table"]["data"]
    extrema_rows = s5_tables["s5-extrema-primary-table"]["data"]
    assert len(resume_rows) == 5
    assert len(extrema_rows) == 10
    for col in ("Geff", "Tcell", "Voc", "Isc", "Potencia", "Vm", "Im"):
        assert np.isfinite(np.asarray([row[col] for row in resume_rows], dtype=np.float64)).all()
    for col in ("Valores", "Temperaturas[C°]", "Irradiancia_Efectiva"):
        assert np.isfinite(np.asarray([row[col] for row in extrema_rows], dtype=np.float64)).all()

    s4_store = resp_map["s4-series-store"]["data"]
    assert s4_store is not None
    assert s4_store["row_count"] == expected_rows
    assert s4_store["combination_key"] == "F"
    if expected_years is not None:
        assert s4_store["years"] == expected_years
    pmax_series = np.asarray(s4_store["primary_columns_data"]["Pmax_F"], dtype=np.float64)
    assert pmax_series.size == expected_rows
    assert np.isfinite(pmax_series).all()
    assert float(pmax_series.max()) > 0.0

    s8_res = _post_callback(
        client,
        app,
        "s8-cluster-graph",
        input_overrides={
            ("s4-series-store", "data"): s4_store,
            ("s8-year-dropdown", "value"): resp_map["s8-year-dropdown"]["value"],
            ("s8-column-dropdown", "value"): resp_map["s8-column-dropdown"]["value"],
            ("s8-month-slider", "value"): [1, 12],
            ("s8-vi-year-dropdown", "value"): resp_map["s8-vi-year-dropdown"]["value"],
        },
        changed_prop_ids=["s4-series-store.data"],
    )
    s8_map = s8_res["response"]
    expected_trace_counts = {
        "s8-cluster-graph": 1,
        "s8-histogram-graph": 2,
        "s8-volt-corr-1": 5,
    }
    for graph_id, exp_count in expected_trace_counts.items():
        traces = s8_map[graph_id]["figure"]["data"]
        assert len(traces) == exp_count
        assert len(traces[0]["x"]) > 0
        if graph_id == "s8-histogram-graph":
            assert traces[0]["type"] == "histogram"
            assert traces[1]["type"] == "box"
            assert np.isfinite(np.asarray(traces[0]["x"], dtype=np.float64)).all()
        else:
            assert len(traces[0]["y"]) > 0
            y_vals = np.asarray(traces[0]["y"], dtype=np.float64)
            assert np.isfinite(y_vals).any()

    return {
        "iv_traces": iv_fig["data"],
        "pe_rows": pe_rows,
        "resume_rows": resume_rows,
        "extrema_rows": extrema_rows,
        "s4_store": s4_store,
        "s8_map": s8_map,
    }


def _assert_pipeline_outputs_parity(
    actual: dict[str, Any],
    expected: dict[str, Any],
) -> None:
    """Compare NSRDB vs CSV pipeline runs using current docs/tolerancias.md limits."""
    # S6 PE table: docs/tolerancias.md §S6 IV_R (atol=0.0, rtol=0.0).
    assert [r["Condiciones"] for r in actual["pe_rows"]] == [
        r["Condiciones"] for r in expected["pe_rows"]
    ]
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
            np.asarray([r[col] for r in actual["pe_rows"]], dtype=np.float64),
            np.asarray([r[col] for r in expected["pe_rows"]], dtype=np.float64),
            rtol=0.0,
            atol=0.0,
        )

    # S5 resume_IV: docs/tolerancias.md §S5 (Geff/Isc/Im rtol=1e-13, Tcell 1e-12, Voc/Pot/Vm 7e-11).
    assert [r["Condiciones"] for r in actual["resume_rows"]] == [
        r["Condiciones"] for r in expected["resume_rows"]
    ]
    for col, (rtol, atol) in _S5_RESUME_IV_LEGACY_TOLS.items():
        np.testing.assert_allclose(
            np.asarray([r[col] for r in actual["resume_rows"]], dtype=np.float64),
            np.asarray([r[col] for r in expected["resume_rows"]], dtype=np.float64),
            rtol=rtol,
            atol=atol,
        )

    # S5 resume_df: docs/tolerancias.md §S5 (atol=0.0, rtol=0.0).
    for str_col in ("Parametros Electricos", "Valor_Operacional", "Fechas"):
        assert [r[str_col] for r in actual["extrema_rows"]] == [
            r[str_col] for r in expected["extrema_rows"]
        ]
    for num_col in ("Valores", "Temperaturas[C°]", "Irradiancia_Efectiva"):
        np.testing.assert_allclose(
            np.asarray([r[num_col] for r in actual["extrema_rows"]], dtype=np.float64),
            np.asarray([r[num_col] for r in expected["extrema_rows"]], dtype=np.float64),
            rtol=0.0,
            atol=0.0,
        )

    # S6 I-V curves: docs/tolerancias.md §S6 IV_R (voltage atol=1e-8, current atol=1e-9, rtol=1e-9).
    for act_trace, exp_trace in zip(actual["iv_traces"], expected["iv_traces"], strict=True):
        np.testing.assert_allclose(
            np.asarray(act_trace["x"], dtype=np.float64),
            np.asarray(exp_trace["x"], dtype=np.float64),
            rtol=1e-9,
            atol=1e-8,
        )
        np.testing.assert_allclose(
            np.asarray(act_trace["y"], dtype=np.float64),
            np.asarray(exp_trace["y"], dtype=np.float64),
            rtol=1e-9,
            atol=1e-9,
        )

    # S4 Pmax_F: docs/tolerancias.md §S4 PE_ (rtol=1e-9, atol=0.0).
    np.testing.assert_allclose(
        np.asarray(actual["s4_store"]["primary_columns_data"]["Pmax_F"], dtype=np.float64),
        np.asarray(expected["s4_store"]["primary_columns_data"]["Pmax_F"], dtype=np.float64),
        rtol=1e-9,
        atol=0.0,
    )

    # S8 charts numeric parity against same-input CSV run.
    for graph_id in ("s8-cluster-graph", "s8-histogram-graph", "s8-volt-corr-1"):
        act_traces = actual["s8_map"][graph_id]["figure"]["data"]
        exp_traces = expected["s8_map"][graph_id]["figure"]["data"]
        assert len(act_traces) == len(exp_traces)
        for act_t, exp_t in zip(act_traces, exp_traces, strict=True):
            if graph_id == "s8-histogram-graph" or act_t.get("type") == "box":
                np.testing.assert_allclose(
                    np.asarray(act_t["x"], dtype=np.float64),
                    np.asarray(exp_t["x"], dtype=np.float64),
                    rtol=1e-9,
                    atol=0.0,
                )
            elif graph_id == "s8-cluster-graph":
                assert act_t["x"] == exp_t["x"]
                np.testing.assert_allclose(
                    np.asarray(act_t["y"], dtype=np.float64),
                    np.asarray(exp_t["y"], dtype=np.float64),
                    rtol=1e-9,
                    atol=0.0,
                    equal_nan=True,
                )
            else:
                np.testing.assert_allclose(
                    np.asarray(act_t["x"], dtype=np.float64),
                    np.asarray(exp_t["x"], dtype=np.float64),
                    rtol=1e-9,
                    atol=0.0,
                )
                np.testing.assert_allclose(
                    np.asarray(act_t["y"], dtype=np.float64),
                    np.asarray(exp_t["y"], dtype=np.float64),
                    rtol=1e-9,
                    atol=0.0,
                )


def test_flask_inprocess_nsrdb_download_success_and_error_without_sockets_or_leaked_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real Flask test_client tests NSRDB TMY/SY full runs vs CSV & refs + sanitized errors.

    Note: Offline equivalence using mocked NSRDB HTTP transport verifies the local callback
    chain and numeric parity against CSV/references; it is NOT a live test against
    developer.nlr.gov.
    """
    import requests
    from pvlib.iotools import psm4 as pvlib_psm4

    _block_sockets(monkeypatch)
    app = create_app()
    client = app.server.test_client()

    # Verify NREL is primary in rendered layout and weather-data-store starts None.
    layout_json = json.loads(client.get("/_dash-layout").get_data(as_text=True))
    src_radio = _find_component_in_layout(layout_json, "weather-source-radio")
    assert src_radio is not None
    assert src_radio["props"]["value"] == adapter.WEATHER_SOURCE_NSRDB

    # 1) Missing credentials error path via real Flask callback.
    monkeypatch.delenv("NREL_API_KEY", raising=False)
    monkeypatch.delenv("NREL_API_EMAIL", raising=False)
    missing_res = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-nsrdb-btn", "n_clicks"): 1,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
            ("sy-years-dropdown", "value"): [],
        },
        state_overrides={
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-nsrdb-btn.n_clicks"],
    )
    missing_map = missing_res["response"]
    assert missing_map["weather-data-store"]["data"] is None
    assert "NREL_API_KEY" in _collect_text(missing_map["weather-validation-alert"]["children"])

    # 2) Mocked pvlib HTTP transport only (offline equivalence is NOT a live NSRDB test).
    secret_key = "FLASK_SECRET_KEY_ABC"
    secret_email = "flask-secret@example.org"
    monkeypatch.setenv("NREL_API_KEY", secret_key)
    monkeypatch.setenv("NREL_API_EMAIL", secret_email)

    tmy_df = pd.read_csv(TMY_RAW_CSV)
    meta_hdr = (
        "Source,Location ID,City,State,Country,Latitude,Longitude,"
        "Time Zone,Elevation,Local Time Zone,Version"
    )
    meta_val = "NSRDB,777001,Temixco,Morelos,Mexico,18.84045,-99.23625,-6,1250,-6,4.0.0"
    cols_hdr = (
        "Year,Month,Day,Hour,Minute,Temperature,Dew Point,DHI,DNI,GHI,"
        "Surface Albedo,Pressure,Wind Direction,Wind Speed"
    )
    tmy_buf = io.StringIO()
    tmy_buf.write(meta_hdr + "\n" + meta_val + "\n" + cols_hdr + "\n")
    for row in tmy_df.itertuples(index=False):
        tmy_buf.write(
            f"{row.Year},{row.Month},{row.Day},{row.Hour},{row.Minute},"
            f"{row.temp_air},{row.temp_dew},{row.dhi},{row.dni},{row.ghi},"
            f"{row.albedo},{row.pressure},{row.wind_direction},{row.wind_speed}\n"
        )
    tmy_bytes = tmy_buf.getvalue().encode("utf-8")

    sy_idx = pd.date_range("2020-02-28 00:00:00", periods=48, freq="30min")
    sy_buf = io.StringIO()
    sy_buf.write(meta_hdr + "\n" + meta_val + "\n" + cols_hdr + "\n")
    sy_csv_buf = io.StringIO()
    sy_csv_buf.write(
        "Time,Year,Month,Day,Hour,Minute,temp_air,temp_dew,dhi,dni,ghi,"
        "albedo,pressure,wind_direction,wind_speed\n"
    )
    for ts in sy_idx:
        sy_buf.write(
            f"{ts.year},{ts.month},{ts.day},{ts.hour},{ts.minute},"
            "23.0,9.0,110.0,630.0,570.0,0.16,880.0,180.0,1.6\n"
        )
        sy_csv_buf.write(
            f"{ts.isoformat()}-06:00,{ts.year},{ts.month},{ts.day},{ts.hour},{ts.minute},"
            "23.0,9.0,110.0,630.0,570.0,0.16,880.0,180.0,1.6\n"
        )
    sy_bytes = sy_buf.getvalue().encode("utf-8")
    sy_csv_bytes = sy_csv_buf.getvalue().encode("utf-8")

    class _FakeResp:
        def __init__(self, content: bytes, url: str) -> None:
            self.status_code = 200
            self.ok = True
            self.content = content
            self.url = url

    def _fake_requests_get(url: str, *, params: dict[str, Any], timeout: float) -> _FakeResp:
        assert url.startswith("https://developer.nlr.gov/api/nsrdb/v2/solar/")
        if "tmy" in url:
            return _FakeResp(tmy_bytes, f"{url}?api_key={secret_key}&email={secret_email}")
        return _FakeResp(sy_bytes, f"{url}?api_key={secret_key}&email={secret_email}")

    monkeypatch.setattr(pvlib_psm4.requests, "get", _fake_requests_get)

    # 2a) TMY: descarga -> weather-data-store -> callback ejecutar -> resultados no vacíos.
    tmy_res = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-nsrdb-btn", "n_clicks"): 1,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
            ("sy-years-dropdown", "value"): [],
        },
        state_overrides={
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-nsrdb-btn.n_clicks"],
    )
    tmy_map = tmy_res["response"]
    tmy_store = tmy_map["weather-data-store"]["data"]
    assert tmy_store is not None
    assert tmy_store["source"] == "nsrdb"
    assert tmy_store["row_count"] == 8760
    assert tmy_store["mode_compatible"] is True
    assert "Clima NREL/NSRDB" in _collect_text(tmy_map["weather-validation-alert"]["children"])
    assert "weather-preview-table" in _extract_datatables_by_id(
        tmy_map["weather-preview-container"]["children"]
    )

    tmy_nsrdb_out = _run_preset_faiman_pe_and_s8(
        client,
        app,
        weather_store=tmy_store,
        weather_mode="tmy",
        sy_interval="auto",
        expected_rows=8760,
    )

    # Compare TMY NSRDB run against same-input/same-options CSV run.
    tmy_csv_b64 = base64.b64encode(TMY_RAW_CSV.read_bytes()).decode("ascii")
    tmy_csv_upload = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-upload", "contents"): f"data:text/csv;base64,{tmy_csv_b64}",
            ("weather-clear-btn", "n_clicks"): 0,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
        },
        state_overrides={
            ("weather-upload", "filename"): "tmy.csv",
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-upload.contents"],
    )
    tmy_csv_store = tmy_csv_upload["response"]["weather-data-store"]["data"]
    assert tmy_csv_store is not None and tmy_csv_store["source"] == "csv"
    tmy_csv_out = _run_preset_faiman_pe_and_s8(
        client,
        app,
        weather_store=tmy_csv_store,
        weather_mode="tmy",
        sy_interval="auto",
        expected_rows=8760,
    )
    _assert_pipeline_outputs_parity(tmy_nsrdb_out, tmy_csv_out)

    # Compare TMY NSRDB run against existing legacy references under docs/tolerancias.md.
    pe_ref = pd.read_csv(S6_PE_TABLE_CSV)
    assert [row["Condiciones"] for row in tmy_nsrdb_out["pe_rows"]] == list(pe_ref["Condiciones"])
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
            np.asarray([row[col] for row in tmy_nsrdb_out["pe_rows"]], dtype=np.float64),
            pe_ref[col].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=0.0,
        )

    resume_ref = pd.read_csv(S5_RESUME_IV_CSV)
    assert [row["Condiciones"] for row in tmy_nsrdb_out["resume_rows"]] == list(
        resume_ref["Condiciones"]
    )
    for col, (rtol, atol) in _S5_RESUME_IV_LEGACY_TOLS.items():
        np.testing.assert_allclose(
            np.asarray([row[col] for row in tmy_nsrdb_out["resume_rows"]], dtype=np.float64),
            resume_ref[col].to_numpy(dtype=np.float64),
            rtol=rtol,
            atol=atol,
        )

    extrema_ref = pd.read_csv(S5_RESUME_DF_CSV)
    for str_col in ("Parametros Electricos", "Valor_Operacional"):
        assert [row[str_col] for row in tmy_nsrdb_out["extrema_rows"]] == list(extrema_ref[str_col])
    assert [pd.Timestamp(row["Fechas"]) for row in tmy_nsrdb_out["extrema_rows"]] == [
        pd.Timestamp(ts) for ts in extrema_ref["Fechas"]
    ]
    for num_col in ("Valores", "Temperaturas[C°]", "Irradiancia_Efectiva"):
        np.testing.assert_allclose(
            np.asarray([row[num_col] for row in tmy_nsrdb_out["extrema_rows"]], dtype=np.float64),
            extrema_ref[num_col].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=0.0,
        )

    # 2b) SY 30-min: descarga -> weather-data-store -> callback ejecutar -> resultados vs CSV.
    sy_res = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-nsrdb-btn", "n_clicks"): 2,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 30,
            ("sy-years-dropdown", "value"): [2020],
        },
        state_overrides={
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-nsrdb-btn.n_clicks"],
    )
    sy_map = sy_res["response"]
    sy_store = sy_map["weather-data-store"]["data"]
    assert sy_store is not None
    assert sy_store["source"] == "nsrdb"
    assert sy_store["row_count"] == 48
    assert sy_store["sy_interval_minutes"] == 30
    assert sy_store["years"] == [2020]
    assert sy_store["mode_compatible"] is True
    assert "Clima NREL/NSRDB" in _collect_text(sy_map["weather-validation-alert"]["children"])
    assert "weather-preview-table" in _extract_datatables_by_id(
        sy_map["weather-preview-container"]["children"]
    )

    sy_nsrdb_out = _run_preset_faiman_pe_and_s8(
        client,
        app,
        weather_store=sy_store,
        weather_mode="sy",
        sy_interval=30,
        expected_rows=48,
        expected_years=[2020],
    )

    sy_csv_b64 = base64.b64encode(sy_csv_bytes).decode("ascii")
    sy_csv_upload = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-upload", "contents"): f"data:text/csv;base64,{sy_csv_b64}",
            ("weather-clear-btn", "n_clicks"): 0,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 30,
        },
        state_overrides={
            ("weather-upload", "filename"): "sy30.csv",
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-upload.contents"],
    )
    sy_csv_store = sy_csv_upload["response"]["weather-data-store"]["data"]
    assert sy_csv_store is not None and sy_csv_store["source"] == "csv"
    sy_csv_out = _run_preset_faiman_pe_and_s8(
        client,
        app,
        weather_store=sy_csv_store,
        weather_mode="sy",
        sy_interval=30,
        expected_rows=48,
        expected_years=[2020],
    )
    _assert_pipeline_outputs_parity(sy_nsrdb_out, sy_csv_out)

    # 3) HTTP error path must sanitize secrets and query URLs from Flask JSON response.
    def _failing_requests_get(url: str, *, params: dict[str, Any], timeout: float) -> Any:
        raise requests.ConnectionError(
            f"Failed GET {url}?api_key={secret_key}&email={secret_email}"
        )

    monkeypatch.setattr(pvlib_psm4.requests, "get", _failing_requests_get)
    err_res = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-nsrdb-btn", "n_clicks"): 3,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
            ("sy-years-dropdown", "value"): [],
        },
        state_overrides={
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-nsrdb-btn.n_clicks"],
    )
    err_raw = json.dumps(err_res)
    assert err_res["response"]["weather-data-store"]["data"] is None
    assert secret_key not in err_raw
    assert secret_email not in err_raw
    assert "?api_key=" not in err_raw
    assert "Error al descargar" in _collect_text(
        err_res["response"]["weather-validation-alert"]["children"]
    )


def test_flask_inprocess_sy_two_years_s5_year_dropdown_and_tmy_regression(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real Dash/Flask test for Year-Time-IV (s5-year-dropdown) on 2-year SY + TMY regression."""
    _block_sockets(monkeypatch)
    app = create_app()
    client = app.server.test_client()

    # 1) Build continuous 48-hour 2-year SY CSV (2020-12-31 vs 2021-01-01) with distinct climates.
    idx = pd.date_range("2020-12-31 00:00:00-06:00", periods=48, freq="60min")
    csv_buf = io.StringIO()
    csv_buf.write(
        "Time,Year,Month,Day,Hour,Minute,temp_air,temp_dew,dhi,dni,ghi,"
        "albedo,pressure,wind_direction,wind_speed\n"
    )
    for ts in idx:
        is_day = 8 <= ts.hour <= 16
        if ts.year == 2021:
            temp_air = 33.0
            ghi, dni, dhi = (860.0, 920.0, 140.0) if is_day else (0.0, 0.0, 0.0)
        else:
            temp_air = 17.0
            ghi, dni, dhi = (390.0, 420.0, 80.0) if is_day else (0.0, 0.0, 0.0)
        csv_buf.write(
            f"{ts.isoformat()},{ts.year},{ts.month},{ts.day},{ts.hour},{ts.minute},"
            f"{temp_air},8.0,{dhi},{dni},{ghi},0.18,880.0,180.0,1.5\n"
        )
    sy_b64 = base64.b64encode(csv_buf.getvalue().encode("utf-8")).decode("ascii")

    sy_upload = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-upload", "contents"): f"data:text/csv;base64,{sy_b64}",
            ("weather-clear-btn", "n_clicks"): 0,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
        },
        state_overrides={
            ("weather-upload", "filename"): "sy_2020_2021.csv",
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-upload.contents"],
    )
    sy_store = sy_upload["response"]["weather-data-store"]["data"]
    assert sy_store is not None
    assert sy_store["row_count"] == 48
    assert sy_store["years"] == [2020, 2021]

    # 2) Verify real s5-year-dropdown callback populates both SY years and disables on TMY.
    dd_sy = _post_callback(
        client,
        app,
        "s5-year-dropdown",
        input_overrides={
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "sy",
        },
        state_overrides={("s5-year-dropdown", "value"): None},
        changed_prop_ids=["weather-data-store.data"],
    )["response"]["s5-year-dropdown"]
    assert dd_sy["disabled"] is False
    assert dd_sy["value"] is None
    assert dd_sy["options"] == [
        {"label": "Año 2020 [Registros: 24]", "value": 2020},
        {"label": "Año 2021 [Registros: 24]", "value": 2021},
    ]

    dd_tmy_mode = _post_callback(
        client,
        app,
        "s5-year-dropdown",
        input_overrides={
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "tmy",
        },
        state_overrides={("s5-year-dropdown", "value"): 2021},
        changed_prop_ids=["weather-mode-radio.value"],
    )["response"]["s5-year-dropdown"]
    assert dd_tmy_mode["disabled"] is True
    assert dd_tmy_mode["value"] is None
    assert dd_tmy_mode["options"] == []

    # 3) Run real execute_pipeline for None (default), 2020, and 2021.
    preset_modules = adapter.build_preset_module_view().modules

    def _run_sy_for_year(selected_year: int | None) -> dict[str, Any]:
        res = _post_callback(
            client,
            app,
            "pipeline-status-alert",
            input_overrides={("run-pipeline-btn", "n_clicks"): 1},
            state_overrides={
                ("module-mode-tabs", "value"): adapter.MODE_PRESET,
                ("site-latitude", "value"): 18.84045,
                ("site-longitude", "value"): -99.23625,
                ("active-c06-store", "data"): preset_modules,
                ("weather-data-store", "data"): sy_store,
                ("weather-mode-radio", "value"): "sy",
                ("sy-interval-dropdown", "value"): 60,
                ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
                ("thermal-models-checklist", "value"): [1],
                ("faiman-u0", "value"): 25.0,
                ("faiman-u1", "value"): 6.84,
                ("s5-months-slider", "value"): [1, 12],
                ("iv-method-radio", "value"): "PE",
                ("s5-year-dropdown", "value"): selected_year,
            },
            changed_prop_ids=["run-pipeline-btn.n_clicks"],
        )
        return res["response"]

    out_default = _run_sy_for_year(None)
    out_2020 = _run_sy_for_year(2020)
    out_2021 = _run_sy_for_year(2021)

    for out in (out_default, out_2020, out_2021):
        assert "Ejecución completada" in _collect_text(out["pipeline-status-alert"]["children"])
        assert out["s4-series-store"]["data"]["years"] == [2020, 2021]
        assert out["s4-series-store"]["data"]["row_count"] == 48

    # S4 annual series must stay unaltered across Year-Time-IV selections.
    assert (
        out_2020["s4-series-store"]["data"]["primary_columns_data"]["Pmax_F"]
        == out_default["s4-series-store"]["data"]["primary_columns_data"]["Pmax_F"]
    )
    assert (
        out_2021["s4-series-store"]["data"]["primary_columns_data"]["Pmax_F"]
        == out_default["s4-series-store"]["data"]["primary_columns_data"]["Pmax_F"]
    )

    # S5 extrema and resume_IV must reflect only the chosen SY year.
    s5_2020 = _extract_datatables_by_id(out_2020["s5-results-container"]["children"])
    s5_2021 = _extract_datatables_by_id(out_2021["s5-results-container"]["children"])
    s5_def = _extract_datatables_by_id(out_default["s5-results-container"]["children"])
    assert {
        pd.Timestamp(r["Fechas"]).year for r in s5_2020["s5-extrema-primary-table"]["data"]
    } == {2020}
    assert {
        pd.Timestamp(r["Fechas"]).year for r in s5_2021["s5-extrema-primary-table"]["data"]
    } == {2021}
    assert {pd.Timestamp(r["Fechas"]).year for r in s5_def["s5-extrema-primary-table"]["data"]} == {
        2020,
        2021,
    }
    assert max(r["Potencia"] for r in s5_2021["s5-resume-primary-table"]["data"]) > max(
        r["Potencia"] for r in s5_2020["s5-resume-primary-table"]["data"]
    )

    # S6 PE table & curves must reflect the chosen SY year.
    s6_2020 = _extract_datatables_by_id(out_2020["s6-tables-container"]["children"])
    s6_2021 = _extract_datatables_by_id(out_2021["s6-tables-container"]["children"])
    assert max(r["Irradiancia"] for r in s6_2021["s6-iv-table-primary"]["data"]) > max(
        r["Irradiancia"] for r in s6_2020["s6-iv-table-primary"]["data"]
    )
    assert not np.allclose(
        np.asarray(out_2020["pipeline-iv-graph"]["figure"]["data"][0]["y"], dtype=np.float64),
        np.asarray(out_2021["pipeline-iv-graph"]["figure"]["data"][0]["y"], dtype=np.float64),
    )

    # S8 still plots the full multi-year S4 series (18 non-zero daytime hours across 2 days).
    s8_res = _post_callback(
        client,
        app,
        "s8-cluster-graph",
        input_overrides={
            ("s4-series-store", "data"): out_2020["s4-series-store"]["data"],
            ("s8-year-dropdown", "value"): [2020, 2021],
            ("s8-column-dropdown", "value"): "Pmax_F",
            ("s8-month-slider", "value"): [1, 12],
            ("s8-vi-year-dropdown", "value"): 2020,
        },
        changed_prop_ids=["s4-series-store.data"],
    )["response"]
    assert len(s8_res["s8-cluster-graph"]["figure"]["data"][0]["x"]) == 18
    assert len(s8_res["s8-volt-corr-1"]["figure"]["data"][0]["x"]) == 9

    # 4) TMY regression: s5-year-dropdown stays disabled and outputs match legacy fixtures.
    tmy_b64 = base64.b64encode(TMY_RAW_CSV.read_bytes()).decode("ascii")
    tmy_store = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-upload", "contents"): f"data:text/csv;base64,{tmy_b64}",
            ("weather-clear-btn", "n_clicks"): 0,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
        },
        state_overrides={
            ("weather-upload", "filename"): "tmy.csv",
            ("weather-data-store", "data"): None,
        },
        changed_prop_ids=["weather-upload.contents"],
    )["response"]["weather-data-store"]["data"]
    dd_tmy = _post_callback(
        client,
        app,
        "s5-year-dropdown",
        input_overrides={
            ("weather-data-store", "data"): tmy_store,
            ("weather-mode-radio", "value"): "tmy",
        },
        state_overrides={("s5-year-dropdown", "value"): 2021},
        changed_prop_ids=["weather-data-store.data"],
    )["response"]["s5-year-dropdown"]
    assert (dd_tmy["options"], dd_tmy["value"], dd_tmy["disabled"]) == ([], None, True)

    tmy_out = _run_preset_faiman_pe_and_s8(
        client,
        app,
        weather_store=tmy_store,
        weather_mode="tmy",
        sy_interval="auto",
        expected_rows=8760,
    )
    pe_ref = pd.read_csv(S6_PE_TABLE_CSV)
    np.testing.assert_allclose(
        np.asarray([r["POT (Error %)"] for r in tmy_out["pe_rows"]], dtype=np.float64),
        pe_ref["POT (Error %)"].to_numpy(dtype=np.float64),
        rtol=0.0,
        atol=0.0,
    )
    resume_ref = pd.read_csv(S5_RESUME_IV_CSV)
    pot_rtol, pot_atol = _S5_RESUME_IV_LEGACY_TOLS["Potencia"]
    np.testing.assert_allclose(
        np.asarray([r["Potencia"] for r in tmy_out["resume_rows"]], dtype=np.float64),
        resume_ref["Potencia"].to_numpy(dtype=np.float64),
        rtol=pot_rtol,
        atol=pot_atol,
    )


def test_flask_inprocess_s6_two_module_ve_ci_and_mono_tmy_regression(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real Dash/Flask test for S6 M2 VE/CI inputs, CI missing M2 error, and regressions."""
    _block_sockets(monkeypatch)
    app = create_app()
    client = app.server.test_client()

    # Check initial layout exposes new S6 M2 store & hidden panels.
    layout_json = json.loads(client.get("/_dash-layout").get_data(as_text=True))
    m2_store_comp = _find_component_in_layout(layout_json, "ci-second-book-store")
    ve_m2_panel = _find_component_in_layout(layout_json, "ve-second-module-panel")
    ci_m2_panel = _find_component_in_layout(layout_json, "ci-second-module-panel")
    ci_m2_dd = _find_component_in_layout(layout_json, "ci-second-curve-dropdown")
    assert m2_store_comp is not None and m2_store_comp["props"]["data"] is None
    assert ve_m2_panel is not None and ve_m2_panel["props"]["style"] == {"display": "none"}
    assert ci_m2_panel is not None and ci_m2_panel["props"]["style"] == {"display": "none"}
    assert ci_m2_dd is not None and ci_m2_dd["props"]["disabled"] is True

    # Upload 24-hour SY slice and full TMY CSV via real weather-upload callback.
    sy_lines = TMY_RAW_CSV.read_text(encoding="utf-8").splitlines()[:25]
    sy_b64 = base64.b64encode("\n".join(sy_lines).encode("utf-8")).decode("ascii")
    sy_store = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-upload", "contents"): f"data:text/csv;base64,{sy_b64}",
            ("weather-clear-btn", "n_clicks"): 0,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
        },
        state_overrides={("weather-upload", "filename"): "sy24.csv"},
        changed_prop_ids=["weather-upload.contents"],
    )["response"]["weather-data-store"]["data"]
    assert sy_store is not None

    tmy_b64 = base64.b64encode(TMY_RAW_CSV.read_bytes()).decode("ascii")
    tmy_store = _post_callback(
        client,
        app,
        "weather-data-store",
        input_overrides={
            ("weather-upload", "contents"): f"data:text/csv;base64,{tmy_b64}",
            ("weather-clear-btn", "n_clicks"): 0,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
        },
        state_overrides={("weather-upload", "filename"): "tmy.csv"},
        changed_prop_ids=["weather-upload.contents"],
    )["response"]["weather-data-store"]["data"]
    assert tmy_store is not None

    cec_rows, _ = adapter.search_cec_catalog(limit=2)
    cec_view = adapter.build_cec_modules_view([r.model_dump() for r in cec_rows])
    assert cec_view.ok is True and len(cec_view.modules) == 2

    # Verify panel visibility callback in Flask for 2-module VE and CI.
    vis_ve = _post_callback(
        client,
        app,
        "ve-second-module-panel",
        input_overrides={
            ("iv-method-radio", "value"): "VE",
            ("active-c06-store", "data"): cec_view.modules,
        },
        changed_prop_ids=["iv-method-radio.value"],
    )["response"]
    assert vis_ve["ve-second-module-panel"]["style"] == {"display": "block"}
    assert vis_ve["ci-second-module-panel"]["style"] == {"display": "none"}

    vis_ci = _post_callback(
        client,
        app,
        "ve-second-module-panel",
        input_overrides={
            ("iv-method-radio", "value"): "CI",
            ("active-c06-store", "data"): cec_view.modules,
        },
        changed_prop_ids=["iv-method-radio.value"],
    )["response"]
    assert vis_ci["ve-second-module-panel"]["style"] == {"display": "none"}
    assert vis_ci["ci-second-module-panel"]["style"] == {"display": "block"}

    # a) 2-module VE with two distinct M2 gammas (-0.25 vs -0.55): M1 intact, M2 changes.
    def _run_two_mod_ve(gamma2: float) -> dict[str, Any]:
        res = _post_callback(
            client,
            app,
            "pipeline-status-alert",
            input_overrides={("run-pipeline-btn", "n_clicks"): 1},
            state_overrides={
                ("module-mode-tabs", "value"): adapter.MODE_CEC,
                ("site-latitude", "value"): 18.84045,
                ("site-longitude", "value"): -99.23625,
                ("active-c06-store", "data"): cec_view.modules,
                ("weather-data-store", "data"): sy_store,
                ("weather-mode-radio", "value"): "sy",
                ("sy-interval-dropdown", "value"): 60,
                ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
                ("thermal-models-checklist", "value"): [1],
                ("faiman-u0", "value"): 25.0,
                ("faiman-u1", "value"): 6.84,
                ("s5-months-slider", "value"): [1, 12],
                ("iv-method-radio", "value"): "VE",
                ("ve-gamma-input", "value"): -0.36,
                ("ve-grid-table", "data"): [{"irradiancia": 1000.0, "temperatura": 45.0}],
                ("ve-second-gamma-input", "value"): gamma2,
            },
            changed_prop_ids=["run-pipeline-btn.n_clicks"],
        )
        return dict(res["response"])

    ve_run_a = _run_two_mod_ve(-0.25)
    ve_run_b = _run_two_mod_ve(-0.55)
    assert "Ejecución completada" in _collect_text(ve_run_a["pipeline-status-alert"]["children"])
    assert "Ejecución completada" in _collect_text(ve_run_b["pipeline-status-alert"]["children"])
    ve_tables_a = _extract_datatables_by_id(ve_run_a["s6-tables-container"]["children"])
    ve_tables_b = _extract_datatables_by_id(ve_run_b["s6-tables-container"]["children"])
    assert ve_tables_a["s6-iv-table-primary"]["data"] == ve_tables_b["s6-iv-table-primary"]["data"]
    assert (
        ve_tables_a["s6-iv-table-secondary"]["data"] != ve_tables_b["s6-iv-table-secondary"]["data"]
    )
    ve_traces_a = ve_run_a["pipeline-iv-graph"]["figure"]["data"]
    ve_traces_b = ve_run_b["pipeline-iv-graph"]["figure"]["data"]
    assert len(ve_traces_a) == 2 and len(ve_traces_b) == 2
    assert ve_traces_a[0]["y"] == ve_traces_b[0]["y"]
    assert not np.allclose(
        np.asarray(ve_traces_a[1]["y"], dtype=np.float64),
        np.asarray(ve_traces_b[1]["y"], dtype=np.float64),
    )

    # b) 2-module CI with two distinct M2 curve entries (two sheets & two .xlsx files).
    placa1 = adapter._c06_to_pipeline_module("cec", cec_view.modules[0])
    placa2 = adapter._c06_to_pipeline_module("cec", cec_view.modules[1])
    book1_b64 = base64.b64encode(
        _make_xlsx_bytes(module_identity="CEC-M1", target_placa=placa1)
    ).decode("ascii")
    book2_b64 = base64.b64encode(
        _make_xlsx_bytes(module_identity="CEC-M2", target_placa=placa2)
    ).decode("ascii")

    book1_store = _post_callback(
        client,
        app,
        "measurement-book-store",
        input_overrides={
            ("book-upload", "contents"): (
                "data:application/vnd.openxmlformats-officedocument."
                f"spreadsheetml.sheet;base64,{book1_b64}"
            ),
            ("book-clear-btn", "n_clicks"): 0,
        },
        state_overrides={("book-upload", "filename"): "m1.xlsx"},
        changed_prop_ids=["book-upload.contents"],
    )["response"]["measurement-book-store"]["data"]

    book2_res = _post_callback(
        client,
        app,
        "ci-second-book-store",
        input_overrides={
            ("ci-second-book-upload", "contents"): (
                "data:application/vnd.openxmlformats-officedocument."
                f"spreadsheetml.sheet;base64,{book2_b64}"
            ),
            ("ci-second-book-clear-btn", "n_clicks"): 0,
        },
        state_overrides={("ci-second-book-upload", "filename"): "m2.xlsx"},
        changed_prop_ids=["ci-second-book-upload.contents"],
    )["response"]
    book2_store = book2_res["ci-second-book-store"]["data"]
    assert book2_store is not None
    assert book2_res["ci-second-curve-dropdown"]["disabled"] is False
    assert book2_res["ci-second-curve-dropdown"]["value"] == "IV1"
    assert len(book2_res["ci-second-curve-dropdown"]["options"]) == 6

    def _run_two_mod_ci(
        second_book: dict[str, Any] | None, second_sheet: str | None
    ) -> dict[str, Any]:
        res = _post_callback(
            client,
            app,
            "pipeline-status-alert",
            input_overrides={("run-pipeline-btn", "n_clicks"): 1},
            state_overrides={
                ("module-mode-tabs", "value"): adapter.MODE_CEC,
                ("site-latitude", "value"): 18.84045,
                ("site-longitude", "value"): -99.23625,
                ("active-c06-store", "data"): cec_view.modules,
                ("weather-data-store", "data"): sy_store,
                ("weather-mode-radio", "value"): "sy",
                ("sy-interval-dropdown", "value"): 60,
                ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
                ("thermal-models-checklist", "value"): [1],
                ("faiman-u0", "value"): 25.0,
                ("faiman-u1", "value"): 6.84,
                ("s5-months-slider", "value"): [1, 12],
                ("iv-method-radio", "value"): "CI",
                ("ci-irradiance", "value"): 890.0,
                ("ci-temperature", "value"): 43.0,
                ("ci-plate-identity", "value"): "CEC-M1",
                ("ci-correction-check", "value"): [],
                ("ci-user-confirm-check", "value"): [],
                ("measurement-book-store", "data"): book1_store,
                ("ci-second-book-store", "data"): second_book,
                ("ci-second-curve-dropdown", "value"): second_sheet,
            },
            changed_prop_ids=["run-pipeline-btn.n_clicks"],
        )
        return dict(res["response"])

    ci_iv1 = _run_two_mod_ci(book2_store, "IV1")
    ci_iv5 = _run_two_mod_ci(book2_store, "IV5")
    for ci_resp in (ci_iv1, ci_iv5):
        assert "Ejecución completada" in _collect_text(ci_resp["pipeline-status-alert"]["children"])

    ci_tables_1 = _extract_datatables_by_id(ci_iv1["s6-tables-container"]["children"])
    ci_tables_5 = _extract_datatables_by_id(ci_iv5["s6-tables-container"]["children"])
    assert ci_tables_1["s6-iv-table-primary"]["data"] == ci_tables_5["s6-iv-table-primary"]["data"]
    assert (
        ci_tables_1["s6-iv-table-secondary"]["data"] != ci_tables_5["s6-iv-table-secondary"]["data"]
    )

    def _trace_by_prefix(resp: dict[str, Any], prefix: str) -> dict[str, Any]:
        for trace in resp["pipeline-iv-graph"]["figure"]["data"]:
            if str(trace.get("name", "")).startswith(prefix):
                return dict(trace)
        raise AssertionError(f"Trace starting with {prefix!r} not found")

    assert (
        _trace_by_prefix(ci_iv1, "Simulada ·")["y"] == _trace_by_prefix(ci_iv5, "Simulada ·")["y"]
    )
    assert _trace_by_prefix(ci_iv1, "Medida ·")["y"] == _trace_by_prefix(ci_iv5, "Medida ·")["y"]
    assert not np.allclose(
        np.asarray(_trace_by_prefix(ci_iv1, "M2 Medida ·")["y"], dtype=np.float64),
        np.asarray(_trace_by_prefix(ci_iv5, "M2 Medida ·")["y"], dtype=np.float64),
    )

    # Also test switching to a second .xlsx book (generated from placa1 scale) changes M2 Medida.
    book2_alt_b64 = base64.b64encode(
        _make_xlsx_bytes(module_identity="CEC-M2-ALT", target_placa=placa1)
    ).decode("ascii")
    book2_alt_store = _post_callback(
        client,
        app,
        "ci-second-book-store",
        input_overrides={
            ("ci-second-book-upload", "contents"): (
                "data:application/vnd.openxmlformats-officedocument."
                f"spreadsheetml.sheet;base64,{book2_alt_b64}"
            ),
            ("ci-second-book-clear-btn", "n_clicks"): 0,
        },
        state_overrides={("ci-second-book-upload", "filename"): "m2_alt.xlsx"},
        changed_prop_ids=["ci-second-book-upload.contents"],
    )["response"]["ci-second-book-store"]["data"]
    ci_alt = _run_two_mod_ci(book2_alt_store, "IV1")
    ci_tables_alt = _extract_datatables_by_id(ci_alt["s6-tables-container"]["children"])
    assert (
        ci_tables_1["s6-iv-table-secondary"]["data"]
        != ci_tables_alt["s6-iv-table-secondary"]["data"]
    )

    # c) 2-module CI without 2nd curve -> explicit IVValidationError + danger alert + empty figure.
    ci_missing = _run_two_mod_ci(None, None)
    missing_alert = ci_missing["pipeline-status-alert"]["children"]
    assert missing_alert["props"]["color"] == "danger"
    assert "IVValidationError" in _collect_text(missing_alert)
    assert ci_missing["pipeline-iv-graph"]["figure"]["data"] == []

    # d) Mono-module & TMY regressions WITH residual M2 control state + B-10 / 501 unavailable.
    preset_modules = adapter.build_preset_module_view().modules
    preset_book_b64 = base64.b64encode(_make_xlsx_bytes(module_identity="MOD-TEMIXCO-250")).decode(
        "ascii"
    )
    preset_book_store = _post_callback(
        client,
        app,
        "measurement-book-store",
        input_overrides={
            ("book-upload", "contents"): (
                "data:application/vnd.openxmlformats-officedocument."
                f"spreadsheetml.sheet;base64,{preset_book_b64}"
            ),
            ("book-clear-btn", "n_clicks"): 0,
        },
        state_overrides={("book-upload", "filename"): "preset.xlsx"},
        changed_prop_ids=["book-upload.contents"],
    )["response"]["measurement-book-store"]["data"]

    # Mono-module VE with residual M2 gamma & book store -> succeeds cleanly.
    mono_ve = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "VE",
            ("ve-gamma-input", "value"): -0.36,
            ("ve-grid-table", "data"): [{"irradiancia": 1000.0, "temperatura": 25.0}],
            ("ve-second-gamma-input", "value"): -0.55,
            ("ci-second-book-store", "data"): book2_store,
            ("ci-second-curve-dropdown", "value"): "IV2",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )["response"]
    assert "Ejecución completada" in _collect_text(mono_ve["pipeline-status-alert"]["children"])
    assert "s6-iv-table-secondary" not in _extract_datatables_by_id(
        mono_ve["s6-tables-container"]["children"]
    )

    # Mono-module CI with residual M2 state -> succeeds cleanly.
    mono_ci = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "CI",
            ("ci-irradiance", "value"): 890.0,
            ("ci-temperature", "value"): 43.0,
            ("ci-plate-identity", "value"): "MOD-TEMIXCO-250",
            ("ci-correction-check", "value"): [],
            ("ci-user-confirm-check", "value"): [],
            ("measurement-book-store", "data"): preset_book_store,
            ("ve-second-gamma-input", "value"): -0.55,
            ("ci-second-book-store", "data"): book2_store,
            ("ci-second-curve-dropdown", "value"): "IV2",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )["response"]
    assert "Ejecución completada" in _collect_text(mono_ci["pipeline-status-alert"]["children"])
    assert "s6-iv-table-secondary" not in _extract_datatables_by_id(
        mono_ci["s6-tables-container"]["children"]
    )

    # Mono-module PE/TMY with residual M2 state -> matches legacy fixture.
    mono_tmy_pe = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): tmy_store,
            ("weather-mode-radio", "value"): "tmy",
            ("sy-interval-dropdown", "value"): "auto",
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "PE",
            ("ve-second-gamma-input", "value"): -0.55,
            ("ci-second-book-store", "data"): book2_store,
            ("ci-second-curve-dropdown", "value"): "IV2",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )["response"]
    pe_rows = _extract_datatables_by_id(mono_tmy_pe["s6-tables-container"]["children"])[
        "s6-iv-table-primary"
    ]["data"]
    pe_ref = pd.read_csv(S6_PE_TABLE_CSV)
    np.testing.assert_allclose(
        np.asarray([r["POT (Error %)"] for r in pe_rows], dtype=np.float64),
        pe_ref["POT (Error %)"].to_numpy(dtype=np.float64),
        rtol=0.0,
        atol=0.0,
    )

    # B-10 (ci_correction_enabled=True) and module_iv (501) remain unavailable.
    b10_res = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "CI",
            ("ci-irradiance", "value"): 890.0,
            ("ci-temperature", "value"): 43.0,
            ("ci-plate-identity", "value"): "MOD-TEMIXCO-250",
            ("ci-correction-check", "value"): [1],
            ("measurement-book-store", "data"): preset_book_store,
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )["response"]
    assert "IVCorrectionUnavailableError" in _collect_text(
        b10_res["pipeline-status-alert"]["children"]
    )
    assert b10_res["pipeline-status-alert"]["children"]["props"]["color"] == "warning"

    mod_iv_res = _post_callback(
        client,
        app,
        "pipeline-status-alert",
        input_overrides={("run-pipeline-btn", "n_clicks"): 1},
        state_overrides={
            ("module-mode-tabs", "value"): adapter.MODE_PRESET,
            ("site-latitude", "value"): 18.84045,
            ("site-longitude", "value"): -99.23625,
            ("active-c06-store", "data"): preset_modules,
            ("weather-data-store", "data"): sy_store,
            ("weather-mode-radio", "value"): "sy",
            ("sy-interval-dropdown", "value"): 60,
            ("poa-mode-radio", "value"): adapter.POA_MODE_AUTO,
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "module_iv",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )["response"]
    assert "SimulationUnavailable" in _collect_text(mod_iv_res["pipeline-status-alert"]["children"])
    assert mod_iv_res["pipeline-status-alert"]["children"]["props"]["color"] == "warning"
