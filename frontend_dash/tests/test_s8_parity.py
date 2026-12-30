"""S8 annual exploration parity tests against independent legacy MVP capture.

Compares the real Dash S8 callbacks in ``frontend_dash`` (executed in-process via Flask with
sockets blocked on frozen ``tests/fixtures/legacy/tmy/raw/tmy.csv``) against the independent
legacy S8 callback capture in ``tests/fixtures/legacy/s8/`` (executed via AST from frozen
``legacy/GIU_Final_Presetacion.py`` and ``legacy/Input_File_DIV_Mac_Informe.py`` on
``tests/fixtures/legacy/mvp/PE_2019_8760.csv``).

Comparator choice (``ROADMAP.md`` §Método de trabajo #4):
- Uses ``sunergy.regression.compare_outputs`` for all numerical comparisons with explicit record
  identifiers, units, and tolerance provenance.

Tolerance & acceptance status:
- ``docs/tolerancias.md:105`` marks ``S8 · Pantalla`` as ``pendiente / pendiente`` (no approved S8
  screen tolerances exist). Numerical data comparisons below reuse upstream approved/provisional
  limits from ``docs/tolerancias.md`` (§S4 ``PE_``: ``rtol=1e-9`` for ``Pmax_F`` / ``Vmax_F``,
  ``rtol=1e-13`` for ``Imax_F``, ``atol=0.0``; §S3 thermal manifest: ``rtol=1e-12, atol=1e-12``
  for ``T_Feinman``) without declaring S8 tolerances approved or closing F2/F3.
- Browser DOM rendering is NOT equivalent to HTTP callback JSON payloads; DOM checks are explicitly
  skipped with the precise offline driver blocker.
- S8 controls: 9/9 ``Column_Pe`` options compared (exact pass); 1/1 ``Volt-Corr2`` empty state
  (exact pass); ``Year-Time`` / ``Year-Time_h`` effective TMY ``Time.year`` grouping (1/1 option
  matching ``2019``; SY multi-year preserved).
- ``cluster-graph``: 4,407/4,407 non-null ``Pmax_F`` points (compacted, no null padding) and
  8,760/8,760 ``T_Feinman`` points compared numerically (exact pass).
- ``histogram_dist``: 4,407/4,407 ``Pmax_F`` and 4,407/4,407 ``T_Feinman`` values with row-wise
  non-zero filtering + 2-trace ``histogram`` + ``box`` marginal layout (exact pass).
- ``Volt-Corr``: 4,407/4,407 ``(Isc0_F, Voc_F)`` and ``(Imax_F, Vmax_F)`` pairs + ``box`` marginal
  + 2 peak-power markers (5/5 traces) with ``[A]`` / ``[V]`` axes on default ``vi_year=2019``
  and ``vi_year=None`` (exact pass).
- Browser DOM render: 0/1 rendered DOM checks (skipped: no Playwright/Selenium/psutil offline).
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Final

import numpy as np
import pandas as pd
import pytest
from scripts.capture import capture_s8

from frontend_dash import adapter
from frontend_dash.app import create_app
from frontend_dash.tests.test_flask_inprocess import _block_sockets, _post_callback
from sunergy.regression import (
    CaptureManifest,
    ComparisonOutput,
    QuantitySeries,
    QuantityTolerance,
    compare_outputs,
    verify_capture_artifacts,
)

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
S8_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/s8"
S8_META_JSON: Final[Path] = S8_DIR / "meta.json"
S8_CONTROLS_JSON: Final[Path] = S8_DIR / "s8_controls.json"
S8_CLUSTER_PMAX_JSON: Final[Path] = S8_DIR / "cluster_graph_Pmax_F.json"
S8_CLUSTER_TFEINMAN_JSON: Final[Path] = S8_DIR / "cluster_graph_T_Feinman.json"
S8_HIST_PMAX_JSON: Final[Path] = S8_DIR / "histogram_dist_Pmax_F.json"
S8_HIST_TFEINMAN_JSON: Final[Path] = S8_DIR / "histogram_dist_T_Feinman.json"
S8_VOLT_CORR_JSON: Final[Path] = S8_DIR / "volt_corr.json"
S8_VOLT_CORR2_JSON: Final[Path] = S8_DIR / "volt_corr2.json"
TMY_RAW_CSV: Final[Path] = ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"
CAPTURE_SCRIPT: Final[Path] = ROOT / "scripts/capture/capture_s8.py"

PMAX_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="W",
    absolute=0.0,
    relative=1e-9,
    rationale="Upstream S4 PE_ provisional tolerance (docs/tolerancias.md §S4); S8 screen pending.",
)
TFEINMAN_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="degC",
    absolute=1e-12,
    relative=1e-12,
    rationale="Approved S3 Faiman thermal manifest tolerance (docs/tolerancias.md §S3).",
)
ISC0_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="A",
    absolute=0.0,
    relative=1e-13,
    rationale="Upstream S4 PE_ provisional tolerance (docs/tolerancias.md §S4); S8 screen pending.",
)
VOC_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="V",
    absolute=0.0,
    relative=1e-9,
    rationale="Upstream S4 PE_ provisional tolerance (docs/tolerancias.md §S4); S8 screen pending.",
)
VMAX_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="V",
    absolute=0.0,
    relative=1e-9,
    rationale="Upstream S4 PE_ provisional tolerance (docs/tolerancias.md §S4); S8 screen pending.",
)
IMAX_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="A",
    absolute=0.0,
    relative=1e-13,
    rationale="Upstream S4 PE_ provisional tolerance (docs/tolerancias.md §S4); S8 screen pending.",
)
POA_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="W/m2",
    absolute=0.0,
    relative=1e-13,
    rationale="Upstream S2/S4 Poa_global tolerance (docs/tolerancias.md §S2/S4).",
)


def _load_legacy_figure(path: Path) -> dict[str, Any]:
    """Load a captured Plotly JSON figure dictionary."""
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return payload


def _decode_plotly_float_array(raw: Any) -> list[float]:
    """Decode Plotly JSON trace array (either list or base64 bdata dict) to floats."""
    if isinstance(raw, dict) and "bdata" in raw and "dtype" in raw:
        arr = np.frombuffer(base64.b64decode(raw["bdata"]), dtype=np.dtype(raw["dtype"]))
        return [float(value) for value in arr]
    if isinstance(raw, list):
        return [float(value) for value in raw]
    raise AssertionError(f"Unsupported Plotly trace array encoding: {type(raw).__name__}")


def _run_dash_mvp_pipeline(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Run real Dash weather-upload + pipeline + S8 callbacks on frozen TMY with sockets blocked."""
    _block_sockets(monkeypatch)
    app = create_app()
    client = app.server.test_client()

    tmy_b64 = base64.b64encode(TMY_RAW_CSV.read_bytes()).decode("ascii")
    weather_store = _post_callback(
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

    preset_modules = adapter.build_preset_module_view().modules
    pipeline_resp = _post_callback(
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
            ("thermal-models-checklist", "value"): [1],
            ("faiman-u0", "value"): 25.0,
            ("faiman-u1", "value"): 6.84,
            ("s5-months-slider", "value"): [1, 12],
            ("iv-method-radio", "value"): "PE",
        },
        changed_prop_ids=["run-pipeline-btn.n_clicks"],
    )["response"]

    return {"app": app, "client": client, "pipeline": pipeline_resp}


