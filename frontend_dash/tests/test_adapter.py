"""Exhaustive offline unit and contract tests for ``frontend_dash.adapter``."""

from __future__ import annotations

import ast
import base64
import csv
import importlib
import io
import json
import socket
import sys
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import pytest

import frontend_dash
from frontend_dash import adapter
from sunergy import application, plate
from sunergy.contracts import PLACA_LEGACY_KEYS
from sunergy.measurements import INFO_LEGACY_COLUMNS

REPO_ROOT = Path(__file__).resolve().parents[2]
S0_TEMIXCO_FIXTURE = REPO_ROOT / "tests/fixtures/legacy/s0/s0_placa_temixco.json"
CEC_META_FIXTURE = REPO_ROOT / "tests/fixtures/legacy/cec/meta.json"
CEC_CATALOG_FIXTURE = REPO_ROOT / "tests/fixtures/legacy/cec/catalog.csv"
TMY_RAW_FIXTURE = REPO_ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"


def _block_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Network socket access is forbidden in offline frontend_dash tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)


def _valid_manual_input(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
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
    payload.update(overrides)
    return payload


def test_adapter_imports_without_dash_or_plotly(monkeypatch: pytest.MonkeyPatch) -> None:
    """frontend_dash.adapter must be importable when Dash/Plotly packages are unavailable."""
    for blocked in ("dash", "plotly", "dash_bootstrap_components", "dash_leaflet"):
        monkeypatch.setitem(sys.modules, blocked, None)

    reloaded_pkg = importlib.reload(frontend_dash)
    reloaded_adapter = importlib.reload(adapter)

    assert hasattr(reloaded_pkg, "create_app")
    assert callable(reloaded_pkg.create_app)
    assert reloaded_adapter.MODE_PRESET == "preset"
    assert reloaded_adapter.MODE_MANUAL == "manual"
    assert reloaded_adapter.MODE_CEC == "cec"


def test_build_preset_module_view_matches_temixco_fixture_and_raw() -> None:
    """Preset mode must return exact 14 C-06 keys matching fixture and PRUEBA_TEMIXCO_RAW."""
    fixture = json.loads(S0_TEMIXCO_FIXTURE.read_text(encoding="utf-8"))
    fields = fixture["fields"]

    view = adapter.build_preset_module_view()
    assert view.ok is True
    assert view.mode == "preset"
    assert view.error is None
    assert len(view.modules) == 1

    c06 = view.modules[0]
    assert tuple(c06.keys()) == PLACA_LEGACY_KEYS
    assert len(c06) == 14

    raw = plate.PRUEBA_TEMIXCO_RAW
    for key in PLACA_LEGACY_KEYS:
        if key == "cells_in_series":
            assert c06[key] == int(raw[key])
            assert isinstance(c06[key], int)
        else:
            assert c06[key] == raw[key]

    assert c06["Pmax"] == float(fields["Pmax"]["value"])
    assert c06["Vmax60"] == float(fields["Vmax"]["value"])
    assert c06["Imax"] == float(fields["Imax"]["value"])
    assert c06["Voc"] == float(fields["Voc"]["value"])
    assert c06["Isc"] == float(fields["Isc"]["value"])
    assert c06["alpha"] == float(fields["alpha_percent_per_c"]["value"])
    assert c06["beta"] == float(fields["beta_percent_per_c"]["value"])
    assert c06["deltha"] == float(fields["gamma_percent_per_c"]["value"])
    assert c06["cells_in_series"] == int(fields["cells_in_series"]["value"])
    assert c06["temp_ref"] == float(fields["temp_ref_c"]["value"])
    assert c06["cell_type"] == fields["cell_type"]["value"]

    assert view.faiman_defaults == {
        "u0_w_m2_k": float(fields["U_0"]["value"]),
        "u1_w_m2_k_per_m_s": float(fields["U_1"]["value"]),
    }
    assert view.faiman_defaults == {"u0_w_m2_k": 25.0, "u1_w_m2_k_per_m_s": 6.84}
    assert view.noct_c == float(fields["noct_c"]["value"]) == 43.0


@pytest.mark.parametrize("p_max_w", [570.0, 400.0])
def test_build_manual_module_view_persists_entered_values_without_250w_override(
    p_max_w: float,
) -> None:
    """Manual mode must preserve entered Pmax (570 W, 400 W) and never fall back to 250 W."""
    raw = _valid_manual_input(p_max_w=p_max_w, noct_c=None)
    view = adapter.build_manual_module_view(raw)

    assert view.ok is True
    assert view.mode == "manual"
    assert view.error is None
    assert view.noct_c is None
    assert len(view.modules) == 1

    c06 = view.modules[0]
    assert tuple(c06.keys()) == PLACA_LEGACY_KEYS
    assert c06["Pmax"] == p_max_w
    assert c06["Pmax"] != 250.0
    assert c06["Vmax60"] == 42.3
    assert c06["Imax"] == 13.48
    assert c06["Voc"] == 50.8
    assert c06["Isc"] == 14.25
    assert c06["alpha"] == 0.045
    assert c06["beta"] == -0.26
    assert c06["deltha"] == -0.34
    assert c06["cells_in_series"] == 144
    assert c06["temp_ref"] == 25.0
    assert c06["cell_type"] == "monoSi"


@pytest.mark.parametrize(
    "bad_input",
    [
        {},
        _valid_manual_input(p_max_w=None),
        _valid_manual_input(cell_type=None),
        _valid_manual_input(v_mp_v=50.8, v_oc_v=50.8),
        _valid_manual_input(v_mp_v=55.0, v_oc_v=50.8),
        _valid_manual_input(i_mp_a=14.25, i_sc_a=14.25),
        _valid_manual_input(i_mp_a=15.0, i_sc_a=14.25),
    ],
)
def test_build_manual_module_view_rejects_missing_or_unordered_points(
    bad_input: dict[str, Any],
) -> None:
    """Manual mode must return ok=False explicitly on missing fields or Vmp>=Voc / Imp>=Isc."""
    view = adapter.build_manual_module_view(bad_input)
    assert view.ok is False
    assert view.mode == "manual"
    assert view.modules == []
    assert view.error is not None and len(view.error) > 0


def test_cec_catalog_bundle_and_search_offline_sha256_and_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CEC catalog loads offline with SHA-256 verification and exact row/rejection counts."""
    _block_sockets(monkeypatch)
    saved_cache = dict(adapter._CEC_BUNDLE_CACHE)
    adapter._CEC_BUNDLE_CACHE.clear()
    try:
        load_result, options = adapter.get_cec_catalog_bundle(root=REPO_ROOT)
    finally:
        adapter._CEC_BUNDLE_CACHE.clear()
        adapter._CEC_BUNDLE_CACHE.update(saved_cache)

    meta = json.loads(CEC_META_FIXTURE.read_text(encoding="utf-8"))
    assert options.catalog_sha256 == meta["sha256"]
    assert options.total_valid_rows == 20335
    assert options.rejected_rows == 203
    assert options.thin_film_rejected_count == 166
    assert len(load_result.rows) == 20335
    assert len(load_result.rejections) == 203
    assert load_result.thin_film_rejected_count == 166
    assert "Thin Film" not in options.manufacturers
    assert len(options.manufacturers) > 0
    assert len(options.models) > 0
    assert len(options.p_max_values) > 0

    first_row = load_result.rows[0]
    by_mfg, total_mfg = adapter.search_cec_catalog(
        manufacturers=[first_row.manufacturer],
        limit=50,
        root=REPO_ROOT,
    )
    assert total_mfg >= 1
    assert 1 <= len(by_mfg) <= 50
    assert all(row.manufacturer == first_row.manufacturer for row in by_mfg)

    by_exact, total_exact = adapter.search_cec_catalog(
        manufacturers=[first_row.manufacturer],
        model_numbers=[first_row.model_number],
        p_max_w=[first_row.nameplate_pmax_w],
        limit=100,
        root=REPO_ROOT,
    )
    assert total_exact >= 1
    assert any(
        row.manufacturer == first_row.manufacturer
        and row.model_number == first_row.model_number
        and row.nameplate_pmax_w == first_row.nameplate_pmax_w
        for row in by_exact
    )

    limited, total_all = adapter.search_cec_catalog(limit=15, root=REPO_ROOT)
    assert total_all == 20335
    assert len(limited) == 15

    with pytest.raises(ValueError, match="non-negative"):
        adapter.search_cec_catalog(limit=-1, root=REPO_ROOT)


def test_cec_catalog_rejects_tampered_sha256(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Modified CEC catalog snapshot must fail SHA-256 verification offline."""
    _block_sockets(monkeypatch)
    cec_dir = tmp_path / "tests/fixtures/legacy/cec"
    cec_dir.mkdir(parents=True)
    meta = json.loads(CEC_META_FIXTURE.read_text(encoding="utf-8"))
    meta["sha256"] = "0" * 64
    (cec_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (cec_dir / "catalog.csv").write_text(
        "Manufacturer,Model Number\nTest,M1\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Source snapshot hash mismatch"):
        adapter.get_cec_catalog_bundle(root=tmp_path)


def test_build_cec_modules_view_one_two_and_invalid_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CEC plate builder accepts 1 or 2 modules, maps Average NOCT -> temp_ref, rejects 0/3."""
    _block_sockets(monkeypatch)
    rows, _ = adapter.search_cec_catalog(limit=10, root=REPO_ROOT)
    non_25_rows = [r for r in rows if r.average_noct_c != 25.0]
    assert len(non_25_rows) >= 2
    row_dicts = [r.model_dump() for r in non_25_rows[:3]]

    one = adapter.build_cec_modules_view(row_dicts[:1])
    assert one.ok is True
    assert one.mode == "cec"
    assert len(one.modules) == 1
    assert tuple(one.modules[0].keys()) == PLACA_LEGACY_KEYS
    assert one.modules[0]["temp_ref"] == non_25_rows[0].average_noct_c
    assert one.modules[0]["Pmax"] == non_25_rows[0].nameplate_pmax_w

    two = adapter.build_cec_modules_view(row_dicts[:2])
    assert two.ok is True
    assert len(two.modules) == 2
    assert two.modules[0]["temp_ref"] == non_25_rows[0].average_noct_c
    assert two.modules[1]["temp_ref"] == non_25_rows[1].average_noct_c

    zero = adapter.build_cec_modules_view([])
    assert zero.ok is False
    assert zero.modules == []
    assert zero.error is not None and "1 or 2" in zero.error

    three = adapter.build_cec_modules_view(row_dicts[:3])
    assert three.ok is False
    assert three.modules == []
    assert three.error is not None and "1 or 2" in three.error


def test_cec_pipeline_modules_keep_distinct_catalog_rows_in_selection_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _block_sockets(monkeypatch)
    manufacturer = "Ablytek"
    selected_models = ("6MN6A275", "6MN6A270")
    rows, total = adapter.search_cec_catalog(
        manufacturers=[manufacturer], model_numbers=selected_models, root=REPO_ROOT
    )
    assert total == 2
    rows_by_model = {row.model_number: row for row in rows}
    selected_rows = [rows_by_model[model].model_dump() for model in selected_models]

    view = adapter.build_cec_modules_view(selected_rows)

    assert view.ok, view.error
    assert [(item["manufacturer"], item["model_number"]) for item in view.metadata] == [
        (manufacturer, model) for model in selected_models
    ]
    request = adapter.PipelineExecutionRequest(
        mode=view.mode, latitude_deg=0.0, longitude_deg=0.0, modules=view.modules
    )
    modules = adapter._build_application_request(request).options.modules

    assert len(modules) == 2
    first, second = modules
    assert isinstance(first, adapter.Placa)
    assert isinstance(second, adapter.Placa)
    assert (first.p_max_w, first.v_oc_v) == (275.0, 38.97)
    assert (second.p_max_w, second.v_oc_v) == (270.0, 38.63)


def test_backend_status_and_pipeline_missing_inputs_without_synthetic_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Status reflects F3-001 availability; missing weather or missing fn fail explicitly."""
    _block_sockets(monkeypatch)
    health_resp = application.health()
    caps_resp = application.capabilities()
    status = adapter.get_backend_status()

    assert status.health_status == health_resp.status == "ok"
    assert status.version == health_resp.version
    assert status.module_iv == caps_resp.module_iv
    assert status.legacy_reproduction == caps_resp.legacy_reproduction
    assert status.compatibility_models == list(caps_resp.compatibility_models)
    assert status.f3_001_available is True

    preset = adapter.build_preset_module_view()
    request_no_weather = adapter.PipelineExecutionRequest(
        mode="preset",
        latitude_deg=18.84045,
        longitude_deg=-99.23625,
        modules=preset.modules,
    )
    missing_weather_result = adapter.run_end_to_end_pipeline(request_no_weather)
    assert missing_weather_result.available is True
    assert missing_weather_result.status == "error"
    assert missing_weather_result.error_code == "MISSING_WEATHER_INPUT"
    assert missing_weather_result.payload is None
    assert missing_weather_result.plates_c06 == preset.modules

    # When run_pipeline is absent, adapter must report explicit F3_001_UNAVAILABLE.
    monkeypatch.setattr(application, "run_pipeline", None, raising=False)
    unavail_status = adapter.get_backend_status()
    assert unavail_status.f3_001_available is False
    assert "F3_001_UNAVAILABLE" in unavail_status.f3_001_reason

    unavail_result = adapter.run_end_to_end_pipeline(request_no_weather)
    assert unavail_result.available is False
    assert unavail_result.status == "unavailable"
    assert unavail_result.error_code == "F3_001_UNAVAILABLE"
    assert unavail_result.payload is None
    assert unavail_result.plates_c06 == preset.modules


def test_run_end_to_end_pipeline_connects_real_contract_with_tmy_fixture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End-to-end adapter execution runs real F3-001 pipeline offline with TMY fixture."""
    _block_sockets(monkeypatch)
    int_cols = {"Year", "Month", "Day", "Hour", "Minute"}
    tmy_rows: list[dict[str, Any]] = []
    with TMY_RAW_FIXTURE.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            tmy_rows.append(
                {
                    key: (val if key == "Time" else (int(val) if key in int_cols else float(val)))
                    for key, val in row.items()
                }
            )

    preset = adapter.build_preset_module_view()
    request = adapter.PipelineExecutionRequest(
        mode="preset",
        latitude_deg=18.84045,
        longitude_deg=-99.23625,
        modules=preset.modules,
        weather=tmy_rows,
        iv_method="PE",
    )
    result = adapter.run_end_to_end_pipeline(request)
    assert result.available is True
    assert result.status == "ok"
    assert result.error_code is None
    assert result.payload is not None
    assert result.payload["executed_stages"] == ["S0", "S1", "S2", "S3", "S4", "S5", "S6"]
    assert result.payload["iv_method"] == "PE"
    assert result.payload["s7_executed"] is False
    assert len(result.payload["curves"]) == 5
    assert all(len(c["voltage_v"]) == 100 for c in result.payload["curves"])
    assert len(result.payload["summary_primary_rows"]) == 5

    # Unavailable general branch (module_iv -> SimulationUnavailable) surfaces cleanly.
    unavail_req = adapter.PipelineExecutionRequest(
        mode="preset",
        latitude_deg=18.84045,
        longitude_deg=-99.23625,
        modules=preset.modules,
        weather=tmy_rows,
        iv_method="module_iv",
    )
    unavail_res = adapter.run_end_to_end_pipeline(unavail_req)
    assert unavail_res.available is True
    assert unavail_res.status == "unavailable"
    assert unavail_res.error_code == "SimulationUnavailable"
    assert unavail_res.payload is None

    def _failing_run_pipeline(req: application.PipelineRequest) -> Any:
        raise RuntimeError("boom from backend")

    monkeypatch.setattr(application, "run_pipeline", _failing_run_pipeline, raising=False)
    error_result = adapter.run_end_to_end_pipeline(request)
    assert error_result.available is True
    assert error_result.status == "error"
    assert error_result.error_code == "RuntimeError"
    assert error_result.message == "boom from backend"
    assert error_result.payload is None


def test_ast_boundaries_no_math_or_legacy_in_frontend_and_no_dash_in_backend() -> None:
    """Verify strict AST separation between Dash frontend and sunergy/legacy."""
    forbidden_frontend_imports = {
        "legacy",
        "pvlib",
        "PySAM",
        "scipy",
        "numpy",
        "pandas",
        "math",
        "cmath",
    }
    arithmetic_ops = (
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.FloorDiv,
        ast.Mod,
        ast.Pow,
        ast.MatMult,
    )

    for rel_path, extra_forbidden in (
        (
            "frontend_dash/adapter.py",
            {"dash", "plotly", "dash_bootstrap_components", "dash_leaflet"},
        ),
        ("frontend_dash/callbacks.py", set()),
    ):
        source = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)

        imported_roots: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_roots.add(node.module.split(".")[0])
            elif isinstance(node, ast.AugAssign):
                raise AssertionError(f"Unexpected AugAssign in {rel_path}:{node.lineno}")
            elif isinstance(node, ast.BinOp):
                if isinstance(node.op, arithmetic_ops):
                    raise AssertionError(
                        f"Unexpected arithmetic operator {type(node.op).__name__} "
                        f"in {rel_path}:{node.lineno}"
                    )
                if isinstance(node.op, ast.Div) and rel_path == "frontend_dash/callbacks.py":
                    raise AssertionError(
                        f"Unexpected division operator in {rel_path}:{node.lineno}"
                    )

        overlap = imported_roots & (forbidden_frontend_imports | extra_forbidden)
        assert not overlap, f"Forbidden imports in {rel_path}: {sorted(overlap)}"

    forbidden_backend_imports = {
        "frontend_dash",
        "dash",
        "plotly",
        "dash_bootstrap_components",
        "dash_leaflet",
        "legacy",
    }
    for py_file in (REPO_ROOT / "backend/src").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0]]
            bad = set(names) & forbidden_backend_imports
            assert not bad, f"Forbidden import {sorted(bad)} in {py_file}"


def _make_minimal_xlsx_bytes(
    *,
    module_identity: str | None = "MOD-TEMIXCO-250",
    target_placa: Any | None = None,
) -> bytes:
    """Build a minimal valid in-memory .xlsx workbook for CI/S7 adapter tests."""
    from sunergy.iv import simulate_iv_for_correction

    placa = target_placa if target_placa is not None else plate.build_preset_plate()
    sheets: list[tuple[str, list[list[object]]]] = []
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


def test_parse_weather_upload_tmy_sy_and_validation_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Weather CSV parser validates TMY/SY uploads in memory and rejects malformed CSVs."""
    _block_sockets(monkeypatch)
    raw_bytes = TMY_RAW_FIXTURE.read_bytes()
    data_uri = "data:text/csv;base64," + base64.b64encode(raw_bytes).decode("ascii")

    tmy_view = adapter.parse_weather_upload(
        data_uri, filename="tmy.csv", weather_mode="tmy", sy_interval_minutes=None
    )
    assert tmy_view.ok is True
    assert tmy_view.row_count == 8760
    assert tmy_view.mode_compatible is True
    assert len(tmy_view.preview_rows) == 10
    assert len(tmy_view.records) == 8760
    assert "ghi" in tmy_view.columns

    # Short valid SY slice (first 24 rows) warns on TMY, succeeds on SY.
    lines = TMY_RAW_FIXTURE.read_text(encoding="utf-8").splitlines()
    short_csv = "\n".join(lines[:25])
    short_as_tmy = adapter.parse_weather_upload(short_csv, filename="sy.csv", weather_mode="tmy")
    assert short_as_tmy.ok is True
    assert short_as_tmy.mode_compatible is False
    assert "8760" in (short_as_tmy.mode_notice or "")

    short_as_sy = adapter.parse_weather_upload(
        short_csv, filename="sy.csv", weather_mode="sy", sy_interval_minutes=60
    )
    assert short_as_sy.ok is True
    assert short_as_sy.mode_compatible is True
    assert short_as_sy.row_count == 24

    # Missing required ghi column -> explicit ok=False.
    missing_ghi = "\n".join(
        line.replace(",ghi,", ",") if i == 0 else line for i, line in enumerate(lines[:3])
    )
    bad_cols = adapter.parse_weather_upload(missing_ghi, filename="bad.csv")
    assert bad_cols.ok is False
    assert "ghi" in (bad_cols.error or "")

    # Negative ghi -> explicit ok=False domain error.
    bad_domain = adapter.parse_weather_upload(
        short_csv.replace(",0.0,0.0,0.0,", ",-5.0,0.0,0.0,", 1),
        filename="neg.csv",
        weather_mode="sy",
    )
    assert bad_domain.ok is False
    assert bad_domain.error is not None


def test_parse_measurement_book_thermal_s4_s8_ve_ci_and_s7(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Adapter covers .xlsx upload, S3 profile builder, VE/CI/S7 execution, and S8 projection."""
    _block_sockets(monkeypatch)
    xlsx_bytes = _make_minimal_xlsx_bytes(module_identity="MOD-TEMIXCO-250")
    xlsx_uri = "data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64," + (
        base64.b64encode(xlsx_bytes).decode("ascii")
    )
    book_view = adapter.parse_measurement_book_upload(xlsx_uri, filename="test.xlsx")
    assert book_view.ok is True
    assert book_view.curve_count == 6
    assert book_view.module_identity == "MOD-TEMIXCO-250"
    assert book_view.content_b64 is not None

    bad_book = adapter.parse_measurement_book_upload("not-an-xlsx", filename="bad.xlsx")
    assert bad_book.ok is False

    profiles = adapter.build_thermal_profiles([1, 2, 3])
    assert len(profiles) == 3
    with pytest.raises(ValueError, match="Selecciona al menos un modelo"):
        adapter.build_thermal_profiles([])

    lines = TMY_RAW_FIXTURE.read_text(encoding="utf-8").splitlines()
    sy_view = adapter.parse_weather_upload("\n".join(lines[:25]), weather_mode="sy")
    preset = adapter.build_preset_module_view()

    ve_res = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="preset",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=preset.modules,
            weather=sy_view.records,
            weather_mode="sy",
            sy_interval_minutes=60,
            thermal_profiles=profiles,
            iv_method="VE",
            ve_grid=[(1000.0, 25.0), (800.0, 45.0)],
        )
    )
    assert ve_res.status == "ok"
    assert ve_res.payload is not None
    assert len(ve_res.payload["curves"]) == 2
    assert len(ve_res.payload["iv_table_primary_rows"]) == 2

    s8_proj = adapter.filter_s4_series_for_s8(
        ve_res.payload["s4"],
        selected_years=ve_res.payload["s4"]["years"],
        column_name="Pmax_F",
        month_range=[1, 12],
        vi_year=ve_res.payload["s4"]["years"][0],
    )
    assert s8_proj["ok"] is True
    assert len(s8_proj["times"]) == 11
    assert len(s8_proj["y1"]) == 11
    assert len(s8_proj["hist_y1"]) == 11
    assert len(s8_proj["vi_models_1"]) == 3

    s8_temp_proj = adapter.filter_s4_series_for_s8(
        ve_res.payload["s4"],
        selected_years=ve_res.payload["s4"]["years"],
        column_name="T_Feinman",
        month_range=[1, 12],
        vi_year=ve_res.payload["s4"]["years"][0],
    )
    assert len(s8_temp_proj["times"]) == 24
    assert len(s8_temp_proj["hist_y1"]) == 11

    ci_s7_res = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="preset",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=preset.modules,
            weather=sy_view.records,
            weather_mode="sy",
            sy_interval_minutes=60,
            iv_method="CI",
            ci_irradiance_w_m2=890.0,
            ci_temperature_c=43.0,
            ci_plate_identity="MOD-TEMIXCO-250",
            measurement_book_bytes=xlsx_bytes,
            s7=application.S7CorrectionOptions(
                enabled=True,
                method="M2",
                analysis_action="Simu_Med",
                table_selection="Med_i/Sim_u",
                representative_curve=True,
                plate_identity="MOD-TEMIXCO-250",
                reference_irradiance_w_m2=950.0,
                reference_temperature_c=40.0,
            ),
        )
    )
    assert ci_s7_res.status == "ok"
    assert ci_s7_res.payload is not None
    assert ci_s7_res.payload["s7_executed"] is True
    assert ci_s7_res.payload["s7"]["identity_validation"]["passed"] is True
    assert ci_s7_res.payload["s7"]["bootstrap"]["enabled"] is True
    assert ci_s7_res.payload["s7"]["curves"][0]["label"] == "Referencia · Temp:40.00, Irr: 950.00"


def test_download_nsrdb_weather_view_tmy_sy_and_sanitized_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Adapter downloads TMY/SY via sunergy.nsrdb with injected transport and sanitizes errors."""
    import numpy as np
    import pandas as pd  # type: ignore[import-untyped]

    _block_sockets(monkeypatch)
    tmy_df = pd.read_csv(TMY_RAW_FIXTURE)
    tmy_df["Time"] = pd.to_datetime(tmy_df["Time"])
    tmy_df = tmy_df.set_index("Time")

    def _sy_df() -> pd.DataFrame:
        idx = pd.date_range("2020-02-28 00:00:00", periods=48, freq="30min", tz="Etc/GMT+6")
        return pd.DataFrame(
            {
                "Year": idx.year.to_numpy(dtype=np.int64),
                "Month": idx.month.to_numpy(dtype=np.int64),
                "Day": idx.day.to_numpy(dtype=np.int64),
                "Hour": idx.hour.to_numpy(dtype=np.int64),
                "Minute": idx.minute.to_numpy(dtype=np.int64),
                "temp_air": np.full(48, 22.0),
                "temp_dew": np.full(48, 9.0),
                "dhi": np.full(48, 100.0),
                "dni": np.full(48, 600.0),
                "ghi": np.full(48, 550.0),
                "albedo": np.full(48, 0.16),
                "pressure": np.full(48, 880.0),
                "wind_direction": np.full(48, 180.0),
                "wind_speed": np.full(48, 1.5),
            },
            index=idx,
        )

    def _fake_transport(**kwargs: Any) -> tuple[pd.DataFrame, dict[str, Any]]:
        if kwargs["kind"] == "tmy":
            return tmy_df.copy(), {"Location ID": "999", "Time Zone": -6}
        return _sy_df(), {"Location ID": "999", "Time Zone": -6}

    env = {"NREL_API_KEY": "ADAPTER_SECRET_KEY", "NREL_API_EMAIL": "adapter@example.com"}

    tmy_view = adapter.download_nsrdb_weather_view(
        latitude_deg=18.84045,
        longitude_deg=-99.23625,
        weather_mode="tmy",
        transport=_fake_transport,
        env=env,
    )
    assert tmy_view.ok is True
    assert tmy_view.source == "nsrdb"
    assert tmy_view.row_count == 8760
    assert tmy_view.sy_interval_minutes == 60
    assert tmy_view.mode_compatible is True
    assert len(tmy_view.records) == 8760

    sy_view = adapter.download_nsrdb_weather_view(
        latitude_deg=18.84045,
        longitude_deg=-99.23625,
        weather_mode="sy",
        sy_years=[2020],
        sy_interval_minutes=30,
        transport=_fake_transport,
        env=env,
    )
    assert sy_view.ok is True
    assert sy_view.source == "nsrdb"
    assert sy_view.row_count == 48
    assert sy_view.years == [2020]
    assert sy_view.sy_interval_minutes == 30

    bad_interval = adapter.download_nsrdb_weather_view(
        latitude_deg=18.84045,
        longitude_deg=-99.23625,
        weather_mode="sy",
        sy_years=[2020],
        sy_interval_minutes=15,
        transport=_fake_transport,
        env=env,
    )
    assert bad_interval.ok is False
    assert bad_interval.error is not None and "(60, 30)" in bad_interval.error

    def _failing_transport(**kwargs: Any) -> tuple[pd.DataFrame, dict[str, Any]]:
        raise RuntimeError(
            "HTTP 403 for https://developer.nlr.gov/api/nsrdb/v2/solar/x.csv"
            "?api_key=ADAPTER_SECRET_KEY&email=adapter@example.com"
        )

    err_view = adapter.download_nsrdb_weather_view(
        latitude_deg=18.84045,
        longitude_deg=-99.23625,
        weather_mode="tmy",
        transport=_failing_transport,
        env=env,
    )
    assert err_view.ok is False
    assert err_view.error is not None
    assert "ADAPTER_SECRET_KEY" not in err_view.error
    assert "adapter@example.com" not in err_view.error
    assert "?api_key=" not in err_view.error


def test_build_s5_year_options_and_pipeline_summary_year(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """build_s5_year_options enables SY years, disables TMY, and forwards summary_year."""
    _block_sockets(monkeypatch)
    assert adapter.build_s5_year_options(None, weather_mode="sy") == ([], None, True)

    sy_store = {
        "years": [2020, 2021],
        "records": [{"Year": 2020}, {"Year": 2020}, {"Year": 2021}],
    }
    assert adapter.build_s5_year_options(sy_store, weather_mode="tmy", current_value=2020) == (
        [],
        None,
        True,
    )
    opts, val, disabled = adapter.build_s5_year_options(
        sy_store, weather_mode="sy", current_value=2021
    )
    assert disabled is False
    assert val == 2021
    assert opts == [
        {"label": "Año 2020 [Registros: 2]", "value": 2020},
        {"label": "Año 2021 [Registros: 1]", "value": 2021},
    ]

    _, cleared, _ = adapter.build_s5_year_options(sy_store, weather_mode="sy", current_value=2025)
    assert cleared is None

    preset = adapter.build_preset_module_view()
    tmy_err = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="preset",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=preset.modules,
            weather_mode="tmy",
            summary_year=2019,
        )
    )
    assert tmy_err.status == "error"
    assert tmy_err.error_code == "ValidationError"


def test_measured_curve_payload_validation() -> None:
    """MeasuredCurvePayload enforces non-empty strings, equal lengths, and finite floats."""
    from pydantic import ValidationError

    valid = adapter.MeasuredCurvePayload(
        sheet_name="IV1",
        curve_id="IV1",
        volts=[0.0, 20.0, 37.8],
        amps=[8.6, 8.2, 0.0],
        watts=[0.0, 164.0, 0.0],
    )
    assert valid.sheet_name == "IV1"
    assert len(valid.volts) == 3

    for bad_kwargs in (
        {"sheet_name": "", "curve_id": "IV1", "volts": [1.0], "amps": [1.0], "watts": [1.0]},
        {"sheet_name": "IV1", "curve_id": "   ", "volts": [1.0], "amps": [1.0], "watts": [1.0]},
        {"sheet_name": "IV1", "curve_id": "IV1", "volts": [], "amps": [], "watts": []},
        {
            "sheet_name": "IV1",
            "curve_id": "IV1",
            "volts": [0.0, 1.0],
            "amps": [1.0],
            "watts": [0.0, 1.0],
        },
        {
            "sheet_name": "IV1",
            "curve_id": "IV1",
            "volts": [True],
            "amps": [1.0],
            "watts": [1.0],
        },
        {
            "sheet_name": "IV1",
            "curve_id": "IV1",
            "volts": [float("nan")],
            "amps": [1.0],
            "watts": [1.0],
        },
    ):
        with pytest.raises(ValidationError):
            adapter.MeasuredCurvePayload(**bad_kwargs)


def test_second_book_helpers_and_two_module_ve_ci_pipeline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Adapter extracts M2 curve sheets, runs 2-module VE/CI, rejects missing CI M2 curve."""
    from sunergy.measurements import MissingSheetError

    _block_sockets(monkeypatch)
    cec_rows, _ = adapter.search_cec_catalog(limit=2, root=REPO_ROOT)
    cec_view = adapter.build_cec_modules_view([row.model_dump() for row in cec_rows])
    assert cec_view.ok is True and len(cec_view.modules) == 2

    placa1 = adapter._c06_to_pipeline_module("cec", cec_view.modules[0])
    placa2 = adapter._c06_to_pipeline_module("cec", cec_view.modules[1])
    assert not isinstance(placa1, plate.PresetPlateInput)
    assert not isinstance(placa2, plate.PresetPlateInput)

    book1_bytes = _make_minimal_xlsx_bytes(module_identity="CEC-M1", target_placa=placa1)
    book2_bytes = _make_minimal_xlsx_bytes(module_identity="CEC-M2", target_placa=placa2)
    book2_uri = "data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64," + (
        base64.b64encode(book2_bytes).decode("ascii")
    )
    book2_view = adapter.parse_measurement_book_upload(book2_uri, filename="m2.xlsx")
    assert book2_view.ok is True
    assert book2_view.curve_sheet_names == ["IV1", "IV2", "IV3", "IV4", "IV5", "IV6"]

    assert adapter.build_ci_second_curve_options(None) == ([], None, True)
    assert adapter.build_ci_second_curve_options({"ok": False}) == ([], None, True)
    opts, default_val, disabled = adapter.build_ci_second_curve_options(book2_view)
    assert disabled is False
    assert default_val == "IV1"
    assert [opt["value"] for opt in opts] == ["IV1", "IV2", "IV3", "IV4", "IV5", "IV6"]
    _, preserved_val, _ = adapter.build_ci_second_curve_options(
        book2_view.model_dump(), current_value="IV4"
    )
    assert preserved_val == "IV4"
    _, fallback_val, _ = adapter.build_ci_second_curve_options(
        book2_view.model_dump(), current_value="NO_SUCH"
    )
    assert fallback_val == "IV1"

    assert adapter.extract_second_measured_curve_from_book(None) is None
    curve_iv1 = adapter.extract_second_measured_curve_from_book(book2_view)
    curve_iv5 = adapter.extract_second_measured_curve_from_book(
        book2_view.model_dump(), sheet_name="IV5"
    )
    assert curve_iv1 is not None and curve_iv1.sheet_name == "IV1"
    assert curve_iv5 is not None and curve_iv5.sheet_name == "IV5"
    assert curve_iv1.watts != curve_iv5.watts
    with pytest.raises(MissingSheetError):
        adapter.extract_second_measured_curve_from_book(book2_view, sheet_name="MISSING_SHEET")

    lines = TMY_RAW_FIXTURE.read_text(encoding="utf-8").splitlines()
    sy_view = adapter.parse_weather_upload("\n".join(lines[:25]), weather_mode="sy")

    # 2-module VE with two distinct second-module gammas: M1 stays identical, M2 changes.
    profiles_f = adapter.build_thermal_profiles([1])
    ve_a = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="cec",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=cec_view.modules,
            weather=sy_view.records,
            weather_mode="sy",
            sy_interval_minutes=60,
            thermal_profiles=profiles_f,
            iv_method="VE",
            ve_grid=[(1000.0, 25.0), (800.0, 45.0)],
            ve_gamma_pmp_percent_per_c=-0.36,
            ve_second_gamma_pmp_percent_per_c=-0.25,
        )
    )
    ve_b = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="cec",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=cec_view.modules,
            weather=sy_view.records,
            weather_mode="sy",
            sy_interval_minutes=60,
            thermal_profiles=profiles_f,
            iv_method="VE",
            ve_grid=[(1000.0, 25.0), (800.0, 45.0)],
            ve_gamma_pmp_percent_per_c=-0.36,
            ve_second_gamma_pmp_percent_per_c=-0.55,
        )
    )
    assert ve_a.status == "ok" and ve_b.status == "ok"
    assert ve_a.payload is not None and ve_b.payload is not None
    assert ve_a.payload["iv_table_primary_rows"] == ve_b.payload["iv_table_primary_rows"]
    assert ve_a.payload["iv_table_secondary_rows"] != ve_b.payload["iv_table_secondary_rows"]

    # 2-module CI with two distinct M2 curves + auto-resolved ci_second_selection ("F+S").
    profiles_fs = adapter.build_thermal_profiles([1, 2])
    ci_a = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="cec",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=cec_view.modules,
            weather=sy_view.records,
            weather_mode="sy",
            sy_interval_minutes=60,
            thermal_profiles=profiles_fs,
            iv_method="CI",
            ci_irradiance_w_m2=890.0,
            ci_temperature_c=43.0,
            ci_plate_identity="CEC-M1",
            measurement_book_bytes=book1_bytes,
            ci_second_measured_curve=curve_iv1,
        )
    )
    ci_b = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="cec",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=cec_view.modules,
            weather=sy_view.records,
            weather_mode="sy",
            sy_interval_minutes=60,
            thermal_profiles=profiles_fs,
            iv_method="CI",
            ci_irradiance_w_m2=890.0,
            ci_temperature_c=43.0,
            ci_plate_identity="CEC-M1",
            measurement_book_bytes=book1_bytes,
            ci_second_measured_curve=curve_iv5,
        )
    )
    assert ci_a.status == "ok" and ci_b.status == "ok"
    assert ci_a.payload is not None and ci_b.payload is not None
    assert ci_a.payload["iv_table_primary_rows"] == ci_b.payload["iv_table_primary_rows"]
    assert ci_a.payload["iv_table_secondary_rows"] != ci_b.payload["iv_table_secondary_rows"]
    assert len(ci_a.payload["iv_table_secondary_rows"]) == 3  # M2 Medida + Faiman + Sandia

    # 2-module CI without second curve fails explicitly with IVValidationError.
    ci_missing = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="cec",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=cec_view.modules,
            weather=sy_view.records,
            weather_mode="sy",
            sy_interval_minutes=60,
            thermal_profiles=profiles_fs,
            iv_method="CI",
            ci_irradiance_w_m2=890.0,
            ci_temperature_c=43.0,
            ci_plate_identity="CEC-M1",
            measurement_book_bytes=book1_bytes,
            ci_second_measured_curve=None,
        )
    )
    assert ci_missing.status == "error"
    assert ci_missing.error_code == "IVValidationError"

    # Mono-module TMY regression remains intact.
    tmy_view = adapter.parse_weather_upload("\n".join(lines), weather_mode="tmy")
    preset = adapter.build_preset_module_view()
    mono_tmy = adapter.run_end_to_end_pipeline(
        adapter.PipelineExecutionRequest(
            mode="preset",
            latitude_deg=18.84045,
            longitude_deg=-99.23625,
            modules=preset.modules,
            weather=tmy_view.records,
            weather_mode="tmy",
            iv_method="PE",
        )
    )
    assert mono_tmy.status == "ok"
    assert mono_tmy.payload is not None
    assert "iv_table_secondary_rows" not in mono_tmy.payload


def test_s8_tmy_vs_sy_filtering_multimodel_and_two_module_figures() -> None:
    """Verify TMY Time.year vs SY filtering, multi-model peaks, and 2-module S8 figures."""
    from frontend_dash.layout import build_s8_figures

    # Synthetic TMY-like payload whose source Year column differs from Time[0].year (2019).
    times_3 = [
        "2019-01-01T12:00:00-06:00",
        "2000-04-01T12:00:00-06:00",
        "2000-04-01T01:00:00-06:00",
    ]
    tmy_s4 = {
        "model_keys": ["faiman", "sandia"],
        "weather_mode": "tmy",
        "years": [2019],
        "primary_columns_data": {
            "Time": times_3,
            "Year": [2019, 2000, 2000],
            "Month": [1, 4, 4],
            "Poa_global": [800.0, 900.0, 0.0],
            "Isc0_F": [8.0, 9.0, 0.0],
            "Voc_F": [34.0, 33.5, 0.0],
            "Imax_F": [7.5, 8.5, 0.0],
            "Vmax_F": [28.0, 27.5, 0.0],
            "Pmax_F": [210.0, 233.75, 0.0],
            "T_Feinman": [40.0, 45.0, 15.0],
            "Isc0_S": [8.1, 9.1, 0.0],
            "Voc_S": [34.1, 33.6, 0.0],
            "Imax_S": [7.6, 8.6, 0.0],
            "Vmax_S": [28.1, 27.6, 0.0],
            "Pmax_S": [220.0, 210.0, 0.0],
            "T_Sandia": [39.0, 44.0, 15.0],
        },
        "secondary_columns_data": {
            "Time": times_3,
            "Year": [2019, 2000, 2000],
            "Month": [1, 4, 4],
            "Poa_global": [800.0, 900.0, 0.0],
            "Isc0_F": [8.2, 9.2, 0.0],
            "Voc_F": [35.0, 34.5, 0.0],
            "Imax_F": [7.7, 8.7, 0.0],
            "Vmax_F": [29.0, 28.5, 0.0],
            "Pmax_F": [223.3, 247.95, 0.0],
            "T_Feinman": [40.0, 45.0, 15.0],
            "Isc0_S": [8.2, 9.2, 0.0],
            "Voc_S": [35.0, 34.5, 0.0],
            "Imax_S": [7.7, 8.7, 0.0],
            "Vmax_S": [29.0, 28.5, 0.0],
            "Pmax_S": [223.3, 247.95, 0.0],
            "T_Sandia": [39.0, 44.0, 15.0],
        },
    }
    tmy_proj = adapter.filter_s4_series_for_s8(
        tmy_s4, selected_years=[2019], column_name="T_Feinman", month_range=[1, 12], vi_year=2019
    )
    assert len(tmy_proj["times"]) == 3  # All 3 T_Feinman rows belong to effective TMY year 2019.
    assert len(tmy_proj["hist_y1"]) == 2  # Nighttime zero row excluded row-wise.
    assert tmy_proj["vi_models_1"][0]["peak_idx"] == 1  # Faiman peaks at index 1 (233.75 W).
    assert tmy_proj["vi_models_1"][1]["peak_idx"] == 0  # Sandia peaks at index 0 (220 W).

    # Unmatched year in TMY returns empty filtered series without falling back to all rows.
    tmy_miss = adapter.filter_s4_series_for_s8(
        tmy_s4, selected_years=[2025], column_name="Pmax_F", month_range=[1, 12], vi_year=2025
    )
    assert tmy_miss["times"] == []
    assert tmy_miss["vi_models_1"][0]["isc0"] == []

    cluster_fig, hist_fig, vi1_fig, vi2_fig = build_s8_figures(tmy_proj)
    assert len(cluster_fig.data) == 2
    assert len(hist_fig.data) == 4  # 2 modules x (histogram + box)
    assert len(vi1_fig.data) == 9  # 5 primary-model traces + 4 extra-model traces
    assert len(vi2_fig.data) == 9

    tmy_multi = adapter.filter_s4_series_for_s8(
        tmy_s4,
        selected_years=[2019],
        column_name=["Pmax_F", "T_Feinman"],
        month_range=[1, 12],
        vi_year=2019,
    )
    m_cluster, m_hist, m_vi1, m_vi2 = build_s8_figures(tmy_multi)
    assert len(m_cluster.data) == 4  # 2 columns x 2 modules
    assert len(m_hist.data) == 8  # 2 columns x 2 modules x (histogram + box)
    assert len(m_vi1.data) == 9
    assert len(m_vi2.data) == 9

    # SY mode preserves per-row calendar year filtering.
    sy_s4 = dict(tmy_s4, weather_mode="sy", years=[2000, 2019], secondary_columns_data=None)
    sy_2000 = adapter.filter_s4_series_for_s8(
        sy_s4, selected_years=[2000], column_name="Pmax_F", month_range=[1, 12], vi_year=2000
    )
    assert sy_2000["times"] == ["2000-04-01T12:00:00-06:00"]
    assert sy_2000["vi_models_1"][0]["isc0"] == [9.0]
