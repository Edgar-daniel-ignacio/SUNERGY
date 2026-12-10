"""Dash layout and pure view builders for the SUNERGY F3-002 interface."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import dash_bootstrap_components as dbc
import dash_leaflet as dl
import plotly.graph_objects as go
from dash import dash_table, dcc, html
from plotly.subplots import make_subplots

from frontend_dash.adapter import (
    CELL_TYPE_OPTIONS,
    DEFAULT_FAIMAN_U0_W_M2_K,
    DEFAULT_FAIMAN_U1_W_M2_K_PER_M_S,
    DEFAULT_NOCT_C,
    DEFAULT_POA_ORIENTATION,
    DEFAULT_SANDIA_MOUNTING,
    DEFAULT_SITE,
    DEFAULT_VE_GRID_ROWS,
    LEGACY_VE_GAMMA_DEFAULT,
    MODE_CEC,
    MODE_MANUAL,
    MODE_PRESET,
    NSRDB_SY_INTERVAL_OPTIONS,
    NSRDB_SY_YEAR_OPTIONS,
    POA_MODE_AUTO,
    POA_MODE_EXPLICIT,
    SANDIA_MOUNTING_OPTIONS,
    SY_INTERVAL_OPTIONS,
    WEATHER_SOURCE_CSV,
    WEATHER_SOURCE_NSRDB,
    BackendStatusView,
    CecCatalogRowView,
    CecFilterOptions,
    MeasurementBookUploadView,
    PipelineExecutionResult,
    PlateViewResult,
    WeatherUploadView,
    build_preset_module_view,
    check_weather_mode_compatibility,
    get_backend_status,
    get_cec_catalog_bundle,
    search_cec_catalog,
)

EMPTY_MANUAL_MODULE: dict[str, Any] = {
    "p_max_w": None,
    "v_mp_v": None,
    "i_mp_a": None,
    "v_oc_v": None,
    "i_sc_a": None,
    "alpha_sc_percent_per_c": None,
    "beta_voc_percent_per_c": None,
    "gamma_pmp_percent_per_c": None,
    "cells_in_series": None,
    "temp_ref_c": None,
    "cell_type": None,
    "noct_c": None,
}

C06_FIELD_LABELS: tuple[tuple[str, str], ...] = (
    ("Pmax", "Pmax [W]"),
    ("Vmax60", "Vmax60 [V]"),
    ("Imax", "Imax [A]"),
    ("Voc", "Voc [V]"),
    ("Isc", "Isc [A]"),
    ("alpha", "alpha [%/°C]"),
    ("beta", "beta [%/°C]"),
    ("deltha", "deltha [%/°C]"),
    ("cells_in_series", "cells_in_series"),
    ("temp_ref", "temp_ref [°C]"),
    ("cell_type", "cell_type"),
    ("A", "A [m²]"),
    ("Boltzmann", "Boltzmann [J/K]"),
    ("Elementary_charge", "Elementary_charge [C]"),
)

CEC_TABLE_COLUMNS: list[dict[str, str]] = [
    {"name": "#", "id": "row_index"},
    {"name": "Fabricante", "id": "manufacturer"},
    {"name": "Modelo", "id": "model_number"},
    {"name": "Pmax [W]", "id": "nameplate_pmax_w"},
    {"name": "Vpmax [V]", "id": "nameplate_vpmax_v"},
    {"name": "Ipmax [A]", "id": "nameplate_ipmax_a"},
    {"name": "Voc [V]", "id": "nameplate_voc_v"},
    {"name": "Isc [A]", "id": "nameplate_isc_a"},
    {"name": "αIsc [%/°C]", "id": "alpha_isc_percent_per_c"},
    {"name": "βVoc [%/°C]", "id": "beta_voc_percent_per_c"},
    {"name": "γPmax [%/°C]", "id": "gamma_pmp_percent_per_c"},
    {"name": "N_s", "id": "n_s"},
    {"name": "Average NOCT [°C]", "id": "average_noct_c"},
    {"name": "CellType", "id": "technology"},
]

TAB_STYLE: dict[str, str] = {
    "backgroundColor": "#2b3035",
    "color": "#dee2e6",
    "border": "1px solid #495057",
    "padding": "10px 14px",
}

TAB_SELECTED_STYLE: dict[str, str] = {
    "backgroundColor": "#375a7f",
    "color": "#ffffff",
    "border": "1px solid #375a7f",
    "fontWeight": "bold",
    "padding": "10px 14px",
}

UPLOAD_BOX_STYLE: dict[str, str] = {
    "width": "100%",
    "minHeight": "56px",
    "lineHeight": "56px",
    "borderWidth": "1px",
    "borderStyle": "dashed",
    "borderRadius": "6px",
    "textAlign": "center",
    "backgroundColor": "#23272b",
    "color": "#dee2e6",
    "cursor": "pointer",
    "padding": "0 12px",
}

_TABLE_HEADER_STYLE: dict[str, str] = {
    "backgroundColor": "#1f2428",
    "color": "#f8f9fa",
    "fontWeight": "bold",
    "border": "1px solid #495057",
}

_TABLE_CELL_STYLE: dict[str, str] = {
    "backgroundColor": "#2b3035",
    "color": "#f8f9fa",
    "border": "1px solid #495057",
    "textAlign": "left",
    "padding": "6px 8px",
    "fontSize": "12px",
}


def _make_readonly_datatable(
    table_id: str,
    columns: Sequence[str],
    rows: Sequence[Mapping[str, Any]],
    *,
    page_size: int = 12,
) -> dash_table.DataTable:
    return dash_table.DataTable(
        id=table_id,
        columns=[{"name": str(col), "id": str(col)} for col in columns],
        data=[dict(row) for row in rows],
        page_action="native",
        page_size=page_size,
        style_table={"overflowX": "auto"},
        style_header=_TABLE_HEADER_STYLE,
        style_cell=_TABLE_CELL_STYLE,
    )


def build_backend_status_alert(status: BackendStatusView) -> dbc.Alert:
    """Render backend capability and F3-001 availability status banner."""
    models = ", ".join(status.compatibility_models) if status.compatibility_models else "ninguno"
    if status.f3_001_available:
        return dbc.Alert(
            [
                html.Strong("Backend conectado (F3-001 disponible): "),
                html.Span(
                    f"health={status.health_status}, version={status.version}, "
                    f"legacy_reproduction={status.legacy_reproduction}, modelos=[{models}]."
                ),
            ],
            color="success",
            className="mb-3",
        )
    return dbc.Alert(
        [
            html.Strong("F3-001 no disponible (pipeline extremo a extremo pendiente): "),
            html.Span(
                f"{status.f3_001_reason} "
                f"(health={status.health_status}, version={status.version}, "
                f"module_iv={status.module_iv}, legacy_reproduction={status.legacy_reproduction}, "
                f"modelos=[{models}])."
            ),
        ],
        color="warning",
        className="mb-3",
    )


def build_c06_table_component(plate_result: PlateViewResult) -> html.Div:
    """Render validated 14-key C-06 module table(s) or explicit validation error."""
    if not plate_result.ok or not plate_result.modules:
        message = plate_result.error or "No hay placa C-06 válida para el modo activo."
        return html.Div(dbc.Alert(message, color="warning", className="mb-0"))

    header_cells = [html.Th("Campo C-06"), html.Th("Etiqueta")] + [
        html.Th(f"Módulo {idx + 1}") for idx in range(len(plate_result.modules))
    ]
    body_rows = []
    for key, label in C06_FIELD_LABELS:
        row_cells = [html.Td(html.Code(key)), html.Td(label)]
        for module in plate_result.modules:
            value = module.get(key, "—")
            row_cells.append(html.Td(str(value)))
        body_rows.append(html.Tr(row_cells))

    meta_badges: list[Any] = []
    for idx, meta in enumerate(plate_result.metadata):
        parts = [f"{k}={v}" for k, v in meta.items() if v is not None]
        if parts:
            meta_badges.append(
                dbc.Badge(
                    f"Módulo {idx + 1}: " + ", ".join(parts),
                    color="secondary",
                    className="me-2 mb-2",
                )
            )

    return html.Div(
        [
            html.Div(meta_badges) if meta_badges else html.Div(),
            dbc.Table(
                [html.Thead(html.Tr(header_cells)), html.Tbody(body_rows)],
                bordered=True,
                color="dark",
                hover=True,
                responsive=True,
                size="sm",
                className="mb-0",
            ),
        ]
    )


def build_preset_summary(preset_view: PlateViewResult) -> html.Div:
    """Render Prueba(Temixco) S0 preset summary without duplicating formulas."""
    if not preset_view.ok or not preset_view.modules:
        return html.Div(
            dbc.Alert(
                preset_view.error or "No se pudo construir Prueba(Temixco).",
                color="danger",
            )
        )
    faiman = preset_view.faiman_defaults or {}
    u0 = faiman.get("u0_w_m2_k", "—")
    u1 = faiman.get("u1_w_m2_k_per_m_s", "—")
    noct = preset_view.noct_c if preset_view.noct_c is not None else "—"
    return html.Div(
        [
            dbc.Alert(
                [
                    html.Strong("Preset activo: Prueba(Temixco) — "),
                    html.Span(f"Faiman U_0={u0} W/m²K, U_1={u1} W/(m²·K·m/s), NOCT={noct} °C."),
                ],
                color="info",
                className="mb-3",
            ),
            build_c06_table_component(preset_view),
        ]
    )


def build_cec_match_summary(displayed_count: int, total_matched: int) -> html.Div:
    """Render CEC search match counter."""
    return html.Div(
        f"Mostrando {displayed_count} de {total_matched} filas coincidentes (límite 100).",
        className="text-muted small mb-2",
    )


def build_cec_selection_summary(
    selected_rows: Sequence[Mapping[str, Any]],
    plate_result: PlateViewResult | None = None,
) -> html.Div:
    """Render 0/1/2 selected CEC modules or explicit >2 selection error."""
    count = len(selected_rows)
    if count == 0:
        return html.Div(
            dbc.Alert(
                "Selecciona 1 o 2 módulos en la tabla CEC para construir su placa C-06.",
                color="secondary",
                className="mb-0",
            )
        )
    if count > 2:
        return html.Div(
            dbc.Alert(
                f"Error de selección CEC: máximo 2 módulos permitidos por corrida "
                f"(seleccionaste {count}). Deselecciona los sobrantes.",
                color="danger",
                className="mb-0",
            )
        )
    if plate_result is None or not plate_result.ok:
        return html.Div(
            dbc.Alert(
                (plate_result.error if plate_result else None)
                or "No se pudieron validar las filas CEC seleccionadas.",
                color="danger",
                className="mb-0",
            )
        )
    return html.Div(
        [
            dbc.Alert(
                f"Módulos CEC seleccionados: {count} "
                "(Average NOCT asignado a temp_ref según IN-02).",
                color="success",
                className="mb-2",
            ),
            build_c06_table_component(plate_result),
        ]
    )


def build_weather_status_components(
    weather_store: Mapping[str, Any] | WeatherUploadView | None,
    *,
    weather_mode: str = "tmy",
    sy_interval_minutes: int | None = None,
    error_message: str | None = None,
) -> tuple[Any, Any]:
    """Render S1 climate upload validation alert and preview table."""
    if error_message:
        return (
            dbc.Alert(error_message, color="danger", className="mb-2"),
            html.Div(),
        )
    if not weather_store:
        return (
            dbc.Alert(
                "Sin datos climáticos en memoria. Descarga desde NREL/NSRDB (principal) o carga un "
                "archivo CSV (alternativo); no se cargan fixtures automáticamente en runtime.",
                color="secondary",
                className="mb-2",
            ),
            html.Div(),
        )

    data = (
        weather_store.model_dump()
        if isinstance(weather_store, WeatherUploadView)
        else dict(weather_store)
    )
    row_count = int(data.get("row_count", 0))
    mode_lit = "sy" if weather_mode == "sy" else "tmy"
    compatible, mode_notice = check_weather_mode_compatibility(
        row_count, mode_lit, sy_interval_minutes
    )
    source_kind = data.get("source") or "csv"
    filename = data.get("filename") or "clima.csv"
    years = data.get("years") or []
    years_txt = ", ".join(str(y) for y in years) if years else "—"
    columns = data.get("columns") or []
    preview_rows = data.get("preview_rows") or []
    meta = data.get("metadata") if isinstance(data.get("metadata"), Mapping) else {}
    loc_id = meta.get("Location ID")
    tz_val = meta.get("Time Zone")
    meta_suffix = (
        f" Ubicación NSRDB={loc_id}, TZ={tz_val}."
        if source_kind == "nsrdb" and loc_id is not None
        else ""
    )
    prefix_label = (
        f"Clima NREL/NSRDB ({filename}): "
        if source_kind == "nsrdb"
        else f"Clima cargado ({filename}): "
    )

    alert = dbc.Alert(
        [
            html.Strong(prefix_label),
            html.Span(f"{mode_notice} Años detectados: [{years_txt}].{meta_suffix}"),
        ],
        color="success" if compatible else "warning",
        className="mb-2",
    )
    preview = (
        html.Div(
            [
                html.Div(
                    f"Vista previa S1 (primeras {len(preview_rows)} de {row_count} filas):",
                    className="small text-muted mb-1",
                ),
                _make_readonly_datatable(
                    "weather-preview-table", columns, preview_rows, page_size=5
                ),
            ]
        )
        if columns and preview_rows
        else html.Div()
    )
    return alert, preview


_DEFAULT_BOOK_EMPTY_MESSAGE: str = (
    "Opcional: carga un libro .xlsx de mediciones I-V (hoja 'Info' + hojas de curvas) "
    "para usar método CI o corrección S7."
)

CI_SECOND_BOOK_EMPTY_MESSAGE: str = (
    "Requerido para CI con 2 módulos: carga un libro .xlsx con la curva medida del "
    "Módulo 2 (hoja 'Info' + hojas de curvas)."
)


def build_book_status_components(
    book_store: Mapping[str, Any] | MeasurementBookUploadView | None,
    *,
    error_message: str | None = None,
    table_id: str = "book-preview-table",
    empty_message: str = _DEFAULT_BOOK_EMPTY_MESSAGE,
) -> tuple[Any, Any]:
    """Render S6/S7 measurement workbook upload status and preview."""
    if error_message:
        return dbc.Alert(error_message, color="danger", className="mb-2"), html.Div()
    if not book_store:
        return (
            dbc.Alert(
                empty_message,
                color="secondary",
                className="mb-2",
            ),
            html.Div(),
        )
    data = (
        book_store.model_dump()
        if isinstance(book_store, MeasurementBookUploadView)
        else dict(book_store)
    )
    filename = data.get("filename") or "mediciones.xlsx"
    sha_prefix = str(data.get("sha256") or "")[:12]
    curve_count = int(data.get("curve_count", 0))
    identity = data.get("module_identity") or "no declarada en Info"
    preview_rows = data.get("preview_rows") or []

    alert = dbc.Alert(
        [
            html.Strong(f"Libro .xlsx cargado ({filename}): "),
            html.Span(f"{curve_count} curvas, identidad Info='{identity}', SHA-256={sha_prefix}…"),
        ],
        color="success",
        className="mb-2",
    )
    preview = (
        html.Div(
            [
                html.Div("Resumen hoja Info (primeras filas):", className="small text-muted mb-1"),
                _make_readonly_datatable(
                    table_id,
                    list(preview_rows[0].keys()),
                    preview_rows,
                    page_size=5,
                ),
            ]
        )
        if preview_rows
        else html.Div()
    )
    return alert, preview


def build_empty_iv_figure(
    message: str, *, title: str = "Curva I-V (sin datos simulados)"
) -> go.Figure:
    """Build an empty Plotly figure with an explicit status annotation."""
    fig = go.Figure()
    fig.update_layout(
        template="plotly_dark",
        title=title,
        xaxis_title="Voltaje [V]",
        yaxis_title="Corriente [A]",
        height=380,
        margin={"l": 50, "r": 30, "t": 50, "b": 50},
    )
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font={"size": 14, "color": "#f8f9fa"},
    )
    return fig


def build_iv_figure_from_payload(
    payload: dict[str, Any] | None,
    fallback_message: str,
) -> go.Figure:
    """Plot backend I-V curves when F3-001 returns them, otherwise return empty figure."""
    if not payload:
        return build_empty_iv_figure(fallback_message)

    curves = payload.get("curves")
    fig = go.Figure()
    plotted = False
    if isinstance(curves, list):
        for idx, curve in enumerate(curves):
            if not isinstance(curve, Mapping):
                continue
            voltage = curve.get("voltage_v")
            current = curve.get("current_a")
            if isinstance(voltage, list) and isinstance(current, list) and voltage and current:
                label = str(curve.get("label") or f"Módulo {idx + 1}")
                fig.add_trace(go.Scatter(x=voltage, y=current, mode="lines", name=label))
                plotted = True
    elif isinstance(payload.get("voltage_v"), list) and isinstance(payload.get("current_a"), list):
        voltage = payload["voltage_v"]
        current = payload["current_a"]
        if voltage and current:
            fig.add_trace(go.Scatter(x=voltage, y=current, mode="lines", name="Curva I-V"))
            plotted = True

    if not plotted:
        return build_empty_iv_figure(fallback_message)

    iv_method = payload.get("iv_method") or "I-V"
    fig.update_layout(
        template="plotly_dark",
        title=f"Curvas I-V ({iv_method})",
        xaxis_title="Voltaje [V]",
        yaxis_title="Corriente [A]",
        height=380,
        margin={"l": 50, "r": 30, "t": 50, "b": 50},
    )
    return fig


def build_pipeline_status_alert(result: PipelineExecutionResult) -> dbc.Alert:
    """Render PipelineExecutionResult status without hiding errors or unavailability."""
    if result.status == "ok" and result.available:
        stages = " → ".join((result.payload or {}).get("executed_stages") or [])
        suffix = f" Etapas: [{stages}]." if stages else ""
        return dbc.Alert(
            [html.Strong("Ejecución completada: "), html.Span(f"{result.message}{suffix}")],
            color="success",
            className="mb-2",
        )
    if result.status == "unavailable" or not result.available:
        code = f"[{result.error_code}] " if result.error_code else ""
        return dbc.Alert(
            [html.Strong(f"Pipeline no disponible {code}: "), html.Span(result.message)],
            color="warning",
            className="mb-2",
        )
    code = f"[{result.error_code}] " if result.error_code else ""
    return dbc.Alert(
        [html.Strong(f"Error en ejecución {code}: "), html.Span(result.message)],
        color="danger",
        className="mb-2",
    )


def build_s5_results_component(payload: Mapping[str, Any] | None) -> html.Div:
    """Render S5 extrema (PE-IV / PE-IV2) and curve condition tables."""
    if not payload or not isinstance(payload.get("s5"), Mapping):
        return html.Div(
            dbc.Alert(
                "Sin resultados S5 todavía. Ejecuta la simulación para ver extremos anuales "
                "y condiciones de curva.",
                color="secondary",
                className="mb-0",
            )
        )
    s5 = payload["s5"]
    comb = s5.get("active_combination", "—")
    summary_year = s5.get("summary_year")
    year_suffix = f" · Año {summary_year}" if summary_year is not None else ""
    blocks: list[Any] = [
        html.H6(
            f"S5 · Extremos anuales Módulo 1 (PE-IV · combinación {comb}{year_suffix})",
            className="mt-1",
        ),
        _make_readonly_datatable(
            "s5-extrema-primary-table",
            s5.get("extrema_primary_columns", []),
            s5.get("extrema_primary_rows", []),
            page_size=10,
        ),
        html.H6("S5 · Condiciones de curva I-V Módulo 1 (resume_IV)", className="mt-3"),
        _make_readonly_datatable(
            "s5-resume-primary-table",
            s5.get("resume_primary_columns", []),
            s5.get("resume_primary_rows", []),
            page_size=10,
        ),
    ]
    if s5.get("extrema_secondary_rows"):
        blocks.extend(
            [
                html.H6(f"S5 · Extremos anuales Módulo 2 (PE-IV2{year_suffix})", className="mt-3"),
                _make_readonly_datatable(
                    "s5-extrema-secondary-table",
                    s5.get("extrema_secondary_columns", []),
                    s5.get("extrema_secondary_rows", []),
                    page_size=10,
                ),
            ]
        )
    if s5.get("resume_secondary_rows"):
        blocks.extend(
            [
                html.H6("S5 · Condiciones de curva I-V Módulo 2 (resume_IV2)", className="mt-3"),
                _make_readonly_datatable(
                    "s5-resume-secondary-table",
                    s5.get("resume_secondary_columns", []),
                    s5.get("resume_secondary_rows", []),
                    page_size=10,
                ),
            ]
        )
    return html.Div(blocks)


def build_s6_tables_component(payload: Mapping[str, Any] | None) -> html.Div:
    """Render S6 PE/VE/CI numeric output tables for 1 or 2 modules."""
    if not payload or not payload.get("iv_table_primary_rows"):
        return html.Div(
            dbc.Alert(
                "Sin tabla S6 todavía. Ejecuta el pipeline para obtener errores PE, "
                "parámetros De Soto VE o tabla CI.",
                color="secondary",
                className="mb-0",
            )
        )
    method = payload.get("iv_method") or "S6"
    blocks: list[Any] = []
    if payload.get("ci_identity_warning"):
        blocks.append(
            dbc.Alert(str(payload["ci_identity_warning"]), color="warning", className="mb-2")
        )
    blocks.extend(
        [
            html.H6(f"S6 · Tabla principal ({method})", className="mt-1"),
            _make_readonly_datatable(
                "s6-iv-table-primary",
                payload.get("iv_table_primary_columns", []),
                payload.get("iv_table_primary_rows", []),
                page_size=10,
            ),
        ]
    )
    if payload.get("iv_table_secondary_rows"):
        blocks.extend(
            [
                html.H6(f"S6 · Tabla Módulo 2 ({method})", className="mt-3"),
                _make_readonly_datatable(
                    "s6-iv-table-secondary",
                    payload.get("iv_table_secondary_columns", []),
                    payload.get("iv_table_secondary_rows", []),
                    page_size=10,
                ),
            ]
        )
    return html.Div(blocks)


def build_s7_results_component(payload: Mapping[str, Any] | None) -> html.Div:
    """Render S7 M2/M2N correction curves, tables, R-04 identity badge, and Bootstrap."""
    if not payload or not isinstance(payload.get("s7"), Mapping):
        return html.Div(
            dbc.Alert(
                "S7 no ejecutado. Activa la corrección S7 con un libro .xlsx "
                "para ver M2/M2N y Bootstrap.",
                color="secondary",
                className="mb-0",
            )
        )
    s7 = payload["s7"]
    blocks: list[Any] = []
    id_val = s7.get("identity_validation")
    if isinstance(id_val, Mapping):
        warn = id_val.get("warning")
        mode = id_val.get("verification_mode")
        blocks.append(
            dbc.Alert(
                f"Identidad R-04: modo={mode}" + (f" — {warn}" if warn else ""),
                color="warning" if warn else "success",
                className="mb-2",
            )
        )

    s7_fig = build_iv_figure_from_payload(
        {"curves": s7.get("curves", []), "iv_method": f"S7 {s7.get('method', '')}"},
        "Sin curvas S7 corregidas.",
    )
    blocks.append(dcc.Graph(id="s7-corrected-iv-graph", figure=s7_fig))
    blocks.extend(
        [
            html.H6(
                f"S7 · Tabla de corrección ({s7.get('method')} · {s7.get('analysis_action')})",
                className="mt-2",
            ),
            _make_readonly_datatable(
                "s7-primary-table",
                s7.get("primary_table_columns", []),
                s7.get("primary_table_rows", []),
                page_size=10,
            ),
        ]
    )
    sel_table = s7.get("selected_table")
    if isinstance(sel_table, Mapping) and sel_table.get("rows"):
        blocks.extend(
            [
                html.H6(
                    f"S7 · Tabla comparativa seleccionada ({sel_table.get('selection')})",
                    className="mt-3",
                ),
                _make_readonly_datatable(
                    "s7-selected-table",
                    sel_table.get("columns", []),
                    sel_table.get("rows", []),
                    page_size=10,
                ),
            ]
        )

    boot = s7.get("bootstrap")
    if isinstance(boot, Mapping) and boot.get("enabled"):
        if boot.get("measured_comp_rows"):
            blocks.extend(
                [
                    html.H6("S7 · Comprobación Bootstrap (Medidos ±3 %)", className="mt-3"),
                    _make_readonly_datatable(
                        "s7-bootstrap-measured-comp",
                        boot.get("measured_comp_columns", []),
                        boot.get("measured_comp_rows", []),
                        page_size=10,
                    ),
                ]
            )
        if boot.get("simulated_comp_rows"):
            blocks.extend(
                [
                    html.H6("S7 · Comprobación Bootstrap (Simulados ±3 %)", className="mt-3"),
                    _make_readonly_datatable(
                        "s7-bootstrap-simulated-comp",
                        boot.get("simulated_comp_columns", []),
                        boot.get("simulated_comp_rows", []),
                        page_size=10,
                    ),
                ]
            )
    return html.Div(blocks)


_S8_COLUMN_UNITS: dict[str, str] = {
    "Poa_global": "W/m²",
    "Gamma_F": "V²",
    "Gamma_S": "V²",
    "Gamma_NOCT": "V²",
    "Isc0_F": "A",
    "Isc0_S": "A",
    "Isc0_NOCT": "A",
    "Imax_F": "A",
    "Imax_S": "A",
    "Imax_NOCT": "A",
    "Voc_F": "V",
    "Voc_S": "V",
    "Voc_NOCT": "V",
    "Vmax_F": "V",
    "Vmax_S": "V",
    "Vmax_NOCT": "V",
    "Pmax_F": "W",
    "Pmax_S": "W",
    "Pmax_NOCT": "W",
    "T_Feinman": "°C",
    "T_Sandia": "°C",
    "T_NOCT": "°C",
    "AF": "V",
    "AS": "V",
    "ANOCT": "V",
}
_S8_EXTRA_MODEL_COLORS: tuple[str, ...] = ("orange", "crimson", "cyan")


def _s8_axis_label(col_name: str) -> str:
    unit = _S8_COLUMN_UNITS.get(col_name)
    return f"{col_name} [{unit}]" if unit else col_name


def _build_s8_vi_figure(
    vi_models: Sequence[Mapping[str, Any]] | None,
    *,
    module_label: str,
    year_label: str,
    empty_message: str,
    empty_title: str,
) -> go.Figure:
    """Build legacy-aligned 5-trace (I, V) correlation plot with box marginal and peak markers."""
    active_models = [
        m
        for m in (vi_models or ())
        if m.get("isc0") and m.get("voc") and m.get("imax") and m.get("vmax")
    ]
    if not active_models:
        return build_empty_iv_figure(empty_message, title=empty_title)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.24, 0.76],
        vertical_spacing=0.02,
    )

    primary = active_models[0]
    p_suffix = str(primary["suffix"])
    p_isc0 = list(primary["isc0"])
    p_voc = list(primary["voc"])
    p_imax = list(primary["imax"])
    p_vmax = list(primary["vmax"])
    p_pmax = list(primary["pmax"])
    p_poa = list(primary["poa"])
    scatter_cls = go.Scattergl if len(p_isc0) > 1000 else go.Scatter

    max_pmax = max((float(v) for v in p_pmax if float(v) > 0.0), default=0.0)
    size_props: dict[str, Any] = (
        {
            "size": [max(float(v), 0.0) for v in p_pmax],
            "sizemode": "area",
            "sizeref": 2.0 * max_pmax / (18.0**2),
        }
        if max_pmax > 0.0
        else {"size": 5}
    )

    fig.add_trace(
        scatter_cls(
            x=p_isc0,
            y=p_voc,
            mode="markers",
            name=f"Isc0_{p_suffix} vs Voc_{p_suffix}",
            marker={
                "color": p_poa,
                "colorscale": "BuGn",
                "showscale": True,
                "colorbar": {"title": "Poa_global [W/m²]"},
                **size_props,
            },
        ),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Box(
            x=p_isc0,
            name=f"Isc0_{p_suffix}",
            showlegend=False,
            marker={"color": "rgb(102, 194, 164)"},
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        scatter_cls(
            x=p_imax,
            y=p_vmax,
            mode="markers",
            name=f"Imax_{p_suffix} vs Vmax_{p_suffix}",
            marker={
                "color": p_poa,
                "colorscale": "BuGn",
                "showscale": False,
                **size_props,
            },
        ),
        row=2,
        col=1,
    )

    pk = primary.get("peak_idx")
    if pk is not None:
        pk_i = int(pk)
        fig.add_trace(
            go.Scatter(
                x=[p_isc0[pk_i]],
                y=[p_voc[pk_i]],
                mode="markers+text",
                marker={"color": "blue", "size": 16, "symbol": "circle"},
                text=["Relacion <br> Voc y ISC"],
                textposition="bottom right",
                showlegend=False,
            ),
            row=2,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=[p_imax[pk_i]],
                y=[p_vmax[pk_i]],
                mode="markers+text",
                marker={"color": "blue", "size": 16, "symbol": "circle"},
                text=[f"Potencia Max:<br>{float(p_pmax[pk_i]):.2f} W"],
                textposition="bottom right",
                showlegend=False,
            ),
            row=2,
            col=1,
        )

    for extra_idx, extra in enumerate(active_models[1:]):
        color = _S8_EXTRA_MODEL_COLORS[extra_idx % len(_S8_EXTRA_MODEL_COLORS)]
        e_suffix = str(extra["suffix"])
        e_isc0 = list(extra["isc0"])
        e_voc = list(extra["voc"])
        e_imax = list(extra["imax"])
        e_vmax = list(extra["vmax"])
        e_pmax = list(extra["pmax"])
        e_cls = go.Scattergl if len(e_isc0) > 1000 else go.Scatter
        e_max_p = max((float(v) for v in e_pmax if float(v) > 0.0), default=0.0)
        e_size_props: dict[str, Any] = (
            {
                "size": [max(float(v), 0.0) for v in e_pmax],
                "sizemode": "area",
                "sizeref": 2.0 * e_max_p / (18.0**2),
            }
            if e_max_p > 0.0
            else {"size": 5}
        )
        fig.add_trace(
            e_cls(
                x=e_isc0,
                y=e_voc,
                mode="markers",
                name=f"Isc0_{e_suffix} vs Voc_{e_suffix}",
                marker={"color": color, "opacity": 0.65, **e_size_props},
            ),
            row=2,
            col=1,
        )
        fig.add_trace(
            e_cls(
                x=e_imax,
                y=e_vmax,
                mode="markers",
                name=f"Imax_{e_suffix} vs Vmax_{e_suffix}",
                marker={"color": color, **e_size_props},
            ),
            row=2,
            col=1,
        )
        e_pk = extra.get("peak_idx")
        if e_pk is not None:
            e_pk_i = int(e_pk)
            fig.add_trace(
                go.Scatter(
                    x=[e_isc0[e_pk_i]],
                    y=[e_voc[e_pk_i]],
                    mode="markers+text",
                    marker={"color": color, "size": 14, "symbol": "circle"},
                    text=[f"Relacion <br> Voc_{e_suffix} y ISC_{e_suffix}"],
                    textposition="bottom left",
                    showlegend=False,
                ),
                row=2,
                col=1,
            )
            fig.add_trace(
                go.Scatter(
                    x=[e_imax[e_pk_i]],
                    y=[e_vmax[e_pk_i]],
                    mode="markers+text",
                    marker={"color": color, "size": 14, "symbol": "circle"},
                    text=[f"Potencia Max {e_suffix}:<br>{float(e_pmax[e_pk_i]):.2f} W"],
                    textposition="bottom left",
                    showlegend=False,
                ),
                row=2,
                col=1,
            )

    suffixes = "/".join(str(m["suffix"]) for m in active_models)
    fig.update_layout(
        template="plotly_dark",
        title=f"S8 · Voltaje vs Corriente {module_label} ({suffixes} · {year_label})",
        height=380,
        margin={"l": 50, "r": 30, "t": 45, "b": 45},
    )
    fig.update_xaxes(title_text=f"Corriente (Isc0_{suffixes}, Imax_{suffixes}) [A]", row=2, col=1)
    fig.update_yaxes(title_text=f"Voltaje (Voc_{suffixes}, Vmax_{suffixes}) [V]", row=2, col=1)
    fig.update_yaxes(showticklabels=False, row=1, col=1)
    return fig


def build_s8_figures(
    filtered_s4: Mapping[str, Any] | None,
) -> tuple[go.Figure, go.Figure, go.Figure, go.Figure]:
    """Build S8 annual exploration figures (scatter, histogram, Volt-Corr 1 & 2) from S4 outputs."""
    if not filtered_s4 or not filtered_s4.get("ok"):
        msg = (
            str(filtered_s4.get("message"))
            if isinstance(filtered_s4, Mapping) and filtered_s4.get("message")
            else "Ejecuta el pipeline para explorar las series anuales S4/S8."
        )
        return (
            build_empty_iv_figure(msg, title="S8 · Serie anual (cluster-graph)"),
            build_empty_iv_figure(msg, title="S8 · Distribución (histogram_dist)"),
            build_empty_iv_figure(msg, title="S8 · Voltaje vs Corriente Módulo 1 (Volt-Corr)"),
            build_empty_iv_figure(msg, title="S8 · Voltaje vs Corriente Módulo 2 (Volt-Corr2)"),
        )

    raw_names = filtered_s4.get("column_names")
    if isinstance(raw_names, Sequence) and not isinstance(raw_names, str) and raw_names:
        col_names = [str(c) for c in raw_names]
    else:
        col_names = [str(filtered_s4["column_name"])]
    series_map = filtered_s4.get("series_by_column")
    if not isinstance(series_map, Mapping):
        series_map = {
            col_names[0]: {
                "times": filtered_s4.get("times") or [],
                "y1": filtered_s4.get("y1") or [],
                "times2": filtered_s4.get("times2"),
                "y2": filtered_s4.get("y2"),
                "hist_y1": filtered_s4.get("hist_y1") or [],
                "hist_y2": filtered_s4.get("hist_y2"),
            }
        }
    cols_title = ", ".join(col_names)
    cluster_yaxis = _s8_axis_label(col_names[0]) if len(col_names) == 1 else "Valores"

    cluster_traces: list[go.Scatter] = []
    for col_name in col_names:
        entry = series_map.get(col_name) or {}
        times = entry.get("times") or []
        y1 = entry.get("y1") or []
        times2 = entry.get("times2")
        y2 = entry.get("y2")
        if times and y1:
            cluster_traces.append(
                go.Scatter(
                    x=times, y=y1, mode="markers", name=f"Módulo 1 · {col_name}", marker={"size": 4}
                )
            )
        if isinstance(y2, list) and isinstance(times2, list) and times2 and y2:
            cluster_traces.append(
                go.Scatter(
                    x=times2,
                    y=y2,
                    mode="markers",
                    name=f"Módulo 2 · {col_name}",
                    marker={"size": 4},
                )
            )

    if cluster_traces:
        cluster_fig = go.Figure(data=cluster_traces)
        cluster_fig.update_layout(
            template="plotly_dark",
            title=f"S8 · Serie temporal anual ({cols_title})",
            xaxis_title="Fecha y hora (Time)",
            yaxis_title=cluster_yaxis,
            xaxis={"type": "date"},
            height=380,
            margin={"l": 50, "r": 30, "t": 45, "b": 45},
        )
    else:
        cluster_fig = build_empty_iv_figure(
            "Sin datos no nulos en el filtro seleccionado.",
            title=f"S8 · Serie temporal anual ({cols_title})",
        )

    hist_entries: list[tuple[str, list[Any], Any]] = []
    for col_name in col_names:
        entry = series_map.get(col_name) or {}
        hist_y1 = entry.get("hist_y1") or []
        hist_y2 = entry.get("hist_y2")
        has_hist_2 = isinstance(hist_y2, list) and bool(hist_y2)
        if hist_y1 or has_hist_2:
            hist_entries.append((col_name, list(hist_y1), hist_y2))

    if hist_entries:
        hist_fig = make_subplots(
            rows=2,
            cols=1,
            shared_xaxes=True,
            row_heights=[0.24, 0.76],
            vertical_spacing=0.02,
        )
        for col_name, hist_y1, hist_y2 in hist_entries:
            if hist_y1:
                m1_label = f"Módulo 1 · {col_name}" if isinstance(hist_y2, list) else col_name
                hist_fig.add_trace(
                    go.Histogram(x=hist_y1, name=m1_label, opacity=0.75),
                    row=2,
                    col=1,
                )
                hist_fig.add_trace(
                    go.Box(x=hist_y1, name=m1_label, showlegend=False),
                    row=1,
                    col=1,
                )
            if isinstance(hist_y2, list) and hist_y2:
                hist_fig.add_trace(
                    go.Histogram(x=hist_y2, name=f"Módulo 2 · {col_name}", opacity=0.65),
                    row=2,
                    col=1,
                )
                hist_fig.add_trace(
                    go.Box(x=hist_y2, name=f"Módulo 2 · {col_name}", showlegend=False),
                    row=1,
                    col=1,
                )
        hist_xaxis = _s8_axis_label(col_names[0]) if len(col_names) == 1 else "Valores"
        hist_fig.update_layout(
            template="plotly_dark",
            title=f"S8 · Histograma anual ({cols_title})",
            barmode="overlay",
            height=380,
            margin={"l": 50, "r": 30, "t": 45, "b": 45},
        )
        hist_fig.update_xaxes(title_text=hist_xaxis, row=2, col=1)
        hist_fig.update_yaxes(title_text="Frecuencia", row=2, col=1)
        hist_fig.update_yaxes(showticklabels=False, row=1, col=1)
    else:
        hist_fig = build_empty_iv_figure(
            "Sin datos no nulos en el filtro seleccionado.",
            title=f"S8 · Histograma anual ({cols_title})",
        )

    year_label = str(filtered_s4.get("vi_year_label") or "Todos")
    vi_models_1 = filtered_s4.get("vi_models_1")
    if vi_models_1 is None and filtered_s4.get("vi_v1") and filtered_s4.get("vi_i1"):
        vi_models_1 = [
            {
                "suffix": filtered_s4.get("vi_suffix") or "F",
                "isc0": filtered_s4.get("vi_i1") or [],
                "voc": filtered_s4.get("vi_v1") or [],
                "imax": filtered_s4.get("vi_i1") or [],
                "vmax": filtered_s4.get("vi_v1") or [],
                "pmax": [1.0] * len(filtered_s4.get("vi_i1") or []),
                "poa": [1.0] * len(filtered_s4.get("vi_i1") or []),
                "peak_idx": None,
            }
        ]
    vi1_fig = _build_s8_vi_figure(
        vi_models_1,
        module_label="Módulo 1",
        year_label=year_label,
        empty_message="Sin puntos V-I no nulos en el filtro seleccionado.",
        empty_title="S8 · Voltaje vs Corriente Módulo 1",
    )

    vi_models_2 = filtered_s4.get("vi_models_2")
    if (
        vi_models_2 is None
        and isinstance(filtered_s4.get("vi_v2"), list)
        and filtered_s4.get("vi_v2")
    ):
        vi_models_2 = [
            {
                "suffix": filtered_s4.get("vi_suffix") or "F",
                "isc0": filtered_s4.get("vi_i2") or [],
                "voc": filtered_s4.get("vi_v2") or [],
                "imax": filtered_s4.get("vi_i2") or [],
                "vmax": filtered_s4.get("vi_v2") or [],
                "pmax": [1.0] * len(filtered_s4.get("vi_i2") or []),
                "poa": [1.0] * len(filtered_s4.get("vi_i2") or []),
                "peak_idx": None,
            }
        ]
    vi2_fig = _build_s8_vi_figure(
        vi_models_2,
        module_label="Módulo 2",
        year_label=year_label,
        empty_message="Solo aplicable cuando se simulan 2 módulos CEC.",
        empty_title="S8 · Voltaje vs Corriente Módulo 2 (Volt-Corr2)",
    )

    return cluster_fig, hist_fig, vi1_fig, vi2_fig


def _manual_number_field(
    field_id: str,
    label: str,
    placeholder: str,
    *,
    step: str | int = "any",
    min_value: float | None = None,
) -> dbc.Col:
    return dbc.Col(
        [
            dbc.Label(label, html_for=field_id, className="small fw-semibold"),
            dbc.Input(
                id=field_id,
                type="number",
                value=None,
                placeholder=placeholder,
                step=step,
                min=min_value,
            ),
        ],
        md=4,
        sm=6,
        className="mb-3",
    )


def _build_manual_panel() -> html.Div:
    return html.Div(
        id="panel-manual",
        style={"display": "none"},
        children=[
            dbc.Alert(
                "Modo Introducir: todos los campos inician vacíos "
                "(sin valor por defecto de 250 W). "
                "Tus entradas persisten al cambiar de pestaña.",
                color="secondary",
                className="mb-3",
            ),
            dbc.Row(
                [
                    _manual_number_field("manual-pmax", "Pmax [W]", "Ej. 450", min_value=0),
                    _manual_number_field("manual-vmax", "Vmax / Vmp [V]", "Ej. 41.5", min_value=0),
                    _manual_number_field("manual-imax", "Imax / Imp [A]", "Ej. 10.85", min_value=0),
                    _manual_number_field("manual-voc", "Voc [V]", "Ej. 49.6", min_value=0),
                    _manual_number_field("manual-isc", "Isc [A]", "Ej. 11.45", min_value=0),
                    _manual_number_field(
                        "manual-alpha", "alpha Isc [%/°C]", "Rango [-1, 1], ej. 0.05"
                    ),
                    _manual_number_field(
                        "manual-beta", "beta Voc [%/°C]", "Rango [-1, 1], ej. -0.28"
                    ),
                    _manual_number_field(
                        "manual-gamma", "gamma / deltha Pmp [%/°C]", "Rango [-1, 1], ej. -0.35"
                    ),
                    _manual_number_field(
                        "manual-cs",
                        "Celdas en serie (N_s)",
                        "Entero > 0, ej. 72",
                        step=1,
                        min_value=1,
                    ),
                    _manual_number_field("manual-tref", "Temp. referencia [°C]", "Ej. 25"),
                    dbc.Col(
                        [
                            dbc.Label(
                                "Tipo de celda (cell_type)",
                                html_for="manual-cell-type",
                                className="small fw-semibold",
                            ),
                            dcc.Dropdown(
                                id="manual-cell-type",
                                options=[{"label": opt, "value": opt} for opt in CELL_TYPE_OPTIONS],
                                value=None,
                                placeholder="Selecciona tipo de celda...",
                                clearable=True,
                                style={"color": "#212529"},
                            ),
                        ],
                        md=4,
                        sm=6,
                        className="mb-3",
                    ),
                    _manual_number_field(
                        "manual-noct", "NOCT [°C] (opcional)", "> 20 °C, ej. 45", min_value=20.01
                    ),
                ]
            ),
            html.Div(id="manual-validation-alert"),
        ],
    )


def _build_cec_panel(
    cec_options: CecFilterOptions,
    initial_rows: Sequence[CecCatalogRowView],
    initial_total: int,
) -> html.Div:
    row_dicts = [row.model_dump() for row in initial_rows]
    return html.Div(
        id="panel-cec",
        style={"display": "none"},
        children=[
            dbc.Alert(
                [
                    html.Strong("Catálogo CEC verificado: "),
                    html.Span(
                        f"{cec_options.total_valid_rows} filas válidas, "
                        f"{cec_options.rejected_rows} rechazadas "
                        f"({cec_options.thin_film_rejected_count} con tecnología 'Thin Film' "
                        f"rechazadas explícitamente sin suponer equivalencia). "
                        f"SHA-256: {cec_options.catalog_sha256[:12]}…"
                    ),
                ],
                color="info",
                className="mb-3",
            ),
            dbc.Row(
                [
                    dbc.Col(
                        [
                            dbc.Label("Fabricante", className="small fw-semibold"),
                            dcc.Dropdown(
                                id="cec-filter-manufacturer",
                                options=[
                                    {"label": m, "value": m} for m in cec_options.manufacturers
                                ],
                                value=[],
                                multi=True,
                                placeholder="Todos los fabricantes...",
                                style={"color": "#212529"},
                            ),
                        ],
                        md=4,
                        className="mb-2",
                    ),
                    dbc.Col(
                        [
                            dbc.Label("Modelo", className="small fw-semibold"),
                            dcc.Dropdown(
                                id="cec-filter-model",
                                options=[{"label": m, "value": m} for m in cec_options.models],
                                value=[],
                                multi=True,
                                placeholder="Todos los modelos...",
                                style={"color": "#212529"},
                            ),
                        ],
                        md=4,
                        className="mb-2",
                    ),
                    dbc.Col(
                        [
                            dbc.Label("Pmax [W]", className="small fw-semibold"),
                            dcc.Dropdown(
                                id="cec-filter-pmax",
                                options=[
                                    {"label": f"{p:g} W", "value": p}
                                    for p in cec_options.p_max_values
                                ],
                                value=[],
                                multi=True,
                                placeholder="Todas las potencias...",
                                style={"color": "#212529"},
                            ),
                        ],
                        md=4,
                        className="mb-2",
                    ),
                ],
                className="mb-2",
            ),
            html.Div(
                id="cec-match-summary",
                children=build_cec_match_summary(len(row_dicts), initial_total),
            ),
            dash_table.DataTable(
                id="cec-catalog-table",
                columns=CEC_TABLE_COLUMNS,
                data=row_dicts,
                row_selectable="multi",
                selected_rows=[],
                page_action="native",
                page_size=12,
                style_table={"overflowX": "auto"},
                style_header=_TABLE_HEADER_STYLE,
                style_cell=_TABLE_CELL_STYLE,
                style_data_conditional=[
                    {
                        "if": {"state": "selected"},
                        "backgroundColor": "#375a7f",
                        "color": "#ffffff",
                    }
                ],
            ),
            html.Div(
                id="cec-selection-summary",
                className="mt-3",
                children=build_cec_selection_summary([]),
            ),
        ],
    )


def _build_weather_card() -> dbc.Card:
    init_alert, init_preview = build_weather_status_components(None)
    nsrdb_intervals_txt = "/".join(str(m) for m in NSRDB_SY_INTERVAL_OPTIONS)
    return dbc.Card(
        [
            dbc.CardHeader("S1 · Adquisición y entrada climática en memoria (NREL/NSRDB o CSV)"),
            dbc.CardBody(
                [
                    dbc.Row(
                        [
                            dbc.Col(
                                [
                                    dbc.Label(
                                        "Tipo de serie (Tipo_A)", className="small fw-semibold"
                                    ),
                                    dcc.RadioItems(
                                        id="weather-mode-radio",
                                        options=[
                                            {
                                                "label": " TMY (Año típico, 60 min · 8,760 h)",
                                                "value": "tmy",
                                            },
                                            {
                                                "label": (
                                                    f" SY (Año específico · NREL "
                                                    f"{nsrdb_intervals_txt}m; CSV 60/30/15/5m)"
                                                ),
                                                "value": "sy",
                                            },
                                        ],
                                        value="tmy",
                                        className="small",
                                        labelStyle={"display": "block", "marginBottom": "4px"},
                                    ),
                                ],
                                md=6,
                            ),
                            dbc.Col(
                                html.Div(
                                    id="sy-options-panel",
                                    style={"display": "none"},
                                    children=[
                                        dbc.Label(
                                            "Años SY (Years_Selected · consecutivos para NREL)",
                                            html_for="sy-years-dropdown",
                                            className="small fw-semibold",
                                        ),
                                        dcc.Dropdown(
                                            id="sy-years-dropdown",
                                            options=[
                                                {"label": str(y), "value": y}
                                                for y in NSRDB_SY_YEAR_OPTIONS
                                            ],
                                            value=[],
                                            multi=True,
                                            placeholder="Selecciona año(s) SY (ej. 2020)...",
                                            style={"color": "#212529"},
                                            className="mb-2",
                                        ),
                                        dbc.Label(
                                            "Paso temporal SY [min] (Diferencial de tiempo)",
                                            html_for="sy-interval-dropdown",
                                            className="small fw-semibold",
                                        ),
                                        dcc.Dropdown(
                                            id="sy-interval-dropdown",
                                            options=[
                                                {
                                                    "label": "Detección automática (NREL: 60 min)",
                                                    "value": "auto",
                                                },
                                                *[
                                                    {"label": f"{m} min", "value": m}
                                                    for m in SY_INTERVAL_OPTIONS
                                                ],
                                            ],
                                            value="auto",
                                            clearable=False,
                                            style={"color": "#212529"},
                                        ),
                                        html.Div(
                                            (
                                                "NREL PSM4 GOES Aggregated admite "
                                                f"{nsrdb_intervals_txt} min; "
                                                "CSV admite 60/30/15/5 min."
                                            ),
                                            className="text-muted small mt-1",
                                        ),
                                    ],
                                ),
                                md=6,
                            ),
                        ],
                        className="mb-3",
                    ),
                    dbc.Row(
                        [
                            dbc.Col(
                                [
                                    dbc.Label(
                                        "Origen climático S1",
                                        className="small fw-semibold",
                                    ),
                                    dcc.RadioItems(
                                        id="weather-source-radio",
                                        options=[
                                            {
                                                "label": (
                                                    " NREL / NSRDB PSM4 GOES (principal · "
                                                    "developer.nlr.gov)"
                                                ),
                                                "value": WEATHER_SOURCE_NSRDB,
                                            },
                                            {
                                                "label": " Archivo CSV local (alternativo)",
                                                "value": WEATHER_SOURCE_CSV,
                                            },
                                        ],
                                        value=WEATHER_SOURCE_NSRDB,
                                        className="small",
                                        labelStyle={"display": "block", "marginBottom": "4px"},
                                    ),
                                ],
                                md=12,
                            )
                        ],
                        className="mb-2",
                    ),
                    dbc.Row(
                        [
                            dbc.Col(
                                [
                                    html.Div(
                                        id="weather-nsrdb-panel",
                                        style={"display": "block"},
                                        children=[
                                            dbc.Button(
                                                "Descargar clima NREL/NSRDB",
                                                id="weather-nsrdb-btn",
                                                color="primary",
                                                className="w-100",
                                                n_clicks=0,
                                            ),
                                            html.Div(
                                                "Usa credenciales NREL_API_KEY y NREL_API_EMAIL "
                                                "del entorno del servidor (no se solicitan ni "
                                                "imprimen en navegador) y las coordenadas S0.",
                                                className="text-muted small mt-1",
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        id="weather-csv-panel",
                                        style={"display": "none"},
                                        children=[
                                            dcc.Upload(
                                                id="weather-upload",
                                                children=html.Div(
                                                    "Arrastra o selecciona archivo CSV climático "
                                                    "(Time + 14 columnas S1)"
                                                ),
                                                multiple=False,
                                                accept=".csv,text/csv",
                                                style=UPLOAD_BOX_STYLE,
                                            ),
                                        ],
                                    ),
                                ],
                                md=9,
                                className="mb-2",
                            ),
                            dbc.Col(
                                dbc.Button(
                                    "Limpiar clima",
                                    id="weather-clear-btn",
                                    color="secondary",
                                    outline=True,
                                    className="w-100",
                                    n_clicks=0,
                                ),
                                md=3,
                                className="mb-2",
                            ),
                        ]
                    ),
                    html.Div(id="weather-validation-alert", children=init_alert),
                    html.Div(id="weather-preview-container", children=init_preview),
                ]
            ),
        ],
        className="mb-3",
    )


def _build_poa_and_thermal_card() -> dbc.Card:
    return dbc.Card(
        [
            dbc.CardHeader("S2 Orientación POA y S3 Modelos Térmicos"),
            dbc.CardBody(
                [
                    dbc.Label(
                        "S2 · Posicionamiento del módulo (Posicion_Mod)",
                        className="small fw-semibold",
                    ),
                    dcc.RadioItems(
                        id="poa-mode-radio",
                        options=[
                            {
                                "label": " Pos_i (Ideal/Automática: tilt = latitud, azimut = 180°)",
                                "value": POA_MODE_AUTO,
                            },
                            {
                                "label": " Pos_e (Explícita: tilt y azimut manuales)",
                                "value": POA_MODE_EXPLICIT,
                            },
                        ],
                        value=POA_MODE_AUTO,
                        className="small mb-2",
                        labelStyle={"display": "block", "marginBottom": "4px"},
                    ),
                    html.Div(
                        id="poa-explicit-panel",
                        style={"display": "none"},
                        children=[
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label("Inclinación tilt [°]", className="small"),
                                            dbc.Input(
                                                id="poa-tilt",
                                                type="number",
                                                value=float(DEFAULT_POA_ORIENTATION["tilt_deg"]),
                                                min=0,
                                                max=180,
                                                step="any",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label("Azimut [°]", className="small"),
                                            dbc.Input(
                                                id="poa-azimuth",
                                                type="number",
                                                value=float(DEFAULT_POA_ORIENTATION["azimuth_deg"]),
                                                min=0,
                                                max=360,
                                                step="any",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                ],
                                className="mb-3",
                            )
                        ],
                    ),
                    html.Hr(),
                    dbc.Label(
                        "S3 · Modelos térmicos activos (checklist-input, mínimo 1)",
                        className="small fw-semibold",
                    ),
                    dcc.Checklist(
                        id="thermal-models-checklist",
                        options=[
                            {"label": " 1 · Faiman", "value": 1},
                            {"label": " 2 · Sandia", "value": 2},
                            {"label": " 3 · NOCT", "value": 3},
                        ],
                        value=[1],
                        inline=True,
                        className="small mb-2",
                        inputStyle={"marginRight": "4px"},
                        labelStyle={"marginRight": "16px"},
                    ),
                    html.Div(
                        id="thermal-faiman-panel",
                        style={"display": "block"},
                        children=[
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label("Faiman U_0 [W/(m²·K)]", className="small"),
                                            dbc.Input(
                                                id="faiman-u0",
                                                type="number",
                                                value=DEFAULT_FAIMAN_U0_W_M2_K,
                                                min=0.0001,
                                                step="any",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label(
                                                "Faiman U_1 [W·s/(m³·K)]",
                                                className="small",
                                            ),
                                            dbc.Input(
                                                id="faiman-u1",
                                                type="number",
                                                value=DEFAULT_FAIMAN_U1_W_M2_K_PER_M_S,
                                                min=0.0001,
                                                step="any",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                ],
                                className="mb-2",
                            )
                        ],
                    ),
                    html.Div(
                        id="thermal-sandia-panel",
                        style={"display": "none"},
                        children=[
                            dbc.Label(
                                "Montaje Sandia (radio-sandia)", className="small fw-semibold"
                            ),
                            dcc.RadioItems(
                                id="sandia-mounting",
                                options=[
                                    {"label": f" {lbl}", "value": val}
                                    for val, lbl in SANDIA_MOUNTING_OPTIONS
                                ],
                                value=DEFAULT_SANDIA_MOUNTING,
                                className="small mb-2",
                                labelStyle={"display": "block"},
                            ),
                        ],
                    ),
                    html.Div(
                        id="thermal-noct-panel",
                        style={"display": "none"},
                        children=[
                            dbc.Label("NOCT nominal [°C] (> 20 °C)", className="small"),
                            dbc.Input(
                                id="noct-temp",
                                type="number",
                                value=DEFAULT_NOCT_C,
                                min=20.01,
                                step="any",
                            ),
                        ],
                    ),
                ]
            ),
        ],
        className="mb-3",
    )


def _build_s5_s6_s7_options_card() -> dbc.Card:
    init_book_alert, init_book_preview = build_book_status_components(None)
    init_second_book_alert, init_second_book_preview = build_book_status_components(
        None,
        table_id="ci-second-book-preview-table",
        empty_message=CI_SECOND_BOOK_EMPTY_MESSAGE,
    )
    return dbc.Card(
        [
            dbc.CardHeader("S5 Meses, S6 Método I-V, Libro .xlsx y S7 Corrección"),
            dbc.CardBody(
                [
                    dbc.Label(
                        "S5/PE · Año disponible SY (Year-Time-IV)",
                        html_for="s5-year-dropdown",
                        className="small fw-semibold",
                    ),
                    dcc.Dropdown(
                        id="s5-year-dropdown",
                        options=[],
                        value=None,
                        multi=False,
                        clearable=True,
                        disabled=True,
                        placeholder="Todos los años SY (no aplica en TMY)...",
                        style={"color": "#212529"},
                        className="mb-3",
                    ),
                    dbc.Label(
                        "S5 · Rango de meses para resumen/curvas PE (my-range-slider-IV)",
                        className="small fw-semibold",
                    ),
                    dcc.RangeSlider(
                        id="s5-months-slider",
                        min=1,
                        max=12,
                        step=1,
                        value=[1, 12],
                        marks={m: str(m) for m in range(1, 13)},
                        className="mb-3",
                    ),
                    html.Hr(),
                    dbc.Label(
                        "S6 · Método de curva I-V (IV-Method)", className="small fw-semibold"
                    ),
                    dcc.RadioItems(
                        id="iv-method-radio",
                        options=[
                            {"label": " PE · Prueba Estándar (extremos S5)", "value": "PE"},
                            {"label": " VE · Valores Específicos (rejilla G, T)", "value": "VE"},
                            {"label": " CI · Comparación con mediciones (.xlsx)", "value": "CI"},
                            {
                                "label": " module_iv · Vía general (501 no implementada)",
                                "value": "module_iv",
                            },
                        ],
                        value="PE",
                        className="small mb-2",
                        labelStyle={"display": "block", "marginBottom": "4px"},
                    ),
                    html.Div(
                        id="ve-options-panel",
                        style={"display": "none"},
                        children=[
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label("gamma_pmp VE [%/°C]", className="small"),
                                            dbc.Input(
                                                id="ve-gamma-input",
                                                type="number",
                                                value=LEGACY_VE_GAMMA_DEFAULT,
                                                step="any",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                    dbc.Col(
                                        dbc.Button(
                                            "Agregar fila (G, T)",
                                            id="ve-add-row-btn",
                                            color="secondary",
                                            size="sm",
                                            className="mt-4",
                                            n_clicks=0,
                                        ),
                                        md=6,
                                    ),
                                ],
                                className="mb-2",
                            ),
                            html.Div(
                                id="ve-second-module-panel",
                                style={"display": "none"},
                                children=[
                                    dbc.Row(
                                        [
                                            dbc.Col(
                                                [
                                                    dbc.Label(
                                                        "gamma_pmp VE Módulo 2 [%/°C]",
                                                        html_for="ve-second-gamma-input",
                                                        className="small",
                                                    ),
                                                    dbc.Input(
                                                        id="ve-second-gamma-input",
                                                        type="number",
                                                        value=LEGACY_VE_GAMMA_DEFAULT,
                                                        step="any",
                                                    ),
                                                ],
                                                md=6,
                                            ),
                                        ],
                                        className="mb-2",
                                    )
                                ],
                            ),
                            dash_table.DataTable(
                                id="ve-grid-table",
                                columns=[
                                    {
                                        "name": "Irradiancia [W/m²]",
                                        "id": "irradiancia",
                                        "type": "numeric",
                                    },
                                    {
                                        "name": "Temperatura [°C]",
                                        "id": "temperatura",
                                        "type": "numeric",
                                    },
                                ],
                                data=list(DEFAULT_VE_GRID_ROWS),
                                editable=True,
                                row_deletable=True,
                                style_table={"overflowX": "auto"},
                                style_header=_TABLE_HEADER_STYLE,
                                style_cell=_TABLE_CELL_STYLE,
                            ),
                        ],
                    ),
                    html.Div(
                        id="ci-options-panel",
                        style={"display": "none"},
                        children=[
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label("Irradiancia_IV [W/m²]", className="small"),
                                            dbc.Input(
                                                id="ci-irradiance",
                                                type="number",
                                                value=None,
                                                min=0.0001,
                                                step="any",
                                                placeholder="Ej. 900",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label("Temperatura_IV [°C]", className="small"),
                                            dbc.Input(
                                                id="ci-temperature",
                                                type="number",
                                                value=None,
                                                step="any",
                                                placeholder="Ej. 42",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                ],
                                className="mb-2",
                            ),
                            dbc.Input(
                                id="ci-plate-identity",
                                type="text",
                                value="",
                                placeholder="Identidad R-04 (opcional, ej. MOD-TEMIXCO-250)",
                                className="mb-2",
                            ),
                            dcc.Checklist(
                                id="ci-correction-check",
                                options=[
                                    {
                                        "label": (
                                            " Solicitar corrección dentro de CI "
                                            "(indisponibilidad B-10)"
                                        ),
                                        "value": 1,
                                    }
                                ],
                                value=[],
                                className="small mb-1",
                            ),
                            dcc.Checklist(
                                id="ci-user-confirm-check",
                                options=[
                                    {
                                        "label": (
                                            " Confirmar mismo módulo si hoja Info "
                                            "no tiene identidad (R-04)"
                                        ),
                                        "value": "confirm",
                                    }
                                ],
                                value=[],
                                className="small mb-2",
                            ),
                            html.Div(
                                id="ci-second-module-panel",
                                style={"display": "none"},
                                children=[
                                    dbc.Label(
                                        "S6 CI Módulo 2 · Libro .xlsx y hoja de curva medida",
                                        className="small fw-semibold mt-1",
                                    ),
                                    dbc.Row(
                                        [
                                            dbc.Col(
                                                dcc.Upload(
                                                    id="ci-second-book-upload",
                                                    children=html.Div(
                                                        "Arrastra o selecciona libro .xlsx M2"
                                                    ),
                                                    multiple=False,
                                                    accept=".xlsx",
                                                    style=UPLOAD_BOX_STYLE,
                                                ),
                                                md=9,
                                                className="mb-2",
                                            ),
                                            dbc.Col(
                                                dbc.Button(
                                                    "Limpiar libro M2",
                                                    id="ci-second-book-clear-btn",
                                                    color="secondary",
                                                    outline=True,
                                                    className="w-100 h-100",
                                                    n_clicks=0,
                                                ),
                                                md=3,
                                                className="mb-2",
                                            ),
                                        ]
                                    ),
                                    dbc.Label(
                                        "Hoja de curva medida Módulo 2 (IV_CI2)",
                                        html_for="ci-second-curve-dropdown",
                                        className="small",
                                    ),
                                    dcc.Dropdown(
                                        id="ci-second-curve-dropdown",
                                        options=[],
                                        value=None,
                                        clearable=False,
                                        disabled=True,
                                        placeholder="Selecciona hoja de curva M2...",
                                        style={"color": "#212529"},
                                        className="mb-2",
                                    ),
                                    html.Div(
                                        id="ci-second-book-validation-alert",
                                        children=init_second_book_alert,
                                    ),
                                    html.Div(
                                        id="ci-second-book-preview-container",
                                        children=init_second_book_preview,
                                    ),
                                ],
                            ),
                        ],
                    ),
                    html.Hr(),
                    dbc.Label(
                        "S6/S7 · Libro de mediciones (.xlsx en memoria)",
                        className="small fw-semibold",
                    ),
                    dbc.Row(
                        [
                            dbc.Col(
                                dcc.Upload(
                                    id="book-upload",
                                    children=html.Div(
                                        "Arrastra o selecciona libro .xlsx de mediciones"
                                    ),
                                    multiple=False,
                                    accept=".xlsx",
                                    style=UPLOAD_BOX_STYLE,
                                ),
                                md=9,
                                className="mb-2",
                            ),
                            dbc.Col(
                                dbc.Button(
                                    "Limpiar libro",
                                    id="book-clear-btn",
                                    color="secondary",
                                    outline=True,
                                    className="w-100 h-100",
                                    n_clicks=0,
                                ),
                                md=3,
                                className="mb-2",
                            ),
                        ]
                    ),
                    html.Div(id="book-validation-alert", children=init_book_alert),
                    html.Div(id="book-preview-container", children=init_book_preview),
                    html.Hr(),
                    dcc.Checklist(
                        id="s7-enabled-check",
                        options=[
                            {
                                "label": (" Activar etapa S7 (Corrección M2/M2N y Bootstrap)"),
                                "value": 1,
                            }
                        ],
                        value=[],
                        className="small fw-semibold mb-2",
                    ),
                    html.Div(
                        id="s7-options-panel",
                        style={"display": "none"},
                        children=[
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label("Módulo S7", className="small"),
                                            dcc.RadioItems(
                                                id="s7-module-slot",
                                                options=[
                                                    {"label": " Módulo 1", "value": 1},
                                                    {"label": " Módulo 2", "value": 2},
                                                ],
                                                value=1,
                                                inline=True,
                                                className="small",
                                            ),
                                        ],
                                        md=4,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label("Método (Tipo_d_Metodo)", className="small"),
                                            dcc.RadioItems(
                                                id="s7-method-radio",
                                                options=[
                                                    {"label": " M2", "value": "M2"},
                                                    {"label": " M2N", "value": "M2N"},
                                                ],
                                                value="M2",
                                                inline=True,
                                                className="small",
                                            ),
                                        ],
                                        md=4,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label("Modo (Tipo_d_Medicion)", className="small"),
                                            dcc.RadioItems(
                                                id="s7-measurement-mode",
                                                options=[
                                                    {"label": " Completos", "value": "Completos"},
                                                    {"label": " Promedio", "value": "Promedio"},
                                                ],
                                                value="Completos",
                                                inline=True,
                                                className="small",
                                            ),
                                        ],
                                        md=4,
                                    ),
                                ],
                                className="mb-2",
                            ),
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label(
                                                "Acción (Tipo_d_Analisis)", className="small"
                                            ),
                                            dcc.RadioItems(
                                                id="s7-analysis-action",
                                                options=[
                                                    {"label": " Medidos", "value": "Medidos"},
                                                    {"label": " Simulados", "value": "Simulados"},
                                                    {"label": " Simu_Med", "value": "Simu_Med"},
                                                ],
                                                value="Medidos",
                                                inline=True,
                                                className="small",
                                            ),
                                        ],
                                        md=7,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label(
                                                "Table_Selection (Simu_Med)", className="small"
                                            ),
                                            dcc.Dropdown(
                                                id="s7-table-selection",
                                                options=[
                                                    {"label": "Med_i", "value": "Med_i"},
                                                    {"label": "Sim_u", "value": "Sim_u"},
                                                    {
                                                        "label": "Med_i/Sim_u",
                                                        "value": "Med_i/Sim_u",
                                                    },
                                                ],
                                                value="Med_i/Sim_u",
                                                clearable=True,
                                                style={"color": "#212529"},
                                            ),
                                        ],
                                        md=5,
                                    ),
                                ],
                                className="mb-2",
                            ),
                            dbc.Input(
                                id="s7-plate-identity",
                                type="text",
                                value="",
                                placeholder="Identidad de placa R-04 para S7 (opcional)",
                                className="mb-2",
                            ),
                            dcc.Checklist(
                                id="s7-representative-check",
                                options=[
                                    {
                                        "label": (
                                            " Curva representativa y Bootstrap (Real_Average=1)"
                                        ),
                                        "value": 1,
                                    }
                                ],
                                value=[],
                                className="small mb-1",
                            ),
                            dcc.Checklist(
                                id="s7-require-identity-check",
                                options=[
                                    {
                                        "label": (" Exigir identidad estricta en hoja Info (R-04)"),
                                        "value": 1,
                                    }
                                ],
                                value=[],
                                className="small mb-1",
                            ),
                            dcc.Checklist(
                                id="s7-user-confirm-check",
                                options=[
                                    {
                                        "label": (
                                            " Confirmación de usuario si libro carece "
                                            "de identidad (R-04)"
                                        ),
                                        "value": "confirm",
                                    }
                                ],
                                value=[],
                                className="small",
                            ),
                        ],
                    ),
                ]
            ),
        ],
        className="mb-3",
    )


def _build_s8_card() -> dbc.Card:
    init_cluster, init_hist, init_vi1, init_vi2 = build_s8_figures(None)
    return dbc.Card(
        [
            dbc.CardHeader("S8 · Exploración de series eléctricas anuales (desde S4 en memoria)"),
            dbc.CardBody(
                [
                    dbc.Alert(
                        "Nota de cobertura S8: la captura independiente de pantalla legacy S8 "
                        "sigue pendiente; estas vistas proyectan las series reales devueltas "
                        "por S4 sin cálculos en UI.",
                        color="info",
                        className="mb-3",
                    ),
                    dbc.Row(
                        [
                            dbc.Col(
                                [
                                    dbc.Label("Años (Year-Time)", className="small fw-semibold"),
                                    dcc.Dropdown(
                                        id="s8-year-dropdown",
                                        options=[],
                                        value=[],
                                        multi=True,
                                        placeholder="Todos los años de S4...",
                                        style={"color": "#212529"},
                                    ),
                                ],
                                md=4,
                            ),
                            dbc.Col(
                                [
                                    dbc.Label(
                                        "Variable eléctrica (Column_Pe)",
                                        className="small fw-semibold",
                                    ),
                                    dcc.Dropdown(
                                        id="s8-column-dropdown",
                                        options=[],
                                        value=[],
                                        multi=True,
                                        placeholder="Selecciona variables S4...",
                                        style={"color": "#212529"},
                                    ),
                                ],
                                md=4,
                            ),
                            dbc.Col(
                                [
                                    dbc.Label(
                                        "Año V-I (Year-Time_h)", className="small fw-semibold"
                                    ),
                                    dcc.Dropdown(
                                        id="s8-vi-year-dropdown",
                                        options=[],
                                        value=None,
                                        placeholder="Año para V-I...",
                                        style={"color": "#212529"},
                                    ),
                                ],
                                md=4,
                            ),
                        ],
                        className="mb-3",
                    ),
                    dbc.Label("Rango de meses S8 (my-range-slider)", className="small fw-semibold"),
                    dcc.RangeSlider(
                        id="s8-month-slider",
                        min=1,
                        max=12,
                        step=1,
                        value=[1, 12],
                        marks={m: str(m) for m in range(1, 13)},
                        className="mb-3",
                    ),
                    dbc.Row(
                        [
                            dbc.Col(dcc.Graph(id="s8-cluster-graph", figure=init_cluster), lg=6),
                            dbc.Col(dcc.Graph(id="s8-histogram-graph", figure=init_hist), lg=6),
                        ],
                        className="mb-2",
                    ),
                    dbc.Row(
                        [
                            dbc.Col(dcc.Graph(id="s8-volt-corr-1", figure=init_vi1), lg=6),
                            dbc.Col(dcc.Graph(id="s8-volt-corr-2", figure=init_vi2), lg=6),
                        ]
                    ),
                ]
            ),
        ],
        className="mb-3",
    )


def build_layout(
    *,
    backend_status: BackendStatusView | None = None,
    preset_view: PlateViewResult | None = None,
    cec_options: CecFilterOptions | None = None,
    initial_cec_rows: Sequence[CecCatalogRowView] | None = None,
    initial_cec_total: int | None = None,
) -> html.Div:
    """Build the complete Dash layout for SUNERGY F3-002."""
    status = backend_status or get_backend_status()
    preset = preset_view or build_preset_module_view()
    if cec_options is None:
        _, cec_options = get_cec_catalog_bundle()
    if initial_cec_rows is None or initial_cec_total is None:
        initial_cec_rows, initial_cec_total = search_cec_catalog(limit=100)

    default_lat = float(DEFAULT_SITE["latitude_deg"])
    default_lon = float(DEFAULT_SITE["longitude_deg"])

    if status.f3_001_available:
        initial_pipeline_alert = dbc.Alert(
            "Pipeline F3-001 listo. Descarga clima NREL/NSRDB o carga un CSV S1 y presiona "
            "'Ejecutar simulación'.",
            color="info",
            className="mb-2",
        )
        initial_graph_msg = (
            "Descarga o carga clima S1 y presiona 'Ejecutar simulación' para obtener la curva I-V."
        )
    else:
        initial_pipeline_alert = dbc.Alert(
            [
                html.Strong("F3-001 no disponible: "),
                html.Span(status.f3_001_reason),
            ],
            color="warning",
            className="mb-2",
        )
        initial_graph_msg = (
            f"F3-001 no disponible ({status.f3_001_reason}). No se inventan resultados simulados."
        )

    return html.Div(
        [
            dcc.Store(id="manual-module-store", data=dict(EMPTY_MANUAL_MODULE)),
            dcc.Store(
                id="active-c06-store",
                data=preset.modules if preset.ok else [],
            ),
            dcc.Store(id="weather-data-store", data=None),
            dcc.Store(id="measurement-book-store", data=None),
            dcc.Store(id="ci-second-book-store", data=None),
            dcc.Store(id="s4-series-store", data=None),
            dbc.NavbarSimple(
                brand="SUNERGY",
                brand_href="#",
                color="primary",
                dark=True,
                fluid=True,
                className="mb-3",
                children=[
                    dbc.NavItem(dbc.NavLink("F3-002 · Flujo S0–S8", href="#", active=True)),
                ],
            ),
            dbc.Container(
                fluid=True,
                children=[
                    html.Div(
                        id="backend-status-banner",
                        children=build_backend_status_alert(status),
                    ),
                    dbc.Row(
                        [
                            dbc.Col(
                                dbc.Card(
                                    [
                                        dbc.CardHeader(
                                            "S0 · Sitio de simulación (Temixco por defecto)"
                                        ),
                                        dbc.CardBody(
                                            [
                                                dbc.Row(
                                                    [
                                                        dbc.Col(
                                                            [
                                                                dbc.Label(
                                                                    "Latitud [°]",
                                                                    html_for="site-latitude",
                                                                    className="small fw-semibold",
                                                                ),
                                                                dbc.Input(
                                                                    id="site-latitude",
                                                                    type="number",
                                                                    value=default_lat,
                                                                    step="any",
                                                                    min=-90,
                                                                    max=90,
                                                                ),
                                                            ],
                                                            md=6,
                                                            className="mb-2",
                                                        ),
                                                        dbc.Col(
                                                            [
                                                                dbc.Label(
                                                                    "Longitud [°]",
                                                                    html_for="site-longitude",
                                                                    className="small fw-semibold",
                                                                ),
                                                                dbc.Input(
                                                                    id="site-longitude",
                                                                    type="number",
                                                                    value=default_lon,
                                                                    step="any",
                                                                    min=-180,
                                                                    max=180,
                                                                ),
                                                            ],
                                                            md=6,
                                                            className="mb-2",
                                                        ),
                                                    ]
                                                ),
                                                html.Div(id="site-validation-alert"),
                                                dl.Map(
                                                    id="site-map",
                                                    center=[default_lat, default_lon],
                                                    zoom=13,
                                                    style={"width": "100%", "height": "300px"},
                                                    children=[
                                                        dl.TileLayer(),
                                                        dl.Marker(
                                                            id="site-marker",
                                                            position=[default_lat, default_lon],
                                                        ),
                                                    ],
                                                ),
                                            ]
                                        ),
                                    ],
                                    className="mb-3",
                                ),
                                lg=5,
                            ),
                            dbc.Col(
                                dbc.Card(
                                    [
                                        dbc.CardHeader(
                                            "S0 · Origen del módulo fotovoltaico (D-08)"
                                        ),
                                        dbc.CardBody(
                                            [
                                                dcc.Tabs(
                                                    id="module-mode-tabs",
                                                    value=MODE_PRESET,
                                                    className="mb-3",
                                                    children=[
                                                        dcc.Tab(
                                                            label="Por defecto: Prueba(Temixco)",
                                                            value=MODE_PRESET,
                                                            style=TAB_STYLE,
                                                            selected_style=TAB_SELECTED_STYLE,
                                                        ),
                                                        dcc.Tab(
                                                            label="Introducir",
                                                            value=MODE_MANUAL,
                                                            style=TAB_STYLE,
                                                            selected_style=TAB_SELECTED_STYLE,
                                                        ),
                                                        dcc.Tab(
                                                            label="Base de datos CEC",
                                                            value=MODE_CEC,
                                                            style=TAB_STYLE,
                                                            selected_style=TAB_SELECTED_STYLE,
                                                        ),
                                                    ],
                                                ),
                                                html.Div(
                                                    id="panel-preset",
                                                    style={"display": "block"},
                                                    children=[
                                                        html.Div(
                                                            id="preset-summary-container",
                                                            children=build_preset_summary(preset),
                                                        )
                                                    ],
                                                ),
                                                _build_manual_panel(),
                                                _build_cec_panel(
                                                    cec_options,
                                                    initial_cec_rows,
                                                    initial_cec_total,
                                                ),
                                            ]
                                        ),
                                    ],
                                    className="mb-3",
                                ),
                                lg=7,
                            ),
                        ]
                    ),
                    dbc.Row(
                        [
                            dbc.Col(_build_weather_card(), lg=6),
                            dbc.Col(_build_poa_and_thermal_card(), lg=6),
                        ]
                    ),
                    dbc.Row(
                        [
                            dbc.Col(
                                [
                                    dbc.Card(
                                        [
                                            dbc.CardHeader("Placa efectiva activa (Contrato C-06)"),
                                            dbc.CardBody(
                                                html.Div(
                                                    id="active-plate-c06-output",
                                                    children=build_c06_table_component(preset),
                                                )
                                            ),
                                        ],
                                        className="mb-3",
                                    ),
                                    _build_s5_s6_s7_options_card(),
                                ],
                                lg=5,
                            ),
                            dbc.Col(
                                [
                                    dbc.Card(
                                        [
                                            dbc.CardHeader(
                                                "Ejecución de pipeline y resultados S5–S7"
                                            ),
                                            dbc.CardBody(
                                                [
                                                    dbc.Button(
                                                        "Ejecutar simulación",
                                                        id="run-pipeline-btn",
                                                        color="primary",
                                                        n_clicks=0,
                                                        className="mb-3",
                                                    ),
                                                    html.Div(
                                                        id="pipeline-status-alert",
                                                        children=initial_pipeline_alert,
                                                    ),
                                                    dcc.Graph(
                                                        id="pipeline-iv-graph",
                                                        figure=build_empty_iv_figure(
                                                            initial_graph_msg
                                                        ),
                                                    ),
                                                    html.Hr(),
                                                    html.Div(
                                                        id="s6-tables-container",
                                                        children=build_s6_tables_component(None),
                                                    ),
                                                    html.Hr(),
                                                    html.Div(
                                                        id="s5-results-container",
                                                        children=build_s5_results_component(None),
                                                    ),
                                                    html.Hr(),
                                                    html.Div(
                                                        id="s7-results-container",
                                                        children=build_s7_results_component(None),
                                                    ),
                                                ]
                                            ),
                                        ],
                                        className="mb-3",
                                    ),
                                ],
                                lg=7,
                            ),
                        ]
                    ),
                    _build_s8_card(),
                ],
            ),
        ]
    )