def _post_s8_charts(
    ctx: dict[str, Any],
    *,
    column_name: str | Sequence[str] | None,
    vi_year: int | None,
) -> dict[str, Any]:
    pipeline = ctx["pipeline"]
    return _post_callback(
        ctx["client"],
        ctx["app"],
        "s8-cluster-graph",
        input_overrides={
            ("s4-series-store", "data"): pipeline["s4-series-store"]["data"],
            ("s8-year-dropdown", "value"): pipeline["s8-year-dropdown"]["value"],
            ("s8-column-dropdown", "value"): column_name,
            ("s8-month-slider", "value"): [1, 12],
            ("s8-vi-year-dropdown", "value"): vi_year,
        },
        changed_prop_ids=["s4-series-store.data"],
    )["response"]


def test_s8_capture_manifest_provenance_and_isolation() -> None:
    """Verify frozen S8 provenance, artifact hashes and the CLI overwrite guard."""
    manifest = CaptureManifest.model_validate_json(S8_META_JSON.read_text(encoding="utf-8"))
    assert manifest.capture_id == "legacy-mvp-s8-temixco-v1"
    assert manifest.random_seed == 0
    assert manifest.model_solver_grid["dom_render_captured"] is False
    assert all((ROOT / output.path).resolve().parent == S8_DIR for output in manifest.outputs)
    verify_capture_artifacts(ROOT, manifest)

    env = os.environ.copy()
    env["PYTHONPATH"] = ""

    overwrite_proc = subprocess.run(
        [sys.executable, str(CAPTURE_SCRIPT)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert overwrite_proc.returncode != 0
    assert "FileExistsError" in overwrite_proc.stderr


def test_s8_exact_recapture_and_artifact_integrity(capsys: pytest.CaptureFixture[str]) -> None:
    with TemporaryDirectory(dir=ROOT, prefix=".s8-test-") as staging:
        destination = Path(staging) / "s8"
        assert capture_s8.main(["--output", str(destination)]) == 0
        assert capture_s8.main(["--verify", "--output", str(destination)]) == 0
        assert "7 outputs byte-identical" in capsys.readouterr().out

        manifest = CaptureManifest.model_validate_json((destination / "meta.json").read_bytes())
        with (destination / "volt_corr2.json").open("ab") as artifact_file:
            artifact_file.write(b"\n")
        with pytest.raises(ValueError, match="Capture artifact hash mismatch: .*volt_corr2.json"):
            verify_capture_artifacts(ROOT, manifest)


def test_s8_column_options_and_volt_corr2_empty_match_legacy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Compare S8 Column_Pe options (9/9) and 1-module Volt-Corr2 empty state against legacy."""
    controls = json.loads(S8_CONTROLS_JSON.read_text(encoding="utf-8"))
    legacy_vc2 = _load_legacy_figure(S8_VOLT_CORR2_JSON)
    ctx = _run_dash_mvp_pipeline(monkeypatch)
    pipeline = ctx["pipeline"]

    dash_columns = [opt["value"] for opt in pipeline["s8-column-dropdown"]["options"]]
    assert dash_columns == controls["column_pe_values"]
    assert len(dash_columns) == 9

    s8_default = _post_s8_charts(
        ctx,
        column_name="Pmax_F",
        vi_year=pipeline["s8-vi-year-dropdown"]["value"],
    )
    assert legacy_vc2["data"] == []
    assert s8_default["s8-volt-corr-2"]["figure"]["data"] == []


def test_s8_cluster_and_histogram_pmax_numerical_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Compare non-null Pmax_F series (4,407/4,407) in cluster-graph and histogram_dist."""
    leg_cluster = _load_legacy_figure(S8_CLUSTER_PMAX_JSON)
    leg_hist = _load_legacy_figure(S8_HIST_PMAX_JSON)
    ctx = _run_dash_mvp_pipeline(monkeypatch)
    s8_pmax = _post_s8_charts(ctx, column_name="Pmax_F", vi_year=None)

    leg_c_trace = leg_cluster["data"][0]
    leg_c_times = [pd.Timestamp(ts).isoformat() for ts in leg_c_trace["x"]]
    leg_c_vals = _decode_plotly_float_array(leg_c_trace["y"])

    dash_c_trace = s8_pmax["s8-cluster-graph"]["figure"]["data"][0]
    dash_non_null = [
        (pd.Timestamp(ts).isoformat(), float(val))
        for ts, val in zip(dash_c_trace["x"], dash_c_trace["y"], strict=True)
        if val is not None
    ]
    assert [ts for ts, _ in dash_non_null] == leg_c_times
    assert len(dash_non_null) == 4407

    cluster_cmp = compare_outputs(
        ComparisonOutput(
            identifiers=leg_c_times,
            quantities={"Pmax_F": QuantitySeries(unit="W", values=leg_c_vals)},
        ),
        ComparisonOutput(
            identifiers=[ts for ts, _ in dash_non_null],
            quantities={"Pmax_F": QuantitySeries(unit="W", values=[v for _, v in dash_non_null])},
        ),
        {"Pmax_F": PMAX_TOL},
    )
    assert cluster_cmp.passed, cluster_cmp.problems

    leg_h_vals = _decode_plotly_float_array(leg_hist["data"][0]["x"])
    dash_h_vals = [float(v) for v in s8_pmax["s8-histogram-graph"]["figure"]["data"][0]["x"]]
    assert len(leg_h_vals) == len(dash_h_vals) == 4407
    hist_ids = [f"hist_{idx:04d}" for idx in range(len(leg_h_vals))]
    hist_cmp = compare_outputs(
        ComparisonOutput(
            identifiers=hist_ids,
            quantities={"Pmax_F": QuantitySeries(unit="W", values=leg_h_vals)},
        ),
        ComparisonOutput(
            identifiers=hist_ids,
            quantities={"Pmax_F": QuantitySeries(unit="W", values=dash_h_vals)},
        ),
        {"Pmax_F": PMAX_TOL},
    )
    assert hist_cmp.passed, hist_cmp.problems


def test_s8_cluster_tfeinman_numerical_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Compare all 8,760/8,760 T_Feinman points in s8-cluster-graph against legacy capture."""
    leg_cluster = _load_legacy_figure(S8_CLUSTER_TFEINMAN_JSON)
    ctx = _run_dash_mvp_pipeline(monkeypatch)
    s8_t = _post_s8_charts(ctx, column_name="T_Feinman", vi_year=None)

    leg_trace = leg_cluster["data"][0]
    leg_times = [pd.Timestamp(ts).isoformat() for ts in leg_trace["x"]]
    leg_vals = _decode_plotly_float_array(leg_trace["y"])

    dash_trace = s8_t["s8-cluster-graph"]["figure"]["data"][0]
    dash_times = [pd.Timestamp(ts).isoformat() for ts in dash_trace["x"]]
    dash_vals = [float(v) for v in dash_trace["y"]]
    assert len(leg_times) == len(dash_times) == 8760
    assert dash_times == leg_times

    cmp_res = compare_outputs(
        ComparisonOutput(
            identifiers=leg_times,
            quantities={"T_Feinman": QuantitySeries(unit="degC", values=leg_vals)},
        ),
        ComparisonOutput(
            identifiers=dash_times,
            quantities={"T_Feinman": QuantitySeries(unit="degC", values=dash_vals)},
        ),
        {"T_Feinman": TFEINMAN_TOL},
    )
    assert cmp_res.passed, cmp_res.problems


def test_s8_volt_corr_mpp_values_match_when_vi_year_unfiltered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Compare Vmax_F/Imax_F (4,407/4,407) against legacy Volt-Corr trace 2 when vi_year=None."""
    leg_vc = _load_legacy_figure(S8_VOLT_CORR_JSON)
    leg_imax = _decode_plotly_float_array(leg_vc["data"][2]["x"])
    leg_vmax = _decode_plotly_float_array(leg_vc["data"][2]["y"])
    assert len(leg_imax) == len(leg_vmax) == 4407

    ctx = _run_dash_mvp_pipeline(monkeypatch)
    s8_unfiltered = _post_s8_charts(ctx, column_name="Pmax_F", vi_year=None)
    dash_vc_trace = s8_unfiltered["s8-volt-corr-1"]["figure"]["data"][2]
    dash_imax = [float(v) for v in dash_vc_trace["x"]]
    dash_vmax = [float(v) for v in dash_vc_trace["y"]]
    assert len(dash_vmax) == len(dash_imax) == 4407

    ids = [f"mpp_{idx:04d}" for idx in range(len(leg_imax))]
    cmp_res = compare_outputs(
        ComparisonOutput(
            identifiers=ids,
            quantities={
                "Vmax_F": QuantitySeries(unit="V", values=leg_vmax),
                "Imax_F": QuantitySeries(unit="A", values=leg_imax),
            },
        ),
        ComparisonOutput(
            identifiers=ids,
            quantities={
                "Vmax_F": QuantitySeries(unit="V", values=dash_vmax),
                "Imax_F": QuantitySeries(unit="A", values=dash_imax),
            },
        ),
        {"Vmax_F": VMAX_TOL, "Imax_F": IMAX_TOL},
    )
    assert cmp_res.passed, cmp_res.problems


def test_s8_tmy_year_selector_and_default_volt_corr_point_count_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Assert TMY single-year grouping from effective Time.year and 4,407-point Volt-Corr."""
    controls = json.loads(S8_CONTROLS_JSON.read_text(encoding="utf-8"))
    leg_vc = _load_legacy_figure(S8_VOLT_CORR_JSON)
    ctx = _run_dash_mvp_pipeline(monkeypatch)
    pipeline = ctx["pipeline"]

    assert len(pipeline["s8-year-dropdown"]["options"]) == len(controls["year_time_options"])
    assert len(pipeline["s8-vi-year-dropdown"]["options"]) == len(controls["year_time_h_options"])
    assert pipeline["s8-year-dropdown"]["options"][0]["label"] == controls["year_time_options"][0]
    assert pipeline["s8-year-dropdown"]["value"] == [2019]
    assert pipeline["s8-vi-year-dropdown"]["value"] == 2019

    s8_default = _post_s8_charts(
        ctx,
        column_name="Pmax_F",
        vi_year=pipeline["s8-vi-year-dropdown"]["value"],
    )
    leg_vc_imax = _decode_plotly_float_array(leg_vc["data"][2]["x"])
    assert len(s8_default["s8-volt-corr-1"]["figure"]["data"][0]["x"]) == len(leg_vc_imax)
    assert len(s8_default["s8-volt-corr-1"]["figure"]["data"][2]["x"]) == len(leg_vc_imax)


def test_s8_volt_corr_trace_structure_and_axes_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Assert legacy 5-trace Volt-Corr structure, (I, V) axis assignment with units, and peaks."""
    leg_vc = _load_legacy_figure(S8_VOLT_CORR_JSON)
    ctx = _run_dash_mvp_pipeline(monkeypatch)
    s8_unfiltered = _post_s8_charts(ctx, column_name="Pmax_F", vi_year=None)
    vc_fig = s8_unfiltered["s8-volt-corr-1"]["figure"]
    dash_traces = vc_fig["data"]

    assert len(dash_traces) == len(leg_vc["data"]) == 5
    assert dash_traces[1]["type"] == "box"
    assert dash_traces[3]["mode"] == "markers+text"
    assert dash_traces[4]["mode"] == "markers+text"

    # Trace 0: (Isc0_F, Voc_F) and Trace 2: (Imax_F, Vmax_F)
    trace_specs = (
        (0, "Isc0_F", ISC0_TOL, "Voc_F", VOC_TOL),
        (2, "Imax_F", IMAX_TOL, "Vmax_F", VMAX_TOL),
    )
    for trace_idx, i_name, i_tol, v_name, v_tol in trace_specs:
        leg_x = _decode_plotly_float_array(leg_vc["data"][trace_idx]["x"])
        leg_y = _decode_plotly_float_array(leg_vc["data"][trace_idx]["y"])
        dash_x = [float(val) for val in dash_traces[trace_idx]["x"]]
        dash_y = [float(val) for val in dash_traces[trace_idx]["y"]]
        assert len(dash_x) == len(leg_x) == 4407
        assert np.allclose(dash_x, leg_x, rtol=i_tol.relative, atol=i_tol.absolute)
        assert np.allclose(dash_y, leg_y, rtol=v_tol.relative, atol=v_tol.absolute)
        ids = [f"vc_{trace_idx}_{idx:04d}" for idx in range(len(leg_x))]
        cmp_trace = compare_outputs(
            ComparisonOutput(
                identifiers=ids,
                quantities={
                    i_name: QuantitySeries(unit="A", values=leg_x),
                    v_name: QuantitySeries(unit="V", values=leg_y),
                },
            ),
            ComparisonOutput(
                identifiers=ids,
                quantities={
                    i_name: QuantitySeries(unit="A", values=dash_x),
                    v_name: QuantitySeries(unit="V", values=dash_y),
                },
            ),
            {i_name: i_tol, v_name: v_tol},
        )
        assert cmp_trace.passed, cmp_trace.problems

        # Both Isc0/Voc (trace 0) and MPP Imax/Vmax (trace 2) are colored per point by Poa_global.
        leg_poa = _decode_plotly_float_array(leg_vc["data"][trace_idx]["marker"]["color"])
        dash_poa = dash_traces[trace_idx]["marker"]["color"]
        assert isinstance(dash_poa, list)
        assert len(dash_poa) == len(leg_poa) == 4407
        poa_cmp = compare_outputs(
            ComparisonOutput(
                identifiers=ids,
                quantities={"Poa_global": QuantitySeries(unit="W/m2", values=leg_poa)},
            ),
            ComparisonOutput(
                identifiers=ids,
                quantities={
                    "Poa_global": QuantitySeries(
                        unit="W/m2", values=[float(val) for val in dash_poa]
                    )
                },
            ),
            {"Poa_global": POA_TOL},
        )
        assert poa_cmp.passed, poa_cmp.problems

    # Traces 3 & 4: peak-power highlight markers
    peak_specs = (
        (3, ISC0_TOL, VOC_TOL),
        (4, IMAX_TOL, VMAX_TOL),
    )
    for peak_idx, i_tol, v_tol in peak_specs:
        assert np.allclose(
            dash_traces[peak_idx]["x"],
            _decode_plotly_float_array(leg_vc["data"][peak_idx]["x"]),
            rtol=i_tol.relative,
            atol=i_tol.absolute,
        )
        assert np.allclose(
            dash_traces[peak_idx]["y"],
            _decode_plotly_float_array(leg_vc["data"][peak_idx]["y"]),
            rtol=v_tol.relative,
            atol=v_tol.absolute,
        )

    x_title = vc_fig["layout"].get("xaxis2", vc_fig["layout"].get("xaxis", {}))["title"]["text"]
    y_title = vc_fig["layout"].get("yaxis2", vc_fig["layout"].get("yaxis", {}))["title"]["text"]
    assert "[A]" in x_title
    assert "[V]" in y_title


def test_s8_cluster_zero_compaction_and_histogram_box_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Assert compacted cluster-graph trace length and 2-trace row-filtered histogram parity."""
    leg_cluster = _load_legacy_figure(S8_CLUSTER_PMAX_JSON)
    leg_hist_t = _load_legacy_figure(S8_HIST_TFEINMAN_JSON)
    ctx = _run_dash_mvp_pipeline(monkeypatch)
    s8_pmax = _post_s8_charts(ctx, column_name="Pmax_F", vi_year=None)
    s8_t = _post_s8_charts(ctx, column_name="T_Feinman", vi_year=None)

    assert len(s8_pmax["s8-cluster-graph"]["figure"]["data"][0]["x"]) == len(
        leg_cluster["data"][0]["x"]
    )
    assert len(s8_t["s8-histogram-graph"]["figure"]["data"]) == len(leg_hist_t["data"]) == 2
    assert s8_t["s8-histogram-graph"]["figure"]["data"][0]["type"] == "histogram"
    assert s8_t["s8-histogram-graph"]["figure"]["data"][1]["type"] == "box"

    leg_hist_t_x = _decode_plotly_float_array(leg_hist_t["data"][0]["x"])
    dash_hist_t_x = [float(v) for v in s8_t["s8-histogram-graph"]["figure"]["data"][0]["x"]]
    assert len(dash_hist_t_x) == len(leg_hist_t_x) == 4407

    hist_ids = [f"hist_t_{idx:04d}" for idx in range(len(leg_hist_t_x))]
    t_hist_cmp = compare_outputs(
        ComparisonOutput(
            identifiers=hist_ids,
            quantities={"T_Feinman": QuantitySeries(unit="degC", values=leg_hist_t_x)},
        ),
        ComparisonOutput(
            identifiers=hist_ids,
            quantities={"T_Feinman": QuantitySeries(unit="degC", values=dash_hist_t_x)},
        ),
        {"T_Feinman": TFEINMAN_TOL},
    )
    assert t_hist_cmp.passed, t_hist_cmp.problems


def test_s8_isc0_negative_tolerance_rejects_1e11_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative tolerance test: Isc0_F comparator at rtol=1e-13, atol=0 rejects a 1e-11 drift."""
    leg_vc = _load_legacy_figure(S8_VOLT_CORR_JSON)
    leg_isc0 = _decode_plotly_float_array(leg_vc["data"][0]["x"])
    ctx = _run_dash_mvp_pipeline(monkeypatch)
    s8_default = _post_s8_charts(
        ctx,
        column_name=["Pmax_F"],
        vi_year=ctx["pipeline"]["s8-vi-year-dropdown"]["value"],
    )
    dash_isc0 = [float(val) for val in s8_default["s8-volt-corr-1"]["figure"]["data"][0]["x"]]
    assert len(dash_isc0) == len(leg_isc0) == 4407

    drifted_isc0 = list(dash_isc0)
    drifted_isc0[0] = leg_isc0[0] * (1.0 + 1e-11)

    # Relaxed 1e-9 would have accepted this 1e-11 current drift, whereas 1e-13 rejects it.
    assert np.allclose(drifted_isc0, leg_isc0, rtol=1e-9, atol=0.0)
    assert not np.allclose(drifted_isc0, leg_isc0, rtol=1e-13, atol=0.0)

    ids = [f"isc0_{idx:04d}" for idx in range(len(leg_isc0))]
    neg_cmp = compare_outputs(
        ComparisonOutput(
            identifiers=ids,
            quantities={"Isc0_F": QuantitySeries(unit="A", values=leg_isc0)},
        ),
        ComparisonOutput(
            identifiers=ids,
            quantities={"Isc0_F": QuantitySeries(unit="A", values=drifted_isc0)},
        ),
        {"Isc0_F": ISC0_TOL},
    )
    assert not neg_cmp.passed


def test_s8_column_dropdown_multi_superimposes_pmax_and_tfeinman(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real Dash/Flask multi-selection superimposes Pmax_F & T_Feinman while preserving V-I."""
    leg_cluster_pmax = _load_legacy_figure(S8_CLUSTER_PMAX_JSON)
    leg_cluster_t = _load_legacy_figure(S8_CLUSTER_TFEINMAN_JSON)
    leg_hist_pmax = _load_legacy_figure(S8_HIST_PMAX_JSON)
    leg_hist_t = _load_legacy_figure(S8_HIST_TFEINMAN_JSON)
    leg_vc = _load_legacy_figure(S8_VOLT_CORR_JSON)

    ctx = _run_dash_mvp_pipeline(monkeypatch)
    pipeline = ctx["pipeline"]
    assert pipeline["s8-column-dropdown"]["value"] == ["Pmax_F"]

    s8_multi = _post_s8_charts(
        ctx,
        column_name=["Pmax_F", "T_Feinman"],
        vi_year=pipeline["s8-vi-year-dropdown"]["value"],
    )

    cluster_traces = s8_multi["s8-cluster-graph"]["figure"]["data"]
    assert len(cluster_traces) == 2
    pmax_non_null = [
        (pd.Timestamp(ts).isoformat(), float(val))
        for ts, val in zip(cluster_traces[0]["x"], cluster_traces[0]["y"], strict=True)
        if val is not None
    ]
    assert len(pmax_non_null) == 4407
    assert [ts for ts, _ in pmax_non_null] == [
        pd.Timestamp(ts).isoformat() for ts in leg_cluster_pmax["data"][0]["x"]
    ]
    assert np.allclose(
        [v for _, v in pmax_non_null],
        _decode_plotly_float_array(leg_cluster_pmax["data"][0]["y"]),
        rtol=PMAX_TOL.relative,
        atol=PMAX_TOL.absolute,
    )

    t_times = [pd.Timestamp(ts).isoformat() for ts in cluster_traces[1]["x"]]
    assert len(t_times) == 8760
    assert t_times == [pd.Timestamp(ts).isoformat() for ts in leg_cluster_t["data"][0]["x"]]
    assert np.allclose(
        [float(v) for v in cluster_traces[1]["y"]],
        _decode_plotly_float_array(leg_cluster_t["data"][0]["y"]),
        rtol=TFEINMAN_TOL.relative,
        atol=TFEINMAN_TOL.absolute,
    )

    hist_traces = s8_multi["s8-histogram-graph"]["figure"]["data"]
    assert len(hist_traces) == 4
    assert [t["type"] for t in hist_traces] == ["histogram", "box", "histogram", "box"]
    assert np.allclose(
        [float(v) for v in hist_traces[0]["x"]],
        _decode_plotly_float_array(leg_hist_pmax["data"][0]["x"]),
        rtol=PMAX_TOL.relative,
        atol=PMAX_TOL.absolute,
    )
    assert np.allclose(
        [float(v) for v in hist_traces[2]["x"]],
        _decode_plotly_float_array(leg_hist_t["data"][0]["x"]),
        rtol=TFEINMAN_TOL.relative,
        atol=TFEINMAN_TOL.absolute,
    )

    vc_traces = s8_multi["s8-volt-corr-1"]["figure"]["data"]
    assert len(vc_traces) == 5
    assert len(vc_traces[2]["marker"]["color"]) == 4407
    assert np.allclose(
        vc_traces[2]["marker"]["color"],
        _decode_plotly_float_array(leg_vc["data"][2]["marker"]["color"]),
        rtol=POA_TOL.relative,
        atol=POA_TOL.absolute,
    )
    assert s8_multi["s8-volt-corr-2"]["figure"]["data"] == []

    # Empty multi selection returns empty figures cleanly without failing.
    s8_empty = _post_s8_charts(ctx, column_name=[], vi_year=2019)
    assert s8_empty["s8-cluster-graph"]["figure"]["data"] == []
    assert s8_empty["s8-histogram-graph"]["figure"]["data"] == []
    assert s8_empty["s8-volt-corr-1"]["figure"]["data"] == []


def test_s8_browser_dom_render_blocked() -> None:
    """Do not conflate HTTP callback payloads with rendered browser DOM; report exact blocker."""
    has_playwright = importlib.util.find_spec("playwright") is not None
    has_selenium = importlib.util.find_spec("selenium") is not None
    has_psutil = importlib.util.find_spec("psutil") is not None
    if not (has_playwright or (has_selenium and has_psutil)):
        pytest.skip(
            "Bloqueo DOM/navegador: sin Playwright ni Selenium/psutil disponibles offline en "
            ".venv; los callbacks HTTP in-process no sustituyen render en navegador y "
            "docs/tolerancias.md:105 mantiene S8 · Pantalla como pendiente."
        )
