"""Offline UI, layout, and callback tests for ``frontend_dash``."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

import frontend_dash
from frontend_dash import adapter
from sunergy import application
from sunergy.contracts import PLACA_LEGACY_KEYS


class _StubComponent:
    """Lightweight recursive Dash/DBC/DL component stub for inspecting trees offline."""

    def __init__(self, component_type: str, *args: Any, **kwargs: Any) -> None:
        self.component_type = component_type
        if args and "children" not in kwargs:
            kwargs["children"] = args[0] if len(args) == 1 else list(args)
        self.props: dict[str, Any] = dict(kwargs)
        self.id: str | None = kwargs.get("id")
        self.children: Any = kwargs.get("children")

    def to_text(self) -> str:
        parts: list[str] = []
        for key in ("brand", "label", "value", "title"):
            val = self.props.get(key)
            if isinstance(val, str):
                parts.append(val)
        children = self.children
        if isinstance(children, str):
            parts.append(children)
        elif isinstance(children, _StubComponent):
            parts.append(children.to_text())
        elif isinstance(children, list | tuple):
            for item in children:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, _StubComponent):
                    parts.append(item.to_text())
        return " ".join(part for part in parts if part)


def _collect_components_by_id(node: Any) -> dict[str, _StubComponent]:
    found: dict[str, _StubComponent] = {}

    def _walk(item: Any) -> None:
        if isinstance(item, _StubComponent):
            if item.id is not None:
                found[item.id] = item
            _walk(item.children)
        elif isinstance(item, list | tuple):
            for child in item:
                _walk(child)

    _walk(node)
    return found


class _StubFigure:
    def __init__(self) -> None:
        self.data: list[dict[str, Any]] = []
        self.layout: dict[str, Any] = {"annotations": []}

    def update_layout(self, **kwargs: Any) -> None:
        self.layout.update(kwargs)

    def add_annotation(self, **kwargs: Any) -> None:
        annotations = self.layout.setdefault("annotations", [])
        annotations.append(kwargs)

    def add_trace(self, trace: Any) -> None:
        self.data.append(trace)


class _StubDash:
    def __init__(self, name: str, **kwargs: Any) -> None:
        self.name = name
        self.init_kwargs = kwargs
        self.layout: Any = None
        self.callbacks: dict[str, Any] = {}
        self.run_called = False

    def callback(self, *args: Any, **kwargs: Any) -> Any:
        outputs = [item for item in args if getattr(item, "kind", None) == "Output"]
        key = outputs[0].component_id if outputs else f"callback_{len(self.callbacks)}"

        def _decorator(fn: Any) -> Any:
            self.callbacks[key] = fn
            return fn

        return _decorator

    def run(self, *args: Any, **kwargs: Any) -> None:
        self.run_called = True


def _make_stub_modules() -> dict[str, ModuleType]:
    def _factory(name: str) -> Any:
        def _builder(*args: Any, **kwargs: Any) -> _StubComponent:
            return _StubComponent(name, *args, **kwargs)

        return _builder

    class _Dep:
        def __init__(self, kind: str, component_id: str, component_property: str) -> None:
            self.kind = kind
            self.component_id = component_id
            self.component_property = component_property

    class _PreventUpdate(Exception):
        pass

    dash_mod = ModuleType("dash")
    dash_mod.Dash = _StubDash  # type: ignore[attr-defined]
    dash_mod.Input = lambda cid, prop: _Dep("Input", cid, prop)  # type: ignore[attr-defined]
    dash_mod.Output = lambda cid, prop: _Dep("Output", cid, prop)  # type: ignore[attr-defined]
    dash_mod.State = lambda cid, prop: _Dep("State", cid, prop)  # type: ignore[attr-defined]
    dash_mod.ctx = SimpleNamespace(triggered_id=None)  # type: ignore[attr-defined]
    dash_mod.no_update = object()  # type: ignore[attr-defined]

    dcc_mod = ModuleType("dash.dcc")
    for comp in (
        "Checklist",
        "Dropdown",
        "Graph",
        "RadioItems",
        "RangeSlider",
        "Store",
        "Tab",
        "Tabs",
        "Upload",
    ):
        setattr(dcc_mod, comp, _factory(f"dcc.{comp}"))

    html_mod = ModuleType("dash.html")
    for comp in ("Code", "Div", "H6", "Hr", "Span", "Strong", "Tbody", "Td", "Th", "Thead", "Tr"):
        setattr(html_mod, comp, _factory(f"html.{comp}"))

    table_mod = ModuleType("dash.dash_table")
    table_mod.DataTable = _factory("dash_table.DataTable")  # type: ignore[attr-defined]

    exc_mod = ModuleType("dash.exceptions")
    exc_mod.PreventUpdate = _PreventUpdate  # type: ignore[attr-defined]

    dash_mod.dcc = dcc_mod  # type: ignore[attr-defined]
    dash_mod.html = html_mod  # type: ignore[attr-defined]
    dash_mod.dash_table = table_mod  # type: ignore[attr-defined]
    dash_mod.exceptions = exc_mod  # type: ignore[attr-defined]

    dbc_mod = ModuleType("dash_bootstrap_components")
    for comp in (
        "Alert",
        "Badge",
        "Button",
        "Card",
        "CardBody",
        "CardHeader",
        "Col",
        "Container",
        "Input",
        "Label",
        "NavItem",
        "NavLink",
        "NavbarSimple",
        "Row",
        "Table",
    ):
        setattr(dbc_mod, comp, _factory(f"dbc.{comp}"))
    dbc_mod.themes = SimpleNamespace(DARKLY="darkly.css")  # type: ignore[attr-defined]

    dl_mod = ModuleType("dash_leaflet")
    for comp in ("Map", "Marker", "TileLayer"):
        setattr(dl_mod, comp, _factory(f"dl.{comp}"))

    plotly_mod = ModuleType("plotly")
    go_mod = ModuleType("plotly.graph_objects")
    go_mod.Figure = _StubFigure  # type: ignore[attr-defined]
    go_mod.Scatter = lambda **kwargs: dict(kwargs)  # type: ignore[attr-defined]
    go_mod.Histogram = lambda **kwargs: dict(kwargs)  # type: ignore[attr-defined]
    plotly_mod.graph_objects = go_mod  # type: ignore[attr-defined]

    return {
        "dash": dash_mod,
        "dash.dcc": dcc_mod,
        "dash.html": html_mod,
        "dash.dash_table": table_mod,
        "dash.exceptions": exc_mod,
        "dash_bootstrap_components": dbc_mod,
        "dash_leaflet": dl_mod,
        "plotly": plotly_mod,
        "plotly.graph_objects": go_mod,
    }


@pytest.fixture
def dash_ui_bundle(monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    """Load layout, callbacks, and app using local stubs when Dash is absent in .venv."""
    for mod_name, mod_obj in _make_stub_modules().items():
        monkeypatch.setitem(sys.modules, mod_name, mod_obj)

    for target in ("frontend_dash.app", "frontend_dash.callbacks", "frontend_dash.layout"):
        sys.modules.pop(target, None)

    layout_mod = importlib.import_module("frontend_dash.layout")
    callbacks_mod = importlib.import_module("frontend_dash.callbacks")
    app_mod = importlib.import_module("frontend_dash.app")

    try:
        yield SimpleNamespace(
            layout=layout_mod,
            callbacks=callbacks_mod,
            app=app_mod,
            PreventUpdate=sys.modules["dash.exceptions"].PreventUpdate,
            no_update=sys.modules["dash"].no_update,
        )
    finally:
        for target in ("frontend_dash.app", "frontend_dash.callbacks", "frontend_dash.layout"):
            sys.modules.pop(target, None)


def test_import_frontend_dash_app_with_real_dependencies() -> None:
    """Attempt direct real import of frontend_dash.app; skips explicitly if Dash is absent."""
    pytest.importorskip(
        "dash",
        reason="dash is not installed in .venv; skipping direct frontend_dash.app import",
    )
    pytest.importorskip(
        "dash_bootstrap_components",
        reason="dash_bootstrap_components is not installed in .venv",
    )
    pytest.importorskip(
        "dash_leaflet",
        reason="dash_leaflet is not installed in .venv",
    )
    pytest.importorskip(
        "plotly",
        reason="plotly is not installed in .venv",
    )

    real_app_mod = importlib.import_module("frontend_dash.app")
    app = real_app_mod.create_app()
    assert app is not None


def test_create_app_structure_initial_state_and_package_entrypoint(
    dash_ui_bundle: SimpleNamespace,
) -> None:
    """create_app builds layout without calling run() and initializes Temixco + empty manual."""
    app = frontend_dash.create_app()
    assert app.run_called is False
    assert set(app.callbacks) == {
        "panel-preset",
        "site-map",
        "manual-module-store",
        "cec-catalog-table",
        "cec-selection-summary",
        "active-plate-c06-output",
        "sy-options-panel",
        "weather-nsrdb-panel",
        "weather-data-store",
        "poa-explicit-panel",
        "thermal-faiman-panel",
        "ve-options-panel",
        "ve-second-module-panel",
        "ve-grid-table",
        "s7-options-panel",
        "measurement-book-store",
        "ci-second-book-store",
        "s5-year-dropdown",
        "pipeline-status-alert",
        "s8-cluster-graph",
    }

    by_id = _collect_components_by_id(app.layout)
    required_ids = {
        "manual-module-store",
        "active-c06-store",
        "weather-data-store",
        "measurement-book-store",
        "ci-second-book-store",
        "s4-series-store",
        "backend-status-banner",
        "site-latitude",
        "site-longitude",
        "site-validation-alert",
        "site-map",
        "site-marker",
        "module-mode-tabs",
        "panel-preset",
        "panel-manual",
        "panel-cec",
        "preset-summary-container",
        "manual-pmax",
        "manual-vmax",
        "manual-imax",
        "manual-voc",
        "manual-isc",
        "manual-alpha",
        "manual-beta",
        "manual-gamma",
        "manual-cs",
        "manual-tref",
        "manual-cell-type",
        "manual-noct",
        "manual-validation-alert",
        "cec-filter-manufacturer",
        "cec-filter-model",
        "cec-filter-pmax",
        "cec-match-summary",
        "cec-catalog-table",
        "cec-selection-summary",
        "active-plate-c06-output",
        "weather-mode-radio",
        "weather-source-radio",
        "weather-nsrdb-panel",
        "weather-nsrdb-btn",
        "weather-csv-panel",
        "sy-options-panel",
        "sy-years-dropdown",
        "sy-interval-dropdown",
        "weather-upload",
        "weather-clear-btn",
        "weather-validation-alert",
        "weather-preview-container",
        "poa-mode-radio",
        "poa-explicit-panel",
        "poa-tilt",
        "poa-azimuth",
        "thermal-models-checklist",
        "thermal-faiman-panel",
        "faiman-u0",
        "faiman-u1",
        "thermal-sandia-panel",
        "sandia-mounting",
        "thermal-noct-panel",
        "noct-temp",
        "s5-year-dropdown",
        "s5-months-slider",
        "iv-method-radio",
        "ve-options-panel",
        "ve-gamma-input",
        "ve-second-module-panel",
        "ve-second-gamma-input",
        "ve-add-row-btn",
        "ve-grid-table",
        "ci-options-panel",
        "ci-irradiance",
        "ci-temperature",
        "ci-plate-identity",
        "ci-correction-check",
        "ci-user-confirm-check",
        "ci-second-module-panel",
        "ci-second-book-upload",
        "ci-second-book-clear-btn",
        "ci-second-curve-dropdown",
        "ci-second-book-validation-alert",
        "ci-second-book-preview-container",
        "book-upload",
        "book-clear-btn",
        "book-validation-alert",
        "book-preview-container",
        "s7-enabled-check",
        "s7-options-panel",
        "run-pipeline-btn",
        "pipeline-status-alert",
        "pipeline-iv-graph",
        "s6-tables-container",
        "s5-results-container",
        "s7-results-container",
        "s8-year-dropdown",
        "s8-column-dropdown",
        "s8-vi-year-dropdown",
        "s8-month-slider",
        "s8-cluster-graph",
        "s8-histogram-graph",
        "s8-volt-corr-1",
        "s8-volt-corr-2",
    }
    assert required_ids <= set(by_id)
    assert by_id["weather-data-store"].props["data"] is None
    assert by_id["measurement-book-store"].props["data"] is None
    assert by_id["ci-second-book-store"].props["data"] is None
    assert by_id["s4-series-store"].props["data"] is None
    assert by_id["s8-column-dropdown"].props["multi"] is True
    assert by_id["s8-column-dropdown"].props["value"] == []
    assert by_id["ve-second-module-panel"].props["style"] == {"display": "none"}
    assert by_id["ve-second-gamma-input"].props["value"] == adapter.LEGACY_VE_GAMMA_DEFAULT
    assert by_id["ci-second-module-panel"].props["style"] == {"display": "none"}
    assert by_id["ci-second-curve-dropdown"].props["options"] == []
    assert by_id["ci-second-curve-dropdown"].props["value"] is None
    assert by_id["ci-second-curve-dropdown"].props["disabled"] is True
    assert by_id["weather-source-radio"].props["value"] == adapter.WEATHER_SOURCE_NSRDB
    assert by_id["weather-nsrdb-panel"].props["style"] == {"display": "block"}
    assert by_id["weather-csv-panel"].props["style"] == {"display": "none"}

    toggle_src = app.callbacks["weather-nsrdb-panel"]
    nsrdb_style, csv_style = toggle_src(adapter.WEATHER_SOURCE_CSV)
    assert (nsrdb_style["display"], csv_style["display"]) == ("none", "block")
    nsrdb_style2, csv_style2 = toggle_src(adapter.WEATHER_SOURCE_NSRDB)
    assert (nsrdb_style2["display"], csv_style2["display"]) == ("block", "none")

    assert by_id["site-latitude"].props["value"] == 18.84045
    assert by_id["site-longitude"].props["value"] == -99.23625
    assert by_id["site-map"].props["center"] == [18.84045, -99.23625]
    assert by_id["site-marker"].props["position"] == [18.84045, -99.23625]
    assert by_id["module-mode-tabs"].props["value"] == adapter.MODE_PRESET

    manual_store = by_id["manual-module-store"].props["data"]
    assert all(val is None for val in manual_store.values())
    for manual_id in (
        "manual-pmax",
        "manual-vmax",
        "manual-imax",
        "manual-voc",
        "manual-isc",
        "manual-alpha",
        "manual-beta",
        "manual-gamma",
        "manual-cs",
        "manual-tref",
        "manual-cell-type",
        "manual-noct",
    ):
        assert by_id[manual_id].props["value"] is None

    active_store = by_id["active-c06-store"].props["data"]
    assert len(active_store) == 1
    assert tuple(active_store[0].keys()) == PLACA_LEGACY_KEYS
    assert active_store[0]["Pmax"] == 250.0

    cec_table = by_id["cec-catalog-table"]
    assert len(cec_table.props["data"]) == 100
    assert cec_table.props["row_selectable"] == "multi"

    initial_fig = by_id["pipeline-iv-graph"].props["figure"]
    assert initial_fig.data == []
    assert "Pipeline F3-001 listo" in by_id["pipeline-status-alert"].to_text()

    s5_year_dd = by_id["s5-year-dropdown"]
    assert s5_year_dd.props["options"] == []
    assert s5_year_dd.props["value"] is None
    assert s5_year_dd.props["disabled"] is True

    sync_s5_year = app.callbacks["s5-year-dropdown"]
    sy_opts, sy_val, sy_dis = sync_s5_year(
        {"years": [2020, 2021], "records": [{"Year": 2020}, {"Year": 2021}]},
        "sy",
        2021,
    )
    assert sy_dis is False
    assert sy_val == 2021
    assert [opt["value"] for opt in sy_opts] == [2020, 2021]
    tmy_opts, tmy_val, tmy_dis = sync_s5_year(
        {"years": [2020, 2021], "records": [{"Year": 2020}, {"Year": 2021}]},
        "tmy",
        2021,
    )
    assert (tmy_opts, tmy_val, tmy_dis) == ([], None, True)


def test_manual_store_persistence_without_250w_across_tab_switches(
    dash_ui_bundle: SimpleNamespace,
) -> None:
    """Manual values (570 W) persist in manual-module-store when switching tabs (no 250 W)."""
    app = dash_ui_bundle.app.create_app()
    callbacks = dash_ui_bundle.callbacks
    sync_manual = app.callbacks["manual-module-store"]
    toggle_tabs = app.callbacks["panel-preset"]
    update_active = app.callbacks["active-plate-c06-output"]

    empty_payload, empty_alert = sync_manual(*([None] * 12))
    assert all(val is None for val in empty_payload.values())
    assert empty_alert.props["color"] == "secondary"

    partial_payload, partial_alert = sync_manual(570.0, *([None] * 11))
    assert partial_payload["p_max_w"] == 570.0
    assert partial_alert.props["color"] == "danger"

    valid_payload, valid_alert = sync_manual(
        570.0, 42.3, 13.48, 50.8, 14.25, 0.045, -0.26, -0.34, 144, 25.0, "monoSi", None
    )
    assert valid_payload["p_max_w"] == 570.0
    assert valid_alert.props["color"] == "success"
    assert callbacks.build_manual_payload(
        " 570 ", 42.3, 13.48, 50.8, 14.25, 0.045, -0.26, -0.34, 144, 25.0, " monoSi ", ""
    ) == {
        "p_max_w": "570",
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
        "noct_c": None,
    }

    p_style, m_style, c_style = toggle_tabs(adapter.MODE_MANUAL)
    assert (p_style["display"], m_style["display"], c_style["display"]) == ("none", "block", "none")

    p_style, m_style, c_style = toggle_tabs(adapter.MODE_PRESET)
    assert (p_style["display"], m_style["display"], c_style["display"]) == ("block", "none", "none")
    _, preset_modules = update_active(adapter.MODE_PRESET, valid_payload, [], [])
    assert preset_modules[0]["Pmax"] == 250.0

    # Switching back to manual preserves valid_payload (570 W) and never injects 250 W.
    p_style, m_style, c_style = toggle_tabs(adapter.MODE_MANUAL)
    assert (p_style["display"], m_style["display"], c_style["display"]) == ("none", "block", "none")
    _, restored_modules = update_active(adapter.MODE_MANUAL, valid_payload, [], [])
    assert len(restored_modules) == 1
    assert restored_modules[0]["Pmax"] == 570.0


def test_cec_filter_selection_one_two_and_gt_two_error(
    dash_ui_bundle: SimpleNamespace,
) -> None:
    """CEC callbacks filter catalog, select 1 or 2 modules, and reject >2 modules."""
    app = dash_ui_bundle.app.create_app()
    callbacks = dash_ui_bundle.callbacks
    filter_cb = app.callbacks["cec-catalog-table"]
    summary_cb = app.callbacks["cec-selection-summary"]
    active_cb = app.callbacks["active-plate-c06-output"]

    rows, _ = adapter.search_cec_catalog(limit=10)
    first_mfg = rows[0].manufacturer
    filtered_data, reset_selected, match_summary = filter_cb([first_mfg], None, None)
    assert reset_selected == []
    assert 1 <= len(filtered_data) <= 100
    assert all(row["manufacturer"] == first_mfg for row in filtered_data)
    assert "Mostrando" in match_summary.to_text()

    table_rows = [row.model_dump() for row in rows[:4]]
    assert callbacks.extract_selected_cec_rows(None, table_rows) == []
    assert callbacks.extract_selected_cec_rows([0, 99, -1], table_rows) == [table_rows[0]]

    summary_zero = summary_cb([], table_rows)
    assert "Selecciona 1 o 2" in summary_zero.to_text()

    summary_one = summary_cb([0], table_rows)
    assert "Módulos CEC seleccionados: 1" in summary_one.to_text()
    _, active_one = active_cb(adapter.MODE_CEC, None, [0], table_rows)
    assert len(active_one) == 1
    assert active_one[0]["temp_ref"] == table_rows[0]["average_noct_c"]

    summary_two = summary_cb([0, 1], table_rows)
    assert "Módulos CEC seleccionados: 2" in summary_two.to_text()
    _, active_two = active_cb(adapter.MODE_CEC, None, [0, 1], table_rows)
    assert len(active_two) == 2
    assert active_two[0]["temp_ref"] == table_rows[0]["average_noct_c"]
    assert active_two[1]["temp_ref"] == table_rows[1]["average_noct_c"]

    summary_three = summary_cb([0, 1, 2], table_rows)
    assert "Error de selección CEC: máximo 2 módulos" in summary_three.to_text()
    _, active_three = active_cb(adapter.MODE_CEC, None, [0, 1, 2], table_rows)
    assert active_three == []


def test_site_map_coordinate_validation(dash_ui_bundle: SimpleNamespace) -> None:
    """Map callback accepts valid coordinates and rejects missing, non-numeric, or out-of-range."""
    app = dash_ui_bundle.app.create_app()
    map_cb = app.callbacks["site-map"]
    no_update = dash_ui_bundle.no_update

    center, position, alert = map_cb(19.4326, -99.1332)
    assert center == [19.4326, -99.1332]
    assert position == [19.4326, -99.1332]
    assert alert is None

    for missing_lat, missing_lon in ((None, -99.0), (18.8, None), ("", -99.0), (18.8, "")):
        center, position, alert = map_cb(missing_lat, missing_lon)
        assert center is no_update
        assert position is no_update
        assert alert.props["color"] == "warning"

    center, position, alert = map_cb("not-a-number", -99.0)
    assert center is no_update
    assert position is no_update
    assert alert.props["color"] == "danger"

    for bad_lat, bad_lon in ((91.0, 0.0), (-90.1, 0.0), (0.0, 180.1), (0.0, -181.0)):
        center, position, alert = map_cb(bad_lat, bad_lon)
        assert center is no_update
        assert position is no_update
        assert alert.props["color"] == "danger"


def test_execute_pipeline_handles_f3_001_unavailable_without_synthetic_curves(
    dash_ui_bundle: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Running pipeline when F3-001 is unavailable surfaces error and plots zero fake curves."""
    app = dash_ui_bundle.app.create_app()
    exec_cb = app.callbacks["pipeline-status-alert"]
    PreventUpdate = dash_ui_bundle.PreventUpdate
    preset_modules = adapter.build_preset_module_view().modules

    with pytest.raises(PreventUpdate):
        exec_cb(0, adapter.MODE_PRESET, 18.84045, -99.23625, preset_modules)

    no_plate_res = exec_cb(1, adapter.MODE_PRESET, 18.84045, -99.23625, [])
    no_plate_alert, no_plate_fig = no_plate_res[0], no_plate_res[1]
    assert no_plate_alert.props["color"] == "danger"
    assert no_plate_fig.data == []

    bad_coord_res = exec_cb(1, adapter.MODE_PRESET, None, -99.23625, preset_modules)
    bad_coord_alert, bad_coord_fig = bad_coord_res[0], bad_coord_res[1]
    assert bad_coord_alert.props["color"] == "danger"
    assert bad_coord_fig.data == []

    err_res = exec_cb(1, adapter.MODE_PRESET, 18.84045, -99.23625, preset_modules)
    err_alert, err_fig = err_res[0], err_res[1]
    assert err_alert.props["color"] == "danger"
    assert "MISSING_WEATHER_INPUT" in err_alert.to_text()
    assert err_fig.data == []

    with monkeypatch.context() as mpatch:
        mpatch.setattr(application, "run_pipeline", None, raising=False)
        unavail_res = exec_cb(1, adapter.MODE_PRESET, 18.84045, -99.23625, preset_modules)
    alert, fig = unavail_res[0], unavail_res[1]
    assert alert.props["color"] == "warning"
    assert "F3_001_UNAVAILABLE" in alert.to_text()
    assert fig.data == []
    assert fig.layout["title"] == "Curva I-V (sin datos simulados)"
    assert len(fig.layout["annotations"]) == 1

    # Also verify delegated plotting path when run_pipeline is temporarily patched.
    def _fake_run_pipeline(req: adapter.PipelineExecutionRequest) -> dict[str, Any]:
        return {
            "curves": [
                {
                    "label": "Módulo 1",
                    "voltage_v": [0.0, 30.12, 37.85],
                    "current_a": [8.65, 8.3, 0.0],
                }
            ]
        }

    monkeypatch.setattr(application, "run_pipeline", _fake_run_pipeline, raising=False)
    ok_res = exec_cb(1, adapter.MODE_PRESET, 18.84045, -99.23625, preset_modules)
    ok_alert, ok_fig = ok_res[0], ok_res[1]
    assert ok_alert.props["color"] == "success"
    assert len(ok_fig.data) == 1
    assert ok_fig.data[0]["x"] == [0.0, 30.12, 37.85]
    assert ok_fig.data[0]["y"] == [8.65, 8.3, 0.0]


