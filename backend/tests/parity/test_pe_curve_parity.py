"""S6 PE curve and table parity tests against legacy MVP capture (F2-019).

Compares the PE output generated strictly by the modern backend (``sunergy.iv.calculate_pe_iv``
fed from ``build_preset_bundle`` -> ``validate_tmy_weather`` -> ``calculate_poa`` ->
``calculate_thermal_series`` -> ``calculate_electrical_series(..., combination="F")`` ->
``build_summary(..., combination="F", months=range(1, 13), drop_zeros=True)``, plus an isolated
S5->S6 run over ``PE_2019_8760.csv``) against the frozen legacy S6 capture in
``tests/fixtures/legacy/s6/`` (``PE_table.csv``, ``PE_figure.json``, and ``meta.json``).

Comparator choice (``ROADMAP.md`` §Método de trabajo #4):
- Uses ``sunergy.regression.compare_outputs`` for all numerical comparisons with per-magnitude
  ``atol``/``rtol`` and explicit record identifiers.

Separate components and explicit denominators in ``tests/fixtures/legacy/s6/``:
1. **Curva (``PE_figure.json``)**:
   - Captured: 5/5 condition line traces x 100 points = 500/500 ``(voltage_v, current_a)`` pairs
     (1,000/1,000 trace coordinates) and 5/5 MPP marker traces (5 ``v_mp``, 5 ``i_mp``, 5 ``p_mp``
     = 15/15 MPP scalars).
   - Not captured in ``s6/``: ``singlediode.i_x`` (0/5), ``singlediode.i_xx`` (0/5), discarded
     legacy reverse sweep (``i_b``, ``v_b``, intentionally omitted by ``iv.py``), and 2-module
     ``IV_R1``/``IV_R2`` (0 modules; ``s6`` is 1-module ``IV_R`` only).
2. **Tabla (``PE_table.csv``)**:
   - Captured: 5/5 rows x 8/8 columns = 40/40 cells (5 condition labels + 35 numeric 2-decimal
     values across 5 error-% columns, ``Irradiancia``, and ``T_cell``; 0 omitted).
3. **Rejilla**:
   - Voltage grid (``PE_figure.json`` + ``s6/meta.json`` ``model_solver_grid.grid``): 5/5 curves x
     100/100 uniform voltages in ``[0.0, v_oc]`` = 500/500 grid points (0 omitted).
   - PE input condition grid: 5/5 condition labels and 5/5 rounded 2-decimal ``(Irradiancia,
     T_cell)`` pairs in ``s6/PE_table.csv``; unrounded float64 S5 inputs ``(Geff, Tcell, Voc, Isc,
     Potencia, Vm, Im)`` are NOT in ``s6/`` (0/35 in ``s6/``, owned by ``s5/resume_IV.csv``).
4. **Parametros de ajuste (``fit_inputs``, ``fit_parameters``)**:
   - Captured numerically in ``s6/``: 0/10 ``fit_inputs`` and 0/6 ``fit_parameters`` (``s6/``
     records only solver name ``fit_cec_sam`` and preset ``Prueba(Temixco)``). Caveat:
     ``s6/meta.json`` lists ``gamma_pmp_percent_per_c.PE = -0.34`` from the GUI call site, whereas
     legacy ``Placa_Prueba`` discards it and uses ``-0.5`` (confirmed by ``PE_figure.json`` and
     ``PE_table.csv``).
5. **De Soto (``desoto_inputs``, ``desoto_parameters``)**:
   - Captured numerically for PE in ``s6/``: 0/50 ``desoto_inputs`` (5 x 10) and 0/25
     ``desoto_parameters`` (5 x 5); ``VE_table.csv`` belongs to VE only, and ``s6/meta.json``
     names only ``calcparams_desoto``. Modern De Soto parameters are checked for domain validity
     and implicit single-diode residual against all 500/500 ``PE_figure.json`` ``(V, I)`` points.

Tolerance provenance and derived margins:
- ``PE_table.csv``: ``atol=0.0, rtol=0.0`` (``docs/tolerancias.md`` §S6 ``IV_R``).
- Curve ``voltage_v`` (``V``): ``atol=1e-8, rtol=1e-9``; ``current_a`` (``A``): ``atol=1e-9,
  rtol=1e-9``; MPP ``p_mp`` (``W``): ``atol=1e-7, rtol=1e-9`` (``docs/tolerancias.md`` §S6
  ``IV_R``). Observed worst deviations: isolated ``0.0`` V / ``0.0`` A, full chain ``0.0`` V /
  ``1.776e-15`` A (2 ULPs on ``Temperatura maxima`` from S2 POA 1-ULP drift) and ``8.527e-14`` W.
- MPP ``v_mp`` (``V``) and ``i_mp`` (``A``): derived cross-``pvlib`` margin for ``pvlib 0.13.1``
  (``uv.lock``) vs ``pvlib 0.15.0`` (``s6/meta.json``). ``pvlib.singlediode(method='lambertw')``
  locates ``v_mp`` via golden-section search (``atol=1e-8``); near the flat peak ``dP/dV = 0``,
  ``O(1e-13)`` W power noise shifts ``(v_mp, i_mp)`` by up to ``2.587e-7`` V / ``9.709e-8`` A
  (both ``1.033e-8`` relative). Derived limits: ``v_mp`` ``atol=1e-8, rtol=1e-6`` and ``i_mp``
  ``atol=1e-9, rtol=1e-6`` (~97x margin over measured ``1.033e-8`` relative shift).
- Single-diode residual on captured points: ``6e-8`` A (Ubuntu CI run 47100668494,
  reported maximum ``2.8410493443931095e-08`` A, see ``docs/tolerancias.md`` §S6 MVP).
"""

