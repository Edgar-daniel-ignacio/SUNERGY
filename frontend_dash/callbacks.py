"""Dash callbacks and pure UI state helpers for SUNERGY F3-002."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import dash_bootstrap_components as dbc
from dash import Dash, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate
from pydantic import ValidationError

from frontend_dash.adapter import (
    LEGACY_VE_GAMMA_DEFAULT,
    MODE_CEC,
    MODE_MANUAL,
    MODE_PRESET,
    POA_MODE_EXPLICIT,
    USER_SAME_MODULE_CONFIRMATION,
    WEATHER_SOURCE_CSV,
    PipelineExecutionRequest,
    PlateViewResult,
    build_cec_modules_view,
    build_ci_second_curve_options,
    build_manual_module_view,
    build_preset_module_view,
    build_s5_year_options,
    build_thermal_profiles,
    decode_bytes_b64,
    download_nsrdb_weather_view,
    extract_second_measured_curve_from_book,
    filter_s4_series_for_s8,
    parse_measurement_book_upload,
    parse_weather_upload,
    run_end_to_end_pipeline,
    search_cec_catalog,
)
from frontend_dash.layout import (
    CI_SECOND_BOOK_EMPTY_MESSAGE,
    build_book_status_components,
    build_c06_table_component,
    build_cec_match_summary,
    build_cec_selection_summary,
    build_empty_iv_figure,
    build_iv_figure_from_payload,
    build_pipeline_status_alert,
    build_s5_results_component,
    build_s6_tables_component,
    build_s7_results_component,
    build_s8_figures,
    build_weather_status_components,
)

_MONTHS_1_TO_12: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)


def _clean_input_value(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        return None if stripped == "" else stripped
    return value


def _get_triggered_id() -> str | None:
    try:
        triggered = getattr(ctx, "triggered_id", None)
        return str(triggered) if triggered is not None else None
    except Exception:
        return None


def _normalize_sy_interval(raw_value: Any) -> int | None:
    if raw_value in (None, "", "auto"):
        return None
    return int(raw_value)


def _normalize_summary_year(raw_value: Any) -> int | None:
    if raw_value in (None, "", []):
        return None
    if isinstance(raw_value, bool) or (isinstance(raw_value, float) and not raw_value.is_integer()):
        raise ValueError("El año S5/PE (Year-Time-IV) debe ser un entero válido.")
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if not stripped:
            return None
        return int(stripped)
    return int(raw_value)


def _normalize_months_tuple(month_range: Sequence[int] | None) -> tuple[int, ...] | None:
    if not month_range or len(month_range) != 2:
        return None
    start_m = int(month_range[0])
    end_m = int(month_range[1])
    return tuple(m for m in _MONTHS_1_TO_12 if start_m <= m <= end_m)


def build_manual_payload(
    p_max_w: Any,
    v_mp_v: Any,
    i_mp_a: Any,
    v_oc_v: Any,
    i_sc_a: Any,
    alpha_sc_percent_per_c: Any,
    beta_voc_percent_per_c: Any,
    gamma_pmp_percent_per_c: Any,
    cells_in_series: Any,
    temp_ref_c: Any,
    cell_type: Any,
    noct_c: Any,
) -> dict[str, Any]:
    """Assemble the 12-field manual input dictionary without injecting hidden defaults."""
    return {
        "p_max_w": _clean_input_value(p_max_w),
        "v_mp_v": _clean_input_value(v_mp_v),
        "i_mp_a": _clean_input_value(i_mp_a),
        "v_oc_v": _clean_input_value(v_oc_v),
        "i_sc_a": _clean_input_value(i_sc_a),
        "alpha_sc_percent_per_c": _clean_input_value(alpha_sc_percent_per_c),
        "beta_voc_percent_per_c": _clean_input_value(beta_voc_percent_per_c),
        "gamma_pmp_percent_per_c": _clean_input_value(gamma_pmp_percent_per_c),
        "cells_in_series": _clean_input_value(cells_in_series),
        "temp_ref_c": _clean_input_value(temp_ref_c),
        "cell_type": _clean_input_value(cell_type),
        "noct_c": _clean_input_value(noct_c),
    }


def extract_selected_cec_rows(
    selected_indices: Sequence[int] | None,
    table_data: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Resolve DataTable selected row indices into validated row mappings."""
    if not selected_indices or not table_data:
        return []
    resolved: list[dict[str, Any]] = []
    row_count = len(table_data)
    for idx in selected_indices:
        if isinstance(idx, int) and 0 <= idx < row_count:
            resolved.append(dict(table_data[idx]))
    return resolved