def _make_stub_test_xlsx_b64() -> str:
    import base64
    import io
    import zipfile
    from xml.sax.saxutils import escape

    from sunergy.iv import simulate_iv_for_correction
    from sunergy.measurements import INFO_LEGACY_COLUMNS
    from sunergy.plate import build_preset_plate

    placa = build_preset_plate()
    sheets: list[tuple[str, list[list[object]]]] = []
    info_rows: list[list[object]] = [[*INFO_LEGACY_COLUMNS, "Module"]]
    for idx in (1, 2):
        sheet_name = f"IV{idx}"
        irrad = 850.0 + idx * 40.0
        temp_c = 40.0 + idx * 2.0
        sim = simulate_iv_for_correction(
            placa, irradiance_w_m2=irrad, cell_temperature_c=temp_c, point_count=60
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
                "MOD-M2",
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
    return base64.b64encode(buf.getvalue()).decode("ascii")


def test_toggle_s6_second_module_panels_and_ci_second_book_upload(
    dash_ui_bundle: SimpleNamespace,
) -> None:
    """S6 M2 panels appear only for 2 modules + VE/CI; M2 book upload manages store & dropdown."""
    app = dash_ui_bundle.app.create_app()
    toggle_m2 = app.callbacks["ve-second-module-panel"]
    upload_m2 = app.callbacks["ci-second-book-store"]
    one_mod = adapter.build_preset_module_view().modules
    two_mods = [one_mod[0], one_mod[0]]

    assert toggle_m2("PE", one_mod) == ({"display": "none"}, {"display": "none"})
    assert toggle_m2("VE", one_mod) == ({"display": "none"}, {"display": "none"})
    assert toggle_m2("CI", one_mod) == ({"display": "none"}, {"display": "none"})
    assert toggle_m2("PE", two_mods) == ({"display": "none"}, {"display": "none"})
    assert toggle_m2("VE", two_mods) == ({"display": "block"}, {"display": "none"})
    assert toggle_m2("CI", two_mods) == ({"display": "none"}, {"display": "block"})

    xlsx_uri = (
        "data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,"
        + _make_stub_test_xlsx_b64()
    )
    store_ok, alert_ok, preview_ok, opts_ok, val_ok, dis_ok = upload_m2(
        xlsx_uri, 0, "m2.xlsx", None, None
    )
    assert store_ok is not None and store_ok["curve_sheet_names"] == ["IV1", "IV2"]
    assert alert_ok.props["color"] == "success"
    assert "ci-second-book-preview-table" in _collect_components_by_id(preview_ok)
    assert opts_ok == [{"label": "IV1", "value": "IV1"}, {"label": "IV2", "value": "IV2"}]
    assert val_ok == "IV1"
    assert dis_ok is False

    store_bad, alert_bad, preview_bad, opts_bad, val_bad, dis_bad = upload_m2(
        "not-an-xlsx", 0, "bad.xlsx", store_ok, "IV2"
    )
    assert store_bad is None
    assert alert_bad.props["color"] == "danger"
    assert preview_bad.children is None
    assert (opts_bad, val_bad, dis_bad) == ([], None, True)

    store_clr, alert_clr, _, opts_clr, val_clr, dis_clr = upload_m2(
        None, 1, "m2.xlsx", store_ok, "IV2"
    )
    assert store_clr is None
    assert alert_clr.props["color"] == "secondary"
    assert (opts_clr, val_clr, dis_clr) == ([], None, True)