import base64
import json
import math
import socket
from dataclasses import dataclass, replace
from math import expm1
from pathlib import Path
from typing import Any, Final, cast

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.contracts import Placa
from sunergy.electrical import calculate_electrical_series
from sunergy.iv import (
    LEGACY_IV_DESOTO_DEGDT,
    LEGACY_IV_DESOTO_EG_REF_EV,
    LEGACY_IV_FIT_CELLTYPE,
    LEGACY_IV_FIT_TEMP_REF_C,
    LEGACY_IV_GRID_POINTS,
    LEGACY_IV_SOLVER_METHOD,
    PE_TABLE_COLUMNS,
    PEIVResult,
    PEModuleIVResult,
    calculate_pe_iv,
)
from sunergy.model import DESOTO_NAMES, FIT_NAMES
from sunergy.plate import ManualPlateInput, build_manual_plate, build_preset_bundle
from sunergy.poa import calculate_poa
from sunergy.regression import (
    CaptureManifest,
    ComparisonOutput,
    ComparisonResult,
    QuantitySeries,
    QuantityTolerance,
    compare_outputs,
    verify_capture_artifacts,
)
from sunergy.summary import build_summary
from sunergy.thermal import FaimanParameters, calculate_thermal_series
from sunergy.weather import validate_tmy_weather

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
TMY_RAW_CSV: Final[Path] = ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"
TMY_META_JSON: Final[Path] = ROOT / "tests/fixtures/legacy/tmy/raw/meta.json"
MVP_PE_CSV: Final[Path] = ROOT / "tests/fixtures/legacy/mvp/PE_2019_8760.csv"
MVP_META_JSON: Final[Path] = ROOT / "tests/fixtures/legacy/mvp/meta.json"
S6_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/s6"
S6_PE_TABLE_CSV: Final[Path] = S6_DIR / "PE_table.csv"
S6_PE_FIGURE_JSON: Final[Path] = S6_DIR / "PE_figure.json"
S6_META_JSON: Final[Path] = S6_DIR / "meta.json"

MVP_LATITUDE_DEG: Final[float] = 18.84045
MVP_LONGITUDE_DEG: Final[float] = -99.23625
MVP_TILT_DEG: Final[float] = 18.84045
MVP_AZIMUTH_DEG: Final[float] = 180.0

EXPECTED_CONDITION_NAMES: Final[tuple[str, ...]] = (
    "Potencia Maxima",
    "Temperatura Minima",
    "Corriente maxima",
    "Temperatura maxima",
    "Irradiancia maxima",
)
EXPECTED_MPP_NAMES: Final[tuple[str, ...]] = tuple(f"Mpp {idx}" for idx in range(1, 6))
PE_TABLE_NUMERIC_COLUMNS: Final[tuple[str, ...]] = (
    "ISC (Error %)",
    "VOC (Error %)",
    "IM (Error %)",
    "VM (Error %)",
    "POT (Error %)",
    "Irradiancia",
    "T_cell",
)
PE_TABLE_UNITS: Final[dict[str, str]] = {
    "ISC (Error %)": "percent",
    "VOC (Error %)": "percent",
    "IM (Error %)": "percent",
    "VM (Error %)": "percent",
    "POT (Error %)": "percent",
    "Irradiancia": "W/m2",
    "T_cell": "degC",
}

CAPTURED_SDE_RESIDUAL_LIMIT_A: Final[float] = 6e-8