def resolve_active_plate(
    mode: str | None,
    manual_data: Mapping[str, Any] | None,
    cec_selected_rows: Sequence[int] | None,
    cec_table_data: Sequence[Mapping[str, Any]] | None,
) -> PlateViewResult:
    """Delegate active S0 plate construction exclusively to frontend_dash.adapter."""
    if mode == MODE_PRESET:
        return build_preset_module_view()
    if mode == MODE_MANUAL:
        return build_manual_module_view(manual_data or {})
    if mode == MODE_CEC:
        rows = extract_selected_cec_rows(cec_selected_rows, cec_table_data)
        return build_cec_modules_view(rows)
    return PlateViewResult(
        ok=False,
        mode=str(mode or ""),
        modules=[],
        metadata=[],
        error=f"Modo de módulo no soportado: {mode!r}.",
    )


def register_callbacks(app: Dash) -> None:
    """Register all Dash callbacks for SUNERGY F3-002."""

    @app.callback(
        Output("panel-preset", "style"),
        Output("panel-manual", "style"),
        Output("panel-cec", "style"),
        Input("module-mode-tabs", "value"),
    )
    def toggle_mode_panels(
        mode: str | None,
    ) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
        show = {"display": "block"}
        hide = {"display": "none"}
        if mode == MODE_MANUAL:
            return hide, show, hide
        if mode == MODE_CEC:
            return hide, hide, show
        return show, hide, hide

    @app.callback(
        Output("site-map", "center"),
        Output("site-marker", "position"),
        Output("site-validation-alert", "children"),
        Input("site-latitude", "value"),
        Input("site-longitude", "value"),
    )
    def update_site_map(
        latitude: float | int | str | None,
        longitude: float | int | str | None,
    ) -> tuple[Any, Any, Any]:
        if latitude is None or longitude is None or latitude == "" or longitude == "":
            return (
                no_update,
                no_update,
                dbc.Alert(
                    "Ingresa latitud y longitud válidas para actualizar el mapa.",
                    color="warning",
                    className="mb-2",
                ),
            )
        try:
            lat = float(latitude)
            lon = float(longitude)
        except (TypeError, ValueError):
            return (
                no_update,
                no_update,
                dbc.Alert(
                    "Ingresa valores numéricos válidos para latitud y longitud.",
                    color="danger",
                    className="mb-2",
                ),
            )
        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            return (
                no_update,
                no_update,
                dbc.Alert(
                    "Coordenadas fuera de rango: latitud en [-90, 90] y longitud en [-180, 180].",
                    color="danger",
                    className="mb-2",
                ),
            )
        coords = [lat, lon]
        return coords, coords, None

    @app.callback(
        Output("manual-module-store", "data"),
        Output("manual-validation-alert", "children"),
        Input("manual-pmax", "value"),
        Input("manual-vmax", "value"),
        Input("manual-imax", "value"),
        Input("manual-voc", "value"),
        Input("manual-isc", "value"),
        Input("manual-alpha", "value"),
        Input("manual-beta", "value"),
        Input("manual-gamma", "value"),
        Input("manual-cs", "value"),
        Input("manual-tref", "value"),
        Input("manual-cell-type", "value"),
        Input("manual-noct", "value"),
    )
    def sync_manual_module_store(
        p_max_w: Any,
        v_mp_v: Any,
        i_mp_a: Any,
        v_oc_v: Any,
        i_sc_a: Any,
        alpha_sc_percent_per_c: Any,
        beta_voc_percent_per_c: Any,
        gamma_pmp_percent_per_c: Any,
        cells_in_series: Any,
        temp_ref_c: Any,
        cell_type: Any,
        noct_c: Any,
    ) -> tuple[dict[str, Any], Any]:
        payload = build_manual_payload(
            p_max_w=p_max_w,
            v_mp_v=v_mp_v,
            i_mp_a=i_mp_a,
            v_oc_v=v_oc_v,
            i_sc_a=i_sc_a,
            alpha_sc_percent_per_c=alpha_sc_percent_per_c,
            beta_voc_percent_per_c=beta_voc_percent_per_c,
            gamma_pmp_percent_per_c=gamma_pmp_percent_per_c,
            cells_in_series=cells_in_series,
            temp_ref_c=temp_ref_c,
            cell_type=cell_type,
            noct_c=noct_c,
        )
        required_keys = [k for k in payload if k != "noct_c"]
        if all(payload[k] is None for k in required_keys):
            return payload, dbc.Alert(
                "Completa los campos manuales para validar la placa S0.",
                color="secondary",
                className="mb-0",
            )

        result = build_manual_module_view(payload)
        if result.ok:
            return payload, dbc.Alert(
                "Placa manual validada correctamente contra el backend.",
                color="success",
                className="mb-0",
            )
        return payload, dbc.Alert(
            result.error or "Error de validación en los datos manuales.",
            color="danger",
            className="mb-0",
        )

    @app.callback(
        Output("cec-catalog-table", "data"),
        Output("cec-catalog-table", "selected_rows"),
        Output("cec-match-summary", "children"),
        Input("cec-filter-manufacturer", "value"),
        Input("cec-filter-model", "value"),
        Input("cec-filter-pmax", "value"),
        prevent_initial_call=True,
    )
    def filter_cec_catalog(
        manufacturers: Sequence[str] | None,
        models: Sequence[str] | None,
        p_max_values: Sequence[float | int | str] | None,
    ) -> tuple[list[dict[str, Any]], list[int], Any]:
        mfg_filter = list(manufacturers) if manufacturers else None
        model_filter = list(models) if models else None
        pmax_filter = [float(v) for v in p_max_values] if p_max_values else None
        rows, total_matched = search_cec_catalog(
            manufacturers=mfg_filter,
            model_numbers=model_filter,
            p_max_w=pmax_filter,
            limit=100,
        )
        row_dicts = [row.model_dump() for row in rows]
        return row_dicts, [], build_cec_match_summary(len(row_dicts), total_matched)

    @app.callback(
        Output("cec-selection-summary", "children"),
        Input("cec-catalog-table", "selected_rows"),
        State("cec-catalog-table", "data"),
    )
    def update_cec_selection_summary(
        selected_indices: Sequence[int] | None,
        table_data: Sequence[Mapping[str, Any]] | None,
    ) -> Any:
        selected = extract_selected_cec_rows(selected_indices, table_data)
        if len(selected) not in (1, 2):
            return build_cec_selection_summary(selected)
        plate_result = build_cec_modules_view(selected)
        return build_cec_selection_summary(selected, plate_result)

    @app.callback(
        Output("active-plate-c06-output", "children"),
        Output("active-c06-store", "data"),
        Input("module-mode-tabs", "value"),
        Input("manual-module-store", "data"),
        Input("cec-catalog-table", "selected_rows"),
        State("cec-catalog-table", "data"),
    )
    def update_active_plate(
        mode: str | None,
        manual_data: Mapping[str, Any] | None,
        cec_selected_rows: Sequence[int] | None,
        cec_table_data: Sequence[Mapping[str, Any]] | None,
    ) -> tuple[Any, list[dict[str, float | int | str]]]:
        plate_result = resolve_active_plate(
            mode=mode,
            manual_data=manual_data,
            cec_selected_rows=cec_selected_rows,
            cec_table_data=cec_table_data,
        )
        modules = plate_result.modules if plate_result.ok else []
        return build_c06_table_component(plate_result), modules

    @app.callback(
        Output("sy-options-panel", "style"),
        Input("weather-mode-radio", "value"),
    )
    def toggle_sy_options(weather_mode: str | None) -> dict[str, str]:
        return {"display": "block"} if weather_mode == "sy" else {"display": "none"}

    @app.callback(
        Output("weather-nsrdb-panel", "style"),
        Output("weather-csv-panel", "style"),
        Input("weather-source-radio", "value"),
    )
    def toggle_weather_source_panels(
        weather_source: str | None,
    ) -> tuple[dict[str, str], dict[str, str]]:
        show = {"display": "block"}
        hide = {"display": "none"}
        if weather_source == WEATHER_SOURCE_CSV:
            return hide, show
        return show, hide

    @app.callback(
        Output("weather-data-store", "data"),
        Output("weather-validation-alert", "children"),
        Output("weather-preview-container", "children"),
        Input("weather-nsrdb-btn", "n_clicks"),
        Input("weather-upload", "contents"),
        Input("weather-clear-btn", "n_clicks"),
        Input("weather-mode-radio", "value"),
        Input("sy-interval-dropdown", "value"),
        Input("sy-years-dropdown", "value"),
        State("site-latitude", "value"),
        State("site-longitude", "value"),
        State("weather-upload", "filename"),
        State("weather-data-store", "data"),
        prevent_initial_call=True,
    )
    def handle_weather_upload(
        nsrdb_clicks: int | None,
        contents: str | None,
        clear_clicks: int | None,
        weather_mode: str | None,
        sy_interval_raw: Any,
        sy_years: Sequence[int | str] | None,
        latitude: Any,
        longitude: Any,
        filename: str | None,
        existing_store: Mapping[str, Any] | None,
    ) -> tuple[Any, Any, Any]:
        triggered = _get_triggered_id()
        mode_lit = "sy" if weather_mode == "sy" else "tmy"
        sy_interval = _normalize_sy_interval(sy_interval_raw) if mode_lit == "sy" else None

        if triggered == "weather-clear-btn" or (
            triggered is None and clear_clicks and not contents and not nsrdb_clicks
        ):
            alert, preview = build_weather_status_components(
                None, weather_mode=mode_lit, sy_interval_minutes=sy_interval
            )
            return None, alert, preview

        if triggered == "weather-nsrdb-btn" or (
            triggered is None and nsrdb_clicks and not contents
        ):
            downloaded = download_nsrdb_weather_view(
                latitude_deg=latitude,
                longitude_deg=longitude,
                weather_mode=mode_lit,
                sy_years=sy_years,
                sy_interval_minutes=sy_interval,
            )
            if not downloaded.ok:
                alert, preview = build_weather_status_components(
                    None,
                    weather_mode=mode_lit,
                    sy_interval_minutes=sy_interval,
                    error_message=downloaded.error,
                )
                return None, alert, preview

            store_payload = downloaded.model_dump()
            alert, preview = build_weather_status_components(
                store_payload,
                weather_mode=mode_lit,
                sy_interval_minutes=sy_interval,
            )
            return store_payload, alert, preview

        if triggered in ("weather-mode-radio", "sy-interval-dropdown", "sy-years-dropdown"):
            alert, preview = build_weather_status_components(
                existing_store, weather_mode=mode_lit, sy_interval_minutes=sy_interval
            )
            return no_update, alert, preview

        if not contents:
            alert, preview = build_weather_status_components(
                existing_store, weather_mode=mode_lit, sy_interval_minutes=sy_interval
            )
            return no_update, alert, preview

        parsed = parse_weather_upload(
            contents,
            filename=filename,
            weather_mode=mode_lit,
            sy_interval_minutes=sy_interval,
        )
        if not parsed.ok:
            alert, preview = build_weather_status_components(
                None,
                weather_mode=mode_lit,
                sy_interval_minutes=sy_interval,
                error_message=parsed.error,
            )
            return None, alert, preview

        store_payload = parsed.model_dump()
        alert, preview = build_weather_status_components(
            store_payload,
            weather_mode=mode_lit,
            sy_interval_minutes=sy_interval,
        )
        return store_payload, alert, preview

    @app.callback(
        Output("poa-explicit-panel", "style"),
        Input("poa-mode-radio", "value"),
    )
    def toggle_poa_explicit(poa_mode: str | None) -> dict[str, str]:
        return {"display": "block"} if poa_mode == POA_MODE_EXPLICIT else {"display": "none"}

    @app.callback(
        Output("thermal-faiman-panel", "style"),
        Output("thermal-sandia-panel", "style"),
        Output("thermal-noct-panel", "style"),
        Input("thermal-models-checklist", "value"),
    )
    def toggle_thermal_panels(
        selected_models: Sequence[int | str] | None,
    ) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
        selected = {int(v) for v in selected_models} if selected_models else set()
        show = {"display": "block"}
        hide = {"display": "none"}
        return (
            show if 1 in selected else hide,
            show if 2 in selected else hide,
            show if 3 in selected else hide,
        )

    @app.callback(
        Output("ve-options-panel", "style"),
        Output("ci-options-panel", "style"),
        Input("iv-method-radio", "value"),
    )
    def toggle_iv_panels(iv_method: str | None) -> tuple[dict[str, str], dict[str, str]]:
        show = {"display": "block"}
        hide = {"display": "none"}
        return (
            show if iv_method == "VE" else hide,
            show if iv_method == "CI" else hide,
        )

    @app.callback(
        Output("ve-second-module-panel", "style"),
        Output("ci-second-module-panel", "style"),
        Input("iv-method-radio", "value"),
        Input("active-c06-store", "data"),
    )
    def toggle_s6_second_module_panels(
        iv_method: str | None,
        active_modules: Sequence[Mapping[str, Any]] | None,
    ) -> tuple[dict[str, str], dict[str, str]]:
        show = {"display": "block"}
        hide = {"display": "none"}
        has_second = (
            isinstance(active_modules, Sequence)
            and not isinstance(active_modules, (str, bytes))
            and len(active_modules) == 2
        )
        return (
            show if (has_second and iv_method == "VE") else hide,
            show if (has_second and iv_method == "CI") else hide,
        )

    @app.callback(
        Output("ve-grid-table", "data"),
        Input("ve-add-row-btn", "n_clicks"),
        State("ve-grid-table", "data"),
        prevent_initial_call=True,
    )
    def add_ve_grid_row(
        n_clicks: int | None,
        rows: Sequence[Mapping[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if not n_clicks:
            raise PreventUpdate
        current = [dict(row) for row in rows] if rows else []
        current.append({"irradiancia": None, "temperatura": None})
        return current

    @app.callback(
        Output("s7-options-panel", "style"),
        Input("s7-enabled-check", "value"),
    )
    def toggle_s7_panel(enabled_values: Sequence[int] | None) -> dict[str, str]:
        return (
            {"display": "block"} if enabled_values and 1 in enabled_values else {"display": "none"}
        )

    @app.callback(
        Output("measurement-book-store", "data"),
        Output("book-validation-alert", "children"),
        Output("book-preview-container", "children"),
        Input("book-upload", "contents"),
        Input("book-clear-btn", "n_clicks"),
        State("book-upload", "filename"),
        State("measurement-book-store", "data"),
        prevent_initial_call=True,
    )
    def handle_book_upload(
        contents: str | None,
        clear_clicks: int | None,
        filename: str | None,
        existing_store: Mapping[str, Any] | None,
    ) -> tuple[Any, Any, Any]:
        triggered = _get_triggered_id()
        if triggered == "book-clear-btn" or (triggered is None and clear_clicks and not contents):
            alert, preview = build_book_status_components(None)
            return None, alert, preview
        if not contents:
            alert, preview = build_book_status_components(existing_store)
            return no_update, alert, preview

        parsed = parse_measurement_book_upload(contents, filename=filename)
        if not parsed.ok:
            alert, preview = build_book_status_components(None, error_message=parsed.error)
            return None, alert, preview

        store_payload = parsed.model_dump()
        alert, preview = build_book_status_components(store_payload)
        return store_payload, alert, preview

    @app.callback(
        Output("ci-second-book-store", "data"),
        Output("ci-second-book-validation-alert", "children"),
        Output("ci-second-book-preview-container", "children"),
        Output("ci-second-curve-dropdown", "options"),
        Output("ci-second-curve-dropdown", "value"),
        Output("ci-second-curve-dropdown", "disabled"),
        Input("ci-second-book-upload", "contents"),
        Input("ci-second-book-clear-btn", "n_clicks"),
        State("ci-second-book-upload", "filename"),
        State("ci-second-book-store", "data"),
        State("ci-second-curve-dropdown", "value"),
        prevent_initial_call=True,
    )
    def handle_ci_second_book_upload(
        contents: str | None,
        clear_clicks: int | None,
        filename: str | None,
        existing_store: Mapping[str, Any] | None,
        current_curve: str | None,
    ) -> tuple[Any, Any, Any, list[dict[str, str]], str | None, bool]:
        triggered = _get_triggered_id()
        if triggered == "ci-second-book-clear-btn" or (
            triggered is None and clear_clicks and not contents
        ):
            alert, preview = build_book_status_components(
                None,
                table_id="ci-second-book-preview-table",
                empty_message=CI_SECOND_BOOK_EMPTY_MESSAGE,
            )
            opts, val, disabled = build_ci_second_curve_options(None)
            return None, alert, preview, opts, val, disabled
        if not contents:
            alert, preview = build_book_status_components(
                existing_store,
                table_id="ci-second-book-preview-table",
                empty_message=CI_SECOND_BOOK_EMPTY_MESSAGE,
            )
            opts, val, disabled = build_ci_second_curve_options(
                existing_store, current_value=current_curve
            )
            return no_update, alert, preview, opts, val, disabled

        parsed = parse_measurement_book_upload(contents, filename=filename)
        if not parsed.ok:
            alert, preview = build_book_status_components(
                None,
                error_message=parsed.error,
                table_id="ci-second-book-preview-table",
                empty_message=CI_SECOND_BOOK_EMPTY_MESSAGE,
            )
            opts, val, disabled = build_ci_second_curve_options(None)
            return None, alert, preview, opts, val, disabled

        store_payload = parsed.model_dump()
        alert, preview = build_book_status_components(
            store_payload,
            table_id="ci-second-book-preview-table",
            empty_message=CI_SECOND_BOOK_EMPTY_MESSAGE,
        )
        opts, val, disabled = build_ci_second_curve_options(
            store_payload, current_value=current_curve
        )
        return store_payload, alert, preview, opts, val, disabled

    @app.callback(
        Output("s5-year-dropdown", "options"),
        Output("s5-year-dropdown", "value"),
        Output("s5-year-dropdown", "disabled"),
        Input("weather-data-store", "data"),
        Input("weather-mode-radio", "value"),
        State("s5-year-dropdown", "value"),
    )
    def sync_s5_year_dropdown(
        weather_store: Mapping[str, Any] | None,
        weather_mode: str | None,
        current_value: Any,
    ) -> tuple[list[dict[str, Any]], int | None, bool]:
        return build_s5_year_options(
            weather_store,
            weather_mode=weather_mode,
            current_value=current_value,
        )

    @app.callback(
        Output("pipeline-status-alert", "children"),
        Output("pipeline-iv-graph", "figure"),
        Output("s6-tables-container", "children"),
        Output("s5-results-container", "children"),
        Output("s7-results-container", "children"),
        Output("s4-series-store", "data"),
        Output("s8-year-dropdown", "options"),
        Output("s8-year-dropdown", "value"),
        Output("s8-column-dropdown", "options"),
        Output("s8-column-dropdown", "value"),
        Output("s8-vi-year-dropdown", "options"),
        Output("s8-vi-year-dropdown", "value"),
        Input("run-pipeline-btn", "n_clicks"),
        State("module-mode-tabs", "value"),
        State("site-latitude", "value"),
        State("site-longitude", "value"),
        State("active-c06-store", "data"),
        State("weather-data-store", "data"),
        State("weather-mode-radio", "value"),
        State("sy-interval-dropdown", "value"),
        State("poa-mode-radio", "value"),
        State("poa-tilt", "value"),
        State("poa-azimuth", "value"),
        State("thermal-models-checklist", "value"),
        State("faiman-u0", "value"),
        State("faiman-u1", "value"),
        State("sandia-mounting", "value"),
        State("noct-temp", "value"),
        State("s5-months-slider", "value"),
        State("iv-method-radio", "value"),
        State("ve-gamma-input", "value"),
        State("ve-grid-table", "data"),
        State("ci-irradiance", "value"),
        State("ci-temperature", "value"),
        State("ci-correction-check", "value"),
        State("ci-plate-identity", "value"),
        State("ci-user-confirm-check", "value"),
        State("measurement-book-store", "data"),
        State("s7-enabled-check", "value"),
        State("s7-module-slot", "value"),
        State("s7-method-radio", "value"),
        State("s7-measurement-mode", "value"),
        State("s7-analysis-action", "value"),
        State("s7-table-selection", "value"),
        State("s7-representative-check", "value"),
        State("s7-plate-identity", "value"),
        State("s7-require-identity-check", "value"),
        State("s7-user-confirm-check", "value"),
        State("s5-year-dropdown", "value"),
        State("ve-second-gamma-input", "value"),
        State("ci-second-book-store", "data"),
        State("ci-second-curve-dropdown", "value"),
        prevent_initial_call=True,
    )
    def execute_pipeline(
        n_clicks: int | None,
        mode: str | None,
        latitude: float | int | None,
        longitude: float | int | None,
        active_modules: list[dict[str, float | int | str]] | None,
        weather_store: Mapping[str, Any] | None = None,
        weather_mode: str | None = "tmy",
        sy_interval_raw: Any = None,
        poa_mode: str | None = "Pos_i",
        poa_tilt: float | int | None = None,
        poa_azimuth: float | int | None = None,
        thermal_models: Sequence[int | str] | None = (1,),
        faiman_u0: Any = 25.0,
        faiman_u1: Any = 6.84,
        sandia_mounting: Any = 1,
        noct_temp: Any = 43.0,
        s5_months_range: Sequence[int] | None = None,
        iv_method: str | None = "PE",
        ve_gamma: Any = -0.36,
        ve_grid_rows: Sequence[Mapping[str, Any]] | None = None,
        ci_irradiance: Any = None,
        ci_temperature: Any = None,
        ci_correction_vals: Sequence[int] | None = None,
        ci_plate_identity: str | None = None,
        ci_user_confirm_vals: Sequence[str] | None = None,
        book_store: Mapping[str, Any] | None = None,
        s7_enabled_vals: Sequence[int] | None = None,
        s7_module_slot: int | None = 1,
        s7_method: str | None = "M2",
        s7_measurement_mode: str | None = "Completos",
        s7_analysis_action: str | None = "Medidos",
        s7_table_selection: str | None = None,
        s7_representative_vals: Sequence[int] | None = None,
        s7_plate_identity: str | None = None,
        s7_require_identity_vals: Sequence[int] | None = None,
        s7_user_confirm_vals: Sequence[str] | None = None,
        s5_year: Any = None,
        ve_second_gamma: Any = None,
        ci_second_book_store: Mapping[str, Any] | None = None,
        ci_second_curve_sheet: str | None = None,
    ) -> tuple[Any, ...]:
        if not n_clicks:
            raise PreventUpdate

        def _error_outputs(msg: str) -> tuple[Any, ...]:
            return (
                dbc.Alert(msg, color="danger", className="mb-2"),
                build_empty_iv_figure(msg),
                build_s6_tables_component(None),
                build_s5_results_component(None),
                build_s7_results_component(None),
                None,
                [],
                [],
                [],
                [],
                [],
                None,
            )

        if not active_modules:
            return _error_outputs("No hay una placa C-06 válida activa para ejecutar el pipeline.")

        if latitude is None or longitude is None:
            return _error_outputs("Ingresa latitud y longitud válidas antes de ejecutar.")

        try:
            thermal_profiles = build_thermal_profiles(
                thermal_models,
                faiman_u0=faiman_u0,
                faiman_u1=faiman_u1,
                sandia_mounting=sandia_mounting,
                noct_c=noct_temp,
            )
            mode_lit = "sy" if weather_mode == "sy" else "tmy"
            sy_interval = _normalize_sy_interval(sy_interval_raw) if mode_lit == "sy" else None
            summary_year = _normalize_summary_year(s5_year) if mode_lit == "sy" else None
            tilt_val = (
                float(poa_tilt) if poa_mode == POA_MODE_EXPLICIT and poa_tilt is not None else None
            )
            az_val = (
                float(poa_azimuth)
                if poa_mode == POA_MODE_EXPLICIT and poa_azimuth is not None
                else None
            )
            if poa_mode == POA_MODE_EXPLICIT and (tilt_val is None or az_val is None):
                raise ValueError("Modo Pos_e requiere tanto inclinación (tilt) como azimut.")

            weather_records = (
                weather_store.get("records") if isinstance(weather_store, Mapping) else None
            )
            book_bytes = (
                decode_bytes_b64(str(book_store["content_b64"]))
                if isinstance(book_store, Mapping) and book_store.get("content_b64")
                else None
            )

            ve_grid_payload: list[tuple[float, float]] | None = None
            if iv_method == "VE":
                if not ve_grid_rows:
                    ve_grid_payload = None
                else:
                    ve_grid_payload = []
                    for row in ve_grid_rows:
                        g_raw = row.get("irradiancia")
                        t_raw = row.get("temperatura")
                        if g_raw is None or t_raw is None or g_raw == "" or t_raw == "":
                            raise ValueError(
                                "Todas las filas de la tabla VE deben tener "
                                "irradiancia y temperatura."
                            )
                        ve_grid_payload.append((float(g_raw), float(t_raw)))

            s7_payload: dict[str, Any] | None = None
            if s7_enabled_vals and 1 in s7_enabled_vals:
                s7_payload = {
                    "enabled": True,
                    "module_slot": int(s7_module_slot or 1),
                    "method": s7_method or "M2",
                    "measurement_mode": s7_measurement_mode or "Completos",
                    "analysis_action": s7_analysis_action or "Medidos",
                    "representative_curve": bool(
                        s7_representative_vals and 1 in s7_representative_vals
                    ),
                    "table_selection": s7_table_selection
                    if s7_analysis_action == "Simu_Med"
                    else None,
                    "validate_identity": True,
                    "plate_identity": _clean_input_value(s7_plate_identity),
                    "require_explicit_identity": bool(
                        s7_require_identity_vals and 1 in s7_require_identity_vals
                    ),
                    "user_confirmation": (
                        USER_SAME_MODULE_CONFIRMATION
                        if s7_user_confirm_vals and "confirm" in s7_user_confirm_vals
                        else None
                    ),
                }

            has_second_module = len(active_modules) == 2
            effective_iv_method = iv_method or "PE"
            ve_second_gamma_payload: float | None = None
            if has_second_module and effective_iv_method == "VE":
                ve_second_gamma_payload = (
                    float(ve_second_gamma)
                    if ve_second_gamma not in (None, "")
                    else LEGACY_VE_GAMMA_DEFAULT
                )
            ci_second_curve_payload = (
                extract_second_measured_curve_from_book(
                    ci_second_book_store,
                    sheet_name=ci_second_curve_sheet,
                )
                if (has_second_module and effective_iv_method == "CI")
                else None
            )

            request = PipelineExecutionRequest.model_validate(
                {
                    "mode": mode,
                    "latitude_deg": float(latitude),
                    "longitude_deg": float(longitude),
                    "modules": active_modules,
                    "weather": weather_records,
                    "weather_mode": mode_lit,
                    "sy_interval_minutes": sy_interval,
                    "tilt_deg": tilt_val,
                    "azimuth_deg": az_val,
                    "thermal_profiles": [p.model_dump() for p in thermal_profiles],
                    "summary_year": summary_year,
                    "summary_months": _normalize_months_tuple(s5_months_range),
                    "iv_method": effective_iv_method,
                    "ve_grid": ve_grid_payload,
                    "ve_gamma_pmp_percent_per_c": (
                        float(ve_gamma) if ve_gamma not in (None, "") else -0.36
                    ),
                    "ve_second_gamma_pmp_percent_per_c": ve_second_gamma_payload,
                    "ci_irradiance_w_m2": (
                        float(ci_irradiance) if ci_irradiance not in (None, "") else None
                    ),
                    "ci_temperature_c": (
                        float(ci_temperature) if ci_temperature not in (None, "") else None
                    ),
                    "ci_correction_enabled": bool(ci_correction_vals and 1 in ci_correction_vals),
                    "ci_plate_identity": _clean_input_value(ci_plate_identity),
                    "ci_user_confirmation": (
                        USER_SAME_MODULE_CONFIRMATION
                        if ci_user_confirm_vals and "confirm" in ci_user_confirm_vals
                        else None
                    ),
                    "ci_second_measured_curve": (
                        ci_second_curve_payload.model_dump()
                        if ci_second_curve_payload is not None
                        else None
                    ),
                    "s7": s7_payload,
                    "measurement_book_bytes": book_bytes,
                }
            )
        except (ValidationError, ValueError) as exc:
            return _error_outputs(f"Solicitud inválida: {exc}")

        result = run_end_to_end_pipeline(request)
        alert = build_pipeline_status_alert(result)
        figure = build_iv_figure_from_payload(result.payload, result.message)
        s6_tables = build_s6_tables_component(result.payload)
        s5_tables = build_s5_results_component(result.payload)
        s7_results = build_s7_results_component(result.payload)

        s4_data = result.payload.get("s4") if isinstance(result.payload, Mapping) else None
        if isinstance(s4_data, Mapping):
            years = [int(y) for y in s4_data.get("years", [])]
            year_counts = s4_data.get("year_counts") or {}
            year_opts = [
                {
                    "label": (
                        f"Año {y} [Horas: {year_counts[str(y)]}]"
                        if str(y) in year_counts
                        else str(y)
                    ),
                    "value": y,
                }
                for y in years
            ]
            plot_cols = [str(c) for c in s4_data.get("plot_columns", [])]
            col_opts = [{"label": c, "value": c} for c in plot_cols]
            default_col = next((c for c in plot_cols if c.startswith("Pmax_")), None)
            if default_col is None and plot_cols:
                default_col = plot_cols[0]
            default_cols = [default_col] if default_col is not None else []
            vi_year_default = years[0] if years else None
        else:
            years = []
            year_opts = []
            col_opts = []
            default_cols = []
            vi_year_default = None

        return (
            alert,
            figure,
            s6_tables,
            s5_tables,
            s7_results,
            s4_data,
            year_opts,
            years,
            col_opts,
            default_cols,
            year_opts,
            vi_year_default,
        )

    @app.callback(
        Output("s8-cluster-graph", "figure"),
        Output("s8-histogram-graph", "figure"),
        Output("s8-volt-corr-1", "figure"),
        Output("s8-volt-corr-2", "figure"),
        Input("s4-series-store", "data"),
        Input("s8-year-dropdown", "value"),
        Input("s8-column-dropdown", "value"),
        Input("s8-month-slider", "value"),
        Input("s8-vi-year-dropdown", "value"),
    )
    def update_s8_charts(
        s4_data: Mapping[str, Any] | None,
        selected_years: Sequence[int] | None,
        column_name: str | Sequence[str] | None,
        month_range: Sequence[int] | None,
        vi_year: int | None,
    ) -> tuple[Any, Any, Any, Any]:
        filtered = filter_s4_series_for_s8(
            s4_data,
            selected_years=selected_years,
            column_name=column_name,
            month_range=month_range,
            vi_year=vi_year,
        )
        return build_s8_figures(filtered)