CURVE_VOLTAGE_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="V",
    absolute=1e-8,
    relative=1e-9,
    rationale="docs/tolerancias.md §S6 IV_R voltage tolerance (10 nV floor, 1e-9 relative)",
)
CURVE_CURRENT_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="A",
    absolute=1e-9,
    relative=1e-9,
    rationale="docs/tolerancias.md §S6 IV_R current tolerance (1 nA floor, 1e-9 relative)",
)
MPP_POWER_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="W",
    absolute=1e-7,
    relative=1e-9,
    rationale="docs/tolerancias.md §S6 IV_R power tolerance (100 nW floor, 1e-9 relative)",
)
# Derived cross-pvlib golden-section tolerance (pvlib 0.13.1 vs s6 capture pvlib 0.15.0):
# worst measured shift at flat MPP peak is 2.587e-7 V / 9.709e-8 A (1.033e-8 relative);
# rtol=1e-6 provides ~97x margin while p_mp stays within 1e-7 + 1e-9 * |p_mp|.
MPP_VOLTAGE_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="V",
    absolute=1e-8,
    relative=1e-6,
    rationale=(
        "Derived cross-pvlib golden-section MPP voltage margin (0.13.1 vs 0.15.0): "
        "worst measured 2.587e-7 V (1.033e-8 rel); rtol=1e-6 gives ~97x margin"
    ),
)
MPP_CURRENT_TOL: Final[QuantityTolerance] = QuantityTolerance(
    unit="A",
    absolute=1e-9,
    relative=1e-6,
    rationale=(
        "Derived cross-pvlib golden-section MPP current margin (0.13.1 vs 0.15.0): "
        "worst measured 9.709e-8 A (1.033e-8 rel); rtol=1e-6 gives ~97x margin"
    ),
)
EXACT_TABLE_TOLERANCES: Final[dict[str, QuantityTolerance]] = {
    col: QuantityTolerance(
        unit=PE_TABLE_UNITS[col],
        absolute=0.0,
        relative=0.0,
        rationale="docs/tolerancias.md §S6 IV_R exact 2-decimal rounded table equality",
    )
    for col in PE_TABLE_NUMERIC_COLUMNS
}


@dataclass(frozen=True)
class CapturedCurveTrace:
    """Decoded legacy PE_figure.json condition curve + its paired MPP marker."""

    name: str
    mpp_name: str
    voltage_v: tuple[float, ...]
    current_a: tuple[float, ...]
    v_mp_v: float
    i_mp_a: float
    p_mp_w: float


@dataclass(frozen=True)
class CurveParityReport:
    """Comparison summary for Curva (traces + MPP markers)."""

    line_trace_count: int
    marker_trace_count: int
    total_points_compared: int
    voltage_result: ComparisonResult
    current_result: ComparisonResult
    mpp_result: ComparisonResult
    max_abs_dv: float
    max_abs_di: float
    max_abs_dv_mp: float
    max_abs_di_mp: float
    max_abs_dp_mp: float
    problems: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return (
            not self.problems
            and self.voltage_result.passed
            and self.current_result.passed
            and self.mpp_result.passed
        )


@dataclass(frozen=True)
class TableParityReport:
    """Comparison summary for PE_table.csv."""

    row_count: int
    column_count: int
    numeric_result: ComparisonResult
    max_abs_diff: float
    problems: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.problems and self.numeric_result.passed


@dataclass(frozen=True)
class GridParityReport:
    """Comparison summary for Rejilla (voltage grid + S6-captured rounded condition pairs)."""

    curves_checked: int
    voltage_points_compared: int
    step_comparison: ComparisonResult
    max_step_diff_v: float
    max_endpoint_diff_v: float
    rounded_condition_pairs_compared: int
    unrounded_s5_inputs_in_s6: int
    problems: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.problems and self.step_comparison.passed


def _decode_plotly_array(raw: Any) -> tuple[float, ...]:
    if isinstance(raw, dict) and "bdata" in raw and "dtype" in raw:
        arr = np.frombuffer(base64.b64decode(raw["bdata"]), dtype=np.dtype(raw["dtype"]))
        return tuple(float(value) for value in arr)
    if isinstance(raw, list):
        return tuple(float(value) for value in raw)
    raise AssertionError(f"Unsupported Plotly trace array encoding: {type(raw).__name__}")


def _load_s6_capture() -> tuple[CaptureManifest, pd.DataFrame, tuple[CapturedCurveTrace, ...]]:
    manifest = CaptureManifest.model_validate_json(S6_META_JSON.read_bytes())
    verify_capture_artifacts(ROOT, manifest)
    table = pd.read_csv(S6_PE_TABLE_CSV, float_precision="round_trip")
    figure = json.loads(S6_PE_FIGURE_JSON.read_text(encoding="utf-8"))
    data = figure["data"]
    assert len(data) == 10
    traces: list[CapturedCurveTrace] = []
    for idx in range(5):
        line = data[2 * idx]
        marker = data[2 * idx + 1]
        assert line["mode"] == "lines"
        assert marker["mode"] == "markers"
        v_arr = _decode_plotly_array(line["x"])
        i_arr = _decode_plotly_array(line["y"])
        mpp_x = _decode_plotly_array(marker["x"])
        mpp_y = _decode_plotly_array(marker["y"])
        custom = _decode_plotly_array(marker["customdata"])
        assert len(mpp_x) == len(mpp_y) == len(custom) == 1
        traces.append(
            CapturedCurveTrace(
                name=str(line["name"]),
                mpp_name=str(marker["name"]),
                voltage_v=v_arr,
                current_a=i_arr,
                v_mp_v=mpp_x[0],
                i_mp_a=mpp_y[0],
                p_mp_w=custom[0],
            )
        )
    return manifest, table, tuple(traces)


def _compute_full_modern_pe_iv() -> PEIVResult:
    """Run S0 -> S1 -> S2 -> S3 -> S4 -> S5 -> S6 purely from modern code and raw TMY."""
    preset = build_preset_bundle()
    assert preset.faiman.to_parameters() == FaimanParameters(25.0, 6.84)
    weather = validate_tmy_weather(TMY_RAW_CSV)
    poa = calculate_poa(
        weather,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=MVP_TILT_DEG,
        azimuth=MVP_AZIMUTH_DEG,
    )
    g_frame = calculate_thermal_series(poa, preset.faiman.to_parameters())
    pe_annual = calculate_electrical_series(g_frame, preset.placa, combination="F")
    summary = build_summary(
        pe_annual,
        combination="F",
        months=tuple(range(1, 13)),
        drop_zeros=True,
    )
    return calculate_pe_iv(preset.placa, summary.resume)


def _compute_isolated_s5_s6_pe_iv() -> PEIVResult:
    """Run S5 -> S6 purely from modern code over frozen PE_2019_8760.csv."""
    preset = build_preset_bundle()
    pe_frame = pd.read_csv(MVP_PE_CSV, index_col=0, float_precision="round_trip")
    parsed_index = pd.to_datetime(pe_frame.index, format="ISO8601")
    pe_frame.index = pd.DatetimeIndex(parsed_index, name="Time")
    summary = build_summary(
        pe_frame,
        combination="F",
        months=tuple(range(1, 13)),
        drop_zeros=True,
    )
    return calculate_pe_iv(preset.placa, summary.resume)


def _compare_curves(
    ref_traces: tuple[CapturedCurveTrace, ...],
    cand_module: PEModuleIVResult,
) -> CurveParityReport:
    problems: list[str] = []
    if len(cand_module.curves) != len(ref_traces):
        problems.append(
            f"curve count mismatch: cand={len(cand_module.curves)} != ref={len(ref_traces)}"
        )

    ref_ids: list[str] = []
    cand_ids: list[str] = []
    ref_v_all: list[float] = []
    cand_v_all: list[float] = []
    ref_i_all: list[float] = []
    cand_i_all: list[float] = []

    for idx, (ref_t, cand_c) in enumerate(zip(ref_traces, cand_module.curves, strict=False)):
        if cand_c.label != ref_t.name:
            problems.append(f"curve[{idx}] label mismatch: {cand_c.label!r} != {ref_t.name!r}")
        if len(cand_c.voltage_v) != len(ref_t.voltage_v):
            problems.append(
                f"curve[{idx}] voltage count mismatch: "
                f"{len(cand_c.voltage_v)} != {len(ref_t.voltage_v)}"
            )
            continue
        if len(cand_c.current_a) != len(ref_t.current_a):
            problems.append(
                f"curve[{idx}] current count mismatch: "
                f"{len(cand_c.current_a)} != {len(ref_t.current_a)}"
            )
            continue
        for pt in range(len(ref_t.voltage_v)):
            ref_ids.append(f"curve[{idx}]:{ref_t.name}:pt{pt}")
            cand_ids.append(f"curve[{idx}]:{cand_c.label}:pt{pt}")
        ref_v_all.extend(ref_t.voltage_v)
        cand_v_all.extend(cand_c.voltage_v)
        ref_i_all.extend(ref_t.current_a)
        cand_i_all.extend(cand_c.current_a)

    voltage_result = compare_outputs(
        ComparisonOutput(
            identifiers=ref_ids,
            quantities={"voltage_v": QuantitySeries(unit="V", values=ref_v_all)},
        ),
        ComparisonOutput(
            identifiers=cand_ids,
            quantities={"voltage_v": QuantitySeries(unit="V", values=cand_v_all)},
        ),
        {"voltage_v": CURVE_VOLTAGE_TOL},
    )
    current_result = compare_outputs(
        ComparisonOutput(
            identifiers=ref_ids,
            quantities={"current_a": QuantitySeries(unit="A", values=ref_i_all)},
        ),
        ComparisonOutput(
            identifiers=cand_ids,
            quantities={"current_a": QuantitySeries(unit="A", values=cand_i_all)},
        ),
        {"current_a": CURVE_CURRENT_TOL},
    )

    mpp_ref_ids = [f"mpp[{idx}]:{tr.mpp_name}:{tr.name}" for idx, tr in enumerate(ref_traces)]
    mpp_cand_ids = [
        f"mpp[{idx}]:Mpp {idx + 1}:{c.label}" for idx, c in enumerate(cand_module.curves)
    ]
    mpp_result = compare_outputs(
        ComparisonOutput(
            identifiers=mpp_ref_ids,
            quantities={
                "v_mp": QuantitySeries(unit="V", values=[tr.v_mp_v for tr in ref_traces]),
                "i_mp": QuantitySeries(unit="A", values=[tr.i_mp_a for tr in ref_traces]),
                "p_mp": QuantitySeries(unit="W", values=[tr.p_mp_w for tr in ref_traces]),
            },
        ),
        ComparisonOutput(
            identifiers=mpp_cand_ids,
            quantities={
                "v_mp": QuantitySeries(unit="V", values=[c.v_mp_v for c in cand_module.curves]),
                "i_mp": QuantitySeries(unit="A", values=[c.i_mp_a for c in cand_module.curves]),
                "p_mp": QuantitySeries(unit="W", values=[c.p_mp_w for c in cand_module.curves]),
            },
        ),
        {"v_mp": MPP_VOLTAGE_TOL, "i_mp": MPP_CURRENT_TOL, "p_mp": MPP_POWER_TOL},
    )

    return CurveParityReport(
        line_trace_count=len(ref_traces),
        marker_trace_count=len(ref_traces),
        total_points_compared=len(ref_v_all),
        voltage_result=voltage_result,
        current_result=current_result,
        mpp_result=mpp_result,
        max_abs_dv=float(np.max(np.abs(np.array(cand_v_all) - np.array(ref_v_all)))),
        max_abs_di=float(np.max(np.abs(np.array(cand_i_all) - np.array(ref_i_all)))),
        max_abs_dv_mp=float(
            np.max(
                np.abs(
                    np.array([c.v_mp_v for c in cand_module.curves])
                    - np.array([tr.v_mp_v for tr in ref_traces])
                )
            )
        ),
        max_abs_di_mp=float(
            np.max(
                np.abs(
                    np.array([c.i_mp_a for c in cand_module.curves])
                    - np.array([tr.i_mp_a for tr in ref_traces])
                )
            )
        ),
        max_abs_dp_mp=float(
            np.max(
                np.abs(
                    np.array([c.p_mp_w for c in cand_module.curves])
                    - np.array([tr.p_mp_w for tr in ref_traces])
                )
            )
        ),
        problems=tuple(problems),
    )


def _compare_pe_table(ref_table: pd.DataFrame, cand_table: pd.DataFrame) -> TableParityReport:
    problems: list[str] = []
    if len(cand_table) != len(ref_table):
        problems.append(f"PE_table row count mismatch: {len(cand_table)} != {len(ref_table)}")
    if tuple(cand_table.columns) != tuple(ref_table.columns):
        problems.append(
            f"PE_table columns mismatch: {tuple(cand_table.columns)!r} != "
            f"{tuple(ref_table.columns)!r}"
        )
    if tuple(ref_table.columns) != PE_TABLE_COLUMNS:
        problems.append(f"PE_table unexpected reference columns: {tuple(ref_table.columns)!r}")

    ref_labels = ref_table["Condiciones"].astype(str).tolist()
    cand_labels = cand_table["Condiciones"].astype(str).tolist()
    if cand_labels != ref_labels:
        problems.append(f"PE_table Condiciones mismatch: {cand_labels!r} != {ref_labels!r}")

    ref_ids = [f"row{idx}:{lbl}" for idx, lbl in enumerate(ref_labels)]
    cand_ids = [f"row{idx}:{lbl}" for idx, lbl in enumerate(cand_labels)]
    numeric_result = compare_outputs(
        ComparisonOutput(
            identifiers=ref_ids,
            quantities={
                col: QuantitySeries(
                    unit=PE_TABLE_UNITS[col], values=ref_table[col].astype(float).tolist()
                )
                for col in PE_TABLE_NUMERIC_COLUMNS
            },
        ),
        ComparisonOutput(
            identifiers=cand_ids,
            quantities={
                col: QuantitySeries(
                    unit=PE_TABLE_UNITS[col], values=cand_table[col].astype(float).tolist()
                )
                for col in PE_TABLE_NUMERIC_COLUMNS
            },
        ),
        EXACT_TABLE_TOLERANCES,
    )
    max_abs = max(
        float(
            np.max(
                np.abs(
                    cand_table[col].to_numpy(dtype=np.float64)
                    - ref_table[col].to_numpy(dtype=np.float64)
                )
            )
        )
        for col in PE_TABLE_NUMERIC_COLUMNS
    )
    return TableParityReport(
        row_count=len(ref_table),
        column_count=len(ref_table.columns),
        numeric_result=numeric_result,
        max_abs_diff=max_abs,
        problems=tuple(problems),
    )


def _compare_grid(
    ref_traces: tuple[CapturedCurveTrace, ...],
    cand_module: PEModuleIVResult,
) -> GridParityReport:
    problems: list[str] = []
    if cand_module.effective_assumptions["grid_points"] != LEGACY_IV_GRID_POINTS:
        problems.append(
            f"effective grid_points={cand_module.effective_assumptions['grid_points']} != 100"
        )

    step_ids_ref: list[str] = []
    step_ids_cand: list[str] = []
    ref_steps: list[float] = []
    cand_steps: list[float] = []
    max_end_diff = 0.0

    for idx, (ref_t, cand_c) in enumerate(zip(ref_traces, cand_module.curves, strict=False)):
        if len(cand_c.voltage_v) != LEGACY_IV_GRID_POINTS or len(ref_t.voltage_v) != 100:
            problems.append(f"grid[{idx}] does not have 100 points")
            continue
        if cand_c.voltage_v[0] != 0.0 or ref_t.voltage_v[0] != 0.0:
            problems.append(
                f"grid[{idx}] start != 0.0: cand={cand_c.voltage_v[0]} ref={ref_t.voltage_v[0]}"
            )
        if cand_c.voltage_v[-1] != cand_c.v_oc_v:
            problems.append(f"grid[{idx}] endpoint {cand_c.voltage_v[-1]} != v_oc {cand_c.v_oc_v}")
        max_end_diff = max(max_end_diff, abs(cand_c.voltage_v[-1] - ref_t.voltage_v[-1]))

        cand_diff = np.diff(np.array(cand_c.voltage_v, dtype=np.float64))
        ref_diff = np.diff(np.array(ref_t.voltage_v, dtype=np.float64))
        # Uniform linspace step must be constant within float64 rounding (~1e-13 V).
        if float(np.max(cand_diff) - np.min(cand_diff)) > 1e-12:
            problems.append(f"grid[{idx}] candidate spacing is not uniform")
        for seg in range(len(ref_diff)):
            step_ids_ref.append(f"grid[{idx}]:{ref_t.name}:seg{seg}")
            step_ids_cand.append(f"grid[{idx}]:{cand_c.label}:seg{seg}")
        ref_steps.extend(float(v) for v in ref_diff)
        cand_steps.extend(float(v) for v in cand_diff)

    step_comparison = compare_outputs(
        ComparisonOutput(
            identifiers=step_ids_ref,
            quantities={"dv_step": QuantitySeries(unit="V", values=ref_steps)},
        ),
        ComparisonOutput(
            identifiers=step_ids_cand,
            quantities={"dv_step": QuantitySeries(unit="V", values=cand_steps)},
        ),
        {"dv_step": CURVE_VOLTAGE_TOL},
    )
    max_step_diff = (
        float(np.max(np.abs(np.array(cand_steps) - np.array(ref_steps)))) if ref_steps else 0.0
    )
    return GridParityReport(
        curves_checked=len(ref_traces),
        voltage_points_compared=sum(len(tr.voltage_v) for tr in ref_traces),
        step_comparison=step_comparison,
        max_step_diff_v=max_step_diff,
        max_endpoint_diff_v=max_end_diff,
        rounded_condition_pairs_compared=len(ref_traces),
        unrounded_s5_inputs_in_s6=0,
        problems=tuple(problems),
    )


def _check_fit_and_desoto_contracts_and_s6_gaps(
    manifest: CaptureManifest,
    ref_traces: tuple[CapturedCurveTrace, ...],
    cand_module: PEModuleIVResult,
) -> float:
    """Verify fit and De Soto contracts, record S6 capture absence, and check SDE residual."""
    solver_meta = str(manifest.model_solver_grid["solver"])
    assert "fit_cec_sam" in solver_meta
    assert "calcparams_desoto" in solver_meta
    assert "lambertw" in solver_meta

    # S6 capture explicitly omits numeric fit_inputs (0/10) and fit_parameters (0/6) and
    # PE desoto_inputs (0/50) / desoto_parameters (0/25); VE_table.csv belongs to VE only.
    assert "fit_parameters" not in manifest.model_solver_grid
    assert "desoto_parameters" not in manifest.model_solver_grid
    output_paths = {item.path for item in manifest.outputs}
    assert output_paths == {
        "tests/fixtures/legacy/s6/PE_table.csv",
        "tests/fixtures/legacy/s6/PE_figure.json",
        "tests/fixtures/legacy/s6/VE_table.csv",
        "tests/fixtures/legacy/s6/VE_figure.json",
    }

    # Verify modern fit_inputs / fit_parameters completeness and legacy Placa_Prueba semantics
    # (gamma_pmp = -0.5, NOT -0.34 from the unused GUI call argument in s6/meta.json).
    expected_fit_input_keys = {
        "celltype",
        "v_mp",
        "i_mp",
        "v_oc",
        "i_sc",
        "alpha_sc",
        "beta_voc",
        "gamma_pmp",
        "cells_in_series",
        "temp_ref",
    }
    assert set(cand_module.fit_inputs) == expected_fit_input_keys
    assert cand_module.fit_inputs["celltype"] == LEGACY_IV_FIT_CELLTYPE
    assert cand_module.fit_inputs["temp_ref"] == LEGACY_IV_FIT_TEMP_REF_C
    assert cand_module.fit_inputs["gamma_pmp"] == -0.5

    assert tuple(cand_module.fit_parameters) == FIT_NAMES
    assert all(math.isfinite(float(v)) for v in cand_module.fit_parameters.values())
    assert cand_module.fit_parameters["I_L_ref"] > 0.0
    assert cand_module.fit_parameters["I_o_ref"] > 0.0
    assert cand_module.fit_parameters["R_s"] >= 0.0
    assert cand_module.fit_parameters["R_sh_ref"] > 0.0
    assert cand_module.fit_parameters["a_ref"] > 0.0

    # Verify modern De Soto inputs/parameters and implicit SDE residual against PE_figure.json.
    assert cand_module.effective_assumptions["solver"] == LEGACY_IV_SOLVER_METHOD
    max_sde_residual = 0.0
    for curve, ref_trace in zip(cand_module.curves, ref_traces, strict=True):
        assert curve.desoto_inputs["EgRef"] == LEGACY_IV_DESOTO_EG_REF_EV
        assert curve.desoto_inputs["dEgdT"] == LEGACY_IV_DESOTO_DEGDT
        assert curve.desoto_inputs["alpha_sc"] == cand_module.placa.alpha_sc_percent_per_c
        assert tuple(curve.desoto_parameters) == DESOTO_NAMES
        params = curve.desoto_parameters
        assert all(math.isfinite(float(v)) and float(v) > 0.0 for v in params.values())
        for volt, curr in zip(ref_trace.voltage_v, ref_trace.current_a, strict=True):
            residual = (
                curr
                - params["photocurrent"]
                + params["saturation_current"]
                * expm1((volt + curr * params["resistance_series"]) / params["nNsVth"])
                + (volt + curr * params["resistance_series"]) / params["resistance_shunt"]
            )
            max_sde_residual = max(max_sde_residual, abs(residual))
    assert max_sde_residual < CAPTURED_SDE_RESIDUAL_LIMIT_A
    return max_sde_residual


def test_pe_curve_and_table_parity_against_s6_capture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full S0->S6 and isolated S5->S6 PE parity against tests/fixtures/legacy/s6/."""

    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline S6 PE parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    verify_capture_artifacts(ROOT, CaptureManifest.model_validate_json(TMY_META_JSON.read_bytes()))
    verify_capture_artifacts(ROOT, CaptureManifest.model_validate_json(MVP_META_JSON.read_bytes()))
    s6_manifest, ref_table, ref_traces = _load_s6_capture()

    assert tuple(tr.name for tr in ref_traces) == EXPECTED_CONDITION_NAMES
    assert tuple(tr.mpp_name for tr in ref_traces) == EXPECTED_MPP_NAMES

    full_result = _compute_full_modern_pe_iv()
    iso_result = _compute_isolated_s5_s6_pe_iv()

    for run_name, result in (("full_s0_s6", full_result), ("isolated_s5_s6", iso_result)):
        assert result.method == "PE"
        assert result.module_count == 1
        module = result.primary
        assert module.legacy_variant == "IV_R"

        curve_rep = _compare_curves(ref_traces, module)
        table_rep = _compare_pe_table(ref_table, module.table_dataframe())
        grid_rep = _compare_grid(ref_traces, module)
        max_sde_residual = _check_fit_and_desoto_contracts_and_s6_gaps(
            s6_manifest, ref_traces, module
        )

        print(
            f"\n[{run_name}] Denominadores F2-019 vs tests/fixtures/legacy/s6/:"
            f"\n  - Curva (PE_figure.json): {curve_rep.line_trace_count}/5 trazas linea "
            f"({curve_rep.total_points_compared}/500 puntos V,I), "
            f"{curve_rep.marker_trace_count}/5 marcadores Mpp (15/15 escalares v_mp,i_mp,p_mp); "
            f"omitidos por no existir en captura s6: i_x (0/5), i_xx (0/5), barrido inverso "
            f"descartado y 2 modulos IV_R1/IV_R2. "
            f"max|dV|={curve_rep.max_abs_dv:.3e} V, max|dI|={curve_rep.max_abs_di:.3e} A, "
            f"max|dV_mp|={curve_rep.max_abs_dv_mp:.3e} V, "
            f"max|dI_mp|={curve_rep.max_abs_di_mp:.3e} A, "
            f"max|dP_mp|={curve_rep.max_abs_dp_mp:.3e} W"
            f"\n  - Tabla (PE_table.csv): {table_rep.row_count}/5 filas x "
            f"{table_rep.column_count}/8 columnas = 40/40 celdas (0 omitidas); "
            f"max_abs_diff={table_rep.max_abs_diff:.3e}"
            f"\n  - Rejilla: malla de tension {grid_rep.curves_checked}/5 curvas x 100/100 pts = "
            f"{grid_rep.voltage_points_compared}/500 pts "
            f"(max_step_diff={grid_rep.max_step_diff_v:.3e} V, "
            f"max_end_diff={grid_rep.max_endpoint_diff_v:.3e} V); condiciones PE redondeadas "
            f"{grid_rep.rounded_condition_pairs_compared}/5 en PE_table.csv "
            f"(inputs S5 sin redondear en s6: {grid_rep.unrounded_s5_inputs_in_s6}/35, en s5/)"
            f"\n  - Ajuste (fit_cec_sam): 0/10 fit_inputs y 0/6 fit_parameters capturados en s6/ "
            f"(solo metadato solver/preset; nota gamma=-0.34 en meta.json vs -0.5 efectivo)"
            f"\n  - De Soto (calcparams_desoto): 0/50 desoto_inputs y 0/25 desoto_parameters PE "
            f"capturados en s6/ (VE_table.csv es exclusivo de VE); residuo implicito SDE sobre "
            f"500/500 puntos de PE_figure.json = {max_sde_residual:.3e} A"
        )

        assert curve_rep.passed, (
            f"{run_name} curve parity failed: problems={curve_rep.problems}, "
            f"V={curve_rep.voltage_result.problems}, I={curve_rep.current_result.problems}, "
            f"MPP={curve_rep.mpp_result.problems}"
        )
        assert table_rep.passed, (
            f"{run_name} table parity failed: problems={table_rep.problems}, "
            f"numeric={table_rep.numeric_result.problems}"
        )
        assert grid_rep.passed, (
            f"{run_name} grid parity failed: problems={grid_rep.problems}, "
            f"step={grid_rep.step_comparison.problems}"
        )


def test_pe_curve_parity_comparator_rejects_excess_and_gamma_mismatch() -> None:
    """Falsification checks: comparator rejects curve, MPP, table, grid, and gamma drift."""
    _, ref_table, ref_traces = _load_s6_capture()
    baseline = _compute_isolated_s5_s6_pe_iv().primary

    def _with_first_curve(curve_patch: Any) -> PEModuleIVResult:
        curves = (curve_patch, *baseline.curves[1:])
        return replace(baseline, curves=curves)

    c0 = baseline.curves[0]

    # 1) Curve current perturbation above CURVE_CURRENT_TOL fails on the perturbed trace/point.
    mutated_i = list(c0.current_a)
    mutated_i[10] += 1e-6
    bad_curve_rep = _compare_curves(
        ref_traces, _with_first_curve(replace(c0, current_a=tuple(mutated_i)))
    )
    assert not bad_curve_rep.passed
    assert any("current_a[10]" in prob for prob in bad_curve_rep.current_result.problems)

    # 2) MPP voltage perturbation above derived MPP_VOLTAGE_TOL fails.
    bad_mpp_metrics = dict(c0.metrics)
    bad_mpp_metrics["v_mp"] += 1e-3
    bad_mpp_rep = _compare_curves(
        ref_traces, _with_first_curve(replace(c0, metrics=bad_mpp_metrics))
    )
    assert not bad_mpp_rep.passed
    assert any("v_mp[0]" in prob for prob in bad_mpp_rep.mpp_result.problems)

    # 3) 0.01 perturbation on PE_table fails exact 0/0 table parity.
    bad_table = baseline.table_dataframe()
    bad_table.loc[0, "POT (Error %)"] = float(cast(float, bad_table.loc[0, "POT (Error %)"])) + 0.01
    bad_table_rep = _compare_pe_table(ref_table, bad_table)
    assert not bad_table_rep.passed
    assert any("POT (Error %)[0]" in prob for prob in bad_table_rep.numeric_result.problems)

    # 4) Broken voltage grid endpoint fails grid parity.
    bad_v = list(c0.voltage_v)
    bad_v[-1] += 0.1
    bad_grid_rep = _compare_grid(ref_traces, _with_first_curve(replace(c0, voltage_v=tuple(bad_v))))
    assert not bad_grid_rep.passed
    assert bad_grid_rep.problems

    # 5) Using gamma_pmp=-0.34 (erroneous GUI call arg in s6/meta.json) fails curve and table.
    preset_placa: Placa = build_preset_bundle().placa
    gamma_034_placa = build_manual_plate(
        ManualPlateInput(
            p_max_w=preset_placa.p_max_w,
            v_mp_v=preset_placa.v_mp_v,
            i_mp_a=preset_placa.i_mp_a,
            v_oc_v=preset_placa.v_oc_v,
            i_sc_a=preset_placa.i_sc_a,
            alpha_sc_percent_per_c=preset_placa.alpha_sc_percent_per_c,
            beta_voc_percent_per_c=preset_placa.beta_voc_percent_per_c,
            gamma_pmp_percent_per_c=-0.34,
            cells_in_series=preset_placa.cells_in_series,
            temp_ref_c=preset_placa.temp_ref_c,
            cell_type=preset_placa.cell_type,
        )
    )
    pe_frame = pd.read_csv(MVP_PE_CSV, index_col=0, float_precision="round_trip")
    parsed_index = pd.to_datetime(pe_frame.index, format="ISO8601")
    pe_frame.index = pd.DatetimeIndex(parsed_index, name="Time")
    s5_resume = build_summary(
        pe_frame, combination="F", months=tuple(range(1, 13)), drop_zeros=True
    ).resume
    wrong_gamma_mod = calculate_pe_iv(gamma_034_placa, s5_resume).primary
    assert not _compare_curves(ref_traces, wrong_gamma_mod).passed
    assert not _compare_pe_table(ref_table, wrong_gamma_mod.table_dataframe()).passed


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
