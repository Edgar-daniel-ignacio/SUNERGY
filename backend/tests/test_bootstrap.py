"""Contract, legacy-parity, RNG-state, and orchestration tests for F2-024."""

import ast
import copy
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest
from scipy import stats  # type: ignore[import-untyped]
from scipy.stats import trim_mean  # type: ignore[import-untyped]

from sunergy.contracts import MeasurementBook, Placa
from sunergy.correction import (
    BOOTSTRAP_IVR_1_COLUMNS,
    BOOTSTRAP_IVR_COLUMNS,
    COMPROBACION_COLUMNS,
    COMPROBACION_PARAMETERS,
    LEGACY_BOOTSTRAP_DEFAULT_SEED,
    LEGACY_BOOTSTRAP_SAMPLES,
    LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE,
    LEGACY_BOOTSTRAP_TRIM_PROPORTION,
    LEGACY_COMPROBACION_CONFIDENCE_QUANTILE,
    LEGACY_COMPROBACION_DF,
    LEGACY_COMPROBACION_N,
    LEGACY_COMPROBACION_TOLERANCE_RATIO,
    REPRESENTATIVE_CURVE_DISABLED_CODE,
    REPRESENTATIVE_CURVE_ENABLED_CODE,
    Bootstrap,
    Bootstrap2,
    BootstrapRNGState,
    Comprobacion,
    CorrectionCalculationError,
    CorrectionValidationError,
    run_bootstrap,
    run_correction,
)
from sunergy.iv import simulate_iv_for_correction
from sunergy.measurements import (
    INFO_LEGACY_COLUMNS,
    LoadedMeasurementBook,
    MeasuredCurve,
    MeasurementInfoRow,
)
from sunergy.plate import build_preset_plate

ROOT = Path(__file__).resolve().parents[2]
LEGACY_MODULE_PATH = ROOT / "legacy/Input_File_DIV_Mac_Informe.py"


class _DummyFigure:
    """Minimal Plotly Figure stub so legacy Bootstrap/Bootstrap2 AST executes without UI libs."""

    def __init__(self) -> None:
        self.data: list[Any] = []

    def add_shape(self, *args: Any, **kwargs: Any) -> None:
        return None

    def add_vline(self, *args: Any, **kwargs: Any) -> None:
        return None

    def add_hline(self, *args: Any, **kwargs: Any) -> None:
        return None

    def add_trace(self, *args: Any, **kwargs: Any) -> None:
        return None

    def update_layout(self, *args: Any, **kwargs: Any) -> None:
        return None

    def update_xaxes(self, *args: Any, **kwargs: Any) -> None:
        return None

    def update_yaxes(self, *args: Any, **kwargs: Any) -> None:
        return None


def _load_legacy_bootstrap_namespace() -> dict[str, Any]:
    source = LEGACY_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    target_names = ("Bootstrap", "Bootstrap2", "Comprobacion")
    selected_nodes: list[ast.stmt] = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in target_names
    ]
    assert len(selected_nodes) == len(target_names)
    module_ast = ast.Module(body=selected_nodes, type_ignores=[])
    px_stub = SimpleNamespace(
        scatter=lambda *args, **kwargs: _DummyFigure(),
        colors=SimpleNamespace(sequential=SimpleNamespace(Plasma="Plasma")),
    )
    go_stub = SimpleNamespace(Scatter=lambda *args, **kwargs: object())
    namespace: dict[str, Any] = {
        "np": np,
        "pd": pd,
        "stats": stats,
        "trim_mean": trim_mean,
        "px": px_stub,
        "go": go_stub,
    }
    exec(compile(module_ast, str(LEGACY_MODULE_PATH), "exec"), namespace)
    return namespace


def _legacy_placa_dict(placa: Placa) -> dict[str, Any]:
    return {
        "Pmax": placa.p_max_w,
        "Vmax60": placa.v_mp_v,
        "Imax": placa.i_mp_a,
        "Voc": placa.v_oc_v,
        "Isc": placa.i_sc_a,
        "alpha": placa.alpha_sc_percent_per_c,
        "beta": placa.beta_voc_percent_per_c,
        "deltha": placa.gamma_pmp_percent_per_c,
        "cells_in_series": placa.cells_in_series,
        "temp_ref": placa.temp_ref_c,
        "cell_type": placa.cell_type,
    }


def _synthetic_bootstrap_table(
    placa: Placa,
    *,
    lengths: Sequence[int] = (180, 175, 170, 180, 172),
    wrap_nested: bool = False,
) -> dict[str, Any]:
    table: dict[str, Any] = {}
    for idx, n_pts in enumerate(lengths, start=1):
        scale_v = 0.995 + 0.0025 * (idx - 1)
        scale_i = 0.992 + 0.004 * (idx - 1)
        sim = simulate_iv_for_correction(
            placa,
            irradiance_w_m2=1000.0,
            cell_temperature_c=25.0,
            point_count=n_pts,
        )
        v_s = pd.Series(np.asarray(sim.voltage_v, dtype=np.float64) * scale_v)
        i_s = pd.Series(np.asarray(sim.current_a, dtype=np.float64) * scale_i)
        p_s = pd.Series(v_s.to_numpy() * i_s.to_numpy())
        entry: Any = [v_s, i_s, p_s]
        if wrap_nested and idx % 2 == 1:
            entry = [[entry]]
        table[f"Df{idx}"] = entry
    return table


def _synthetic_measurement_book(placa: Placa, *, count: int = 5) -> LoadedMeasurementBook:
    curves: list[MeasuredCurve] = []
    info_rows: list[MeasurementInfoRow] = []
    for idx in range(count):
        geff = 960.0 + 15.0 * idx
        tcell = 26.0 + 1.5 * idx
        sim = simulate_iv_for_correction(
            placa,
            irradiance_w_m2=geff,
            cell_temperature_c=tcell,
            point_count=160,
        )
        volts = tuple(float(v) for v in sim.voltage_v)
        amps = tuple(float(i) for i in sim.current_a)
        watts = tuple(float(p) for p in sim.power_w)
        curve_id = f"IV{idx + 1}"
        curves.append(
            MeasuredCurve(
                sheet_name=curve_id,
                curve_id=curve_id,
                volts=volts,
                amps=amps,
                watts=watts,
            )
        )
        info_rows.append(
            MeasurementInfoRow(
                row_index=idx,
                curve_sheet_name=curve_id,
                curve_id=curve_id,
                voc_v=max(volts),
                irrad1_w_m2=geff,
                temp1_c=tcell,
                temp2_c=tcell,
                isc_a=max(amps),
                power_w=max(watts),
                normalized="No",
                date_time=f"2024-01-01 12:0{idx}:00",
                raw_fields={
                    "CurveID": curve_id,
                    "Normalized": "No",
                    "Date/Time": f"2024-01-01 12:0{idx}:00",
                    "Power": max(watts),
                    "Isc": max(amps),
                    "Voc": max(volts),
                    "Ipeak": amps[int(np.argmax(watts))],
                    "Vpeak": volts[int(np.argmax(watts))],
                    "Fill Factor": 0.75,
                    "Irrad1": geff,
                    "Temp1": tcell,
                    "Temp2": tcell,
                    "Module": "MOD-TEST",
                },
            )
        )
    sheet_names = tuple([*(c.sheet_name for c in curves), "Info"])
    return LoadedMeasurementBook(
        raw_bytes=b"synthetic-book",
        sha256="b" * 64,
        byte_length=14,
        sheet_names=sheet_names,
        info_sheet_name="Info",
        info_columns=(*INFO_LEGACY_COLUMNS, "Module"),
        info_rows=tuple(info_rows),
        curves=tuple(curves),
        module_identity="MOD-TEST",
        source_path=None,
        contract=MeasurementBook(module_identity="MOD-TEST", sheet_names=sheet_names),
    )


def test_bootstrap_and_comprobacion_constants() -> None:
    assert LEGACY_BOOTSTRAP_SAMPLES == 3000
    assert LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE == 12
    assert LEGACY_BOOTSTRAP_TRIM_PROPORTION == 0.05
    assert LEGACY_COMPROBACION_N == 30
    assert LEGACY_COMPROBACION_DF == 29
    assert LEGACY_COMPROBACION_TOLERANCE_RATIO == 0.03
    assert LEGACY_COMPROBACION_CONFIDENCE_QUANTILE == 0.975
    assert LEGACY_BOOTSTRAP_DEFAULT_SEED == 0


def test_bootstrap_and_comprobacion_exact_legacy_ast_parity() -> None:
    legacy = _load_legacy_bootstrap_namespace()
    placa = build_preset_plate()
    placa_dict = _legacy_placa_dict(placa)
    tabla = _synthetic_bootstrap_table(placa, lengths=(180, 175, 170, 178), wrap_nested=True)
    tabla_legacy_copy = copy.deepcopy(tabla)

    seed = 202405
    np.random.seed(seed)
    captured_state = np.random.get_state()
    assert isinstance(captured_state, tuple)
    leg_ivr, leg_ivr_1, _ = legacy["Bootstrap"](tabla_legacy_copy, placa_dict, [1])
    leg_comp = legacy["Comprobacion"](leg_ivr, placa_dict)

    # Also capture consecutive Bootstrap2 run from the exact ending RNG state of legacy Bootstrap.
    leg_ivr2, leg_ivr2_1, _ = legacy["Bootstrap2"](copy.deepcopy(tabla), placa_dict)
    leg_comp2 = legacy["Comprobacion"](leg_ivr2, placa_dict)

    mod_res = Bootstrap(tabla, placa, [1], seed=seed)
    mod_comp = Comprobacion(mod_res.ivr_df, placa)

    assert mod_res.enabled is True
    assert mod_res.curve_count == 4
    assert mod_res.truncated_length == 170
    assert mod_res.sample_count == 3000
    assert mod_res.subsample_size == 12
    assert mod_res.trim_proportion == 0.05
    assert tuple(mod_res.ivr_df.columns) == BOOTSTRAP_IVR_COLUMNS
    assert tuple(mod_res.ivr_1_df.columns) == BOOTSTRAP_IVR_1_COLUMNS
    assert tuple(mod_comp.columns) == COMPROBACION_COLUMNS
    assert tuple(mod_comp["Parámetro"]) == COMPROBACION_PARAMETERS

    pd.testing.assert_frame_equal(mod_res.ivr_df, leg_ivr, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(mod_res.ivr_1_df, leg_ivr_1, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(mod_comp, leg_comp, rtol=0.0, atol=0.0)

    # Replay via captured initial state & chain to Bootstrap2 via ending_rng_state.
    assert mod_res.initial_rng_state is not None
    assert mod_res.ending_rng_state is not None
    replayed_res = Bootstrap(tabla, placa, [1], rng_state=captured_state)
    pd.testing.assert_frame_equal(replayed_res.ivr_df, leg_ivr, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(replayed_res.ivr_1_df, leg_ivr_1, rtol=0.0, atol=0.0)

    mod_res2 = Bootstrap2(tabla, placa, rng_state=mod_res.ending_rng_state)
    mod_comp2 = Comprobacion(mod_res2, placa)
    pd.testing.assert_frame_equal(mod_res2.ivr_df, leg_ivr2, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(mod_res2.ivr_1_df, leg_ivr2_1, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(mod_comp2, leg_comp2, rtol=0.0, atol=0.0)

    # Original nested Tabla must remain unmutated.
    assert isinstance(tabla["Df1"], list) and isinstance(tabla["Df1"][0], list)


def test_bootstrap_rng_state_preservation_reproducibility_and_isolation() -> None:
    placa = build_preset_plate()
    tabla = _synthetic_bootstrap_table(placa, lengths=(40, 32, 35))

    sentinel_seed = 987654
    np.random.seed(sentinel_seed)
    global_before = np.random.get_state()
    assert isinstance(global_before, tuple)

    res_default_a = Bootstrap(tabla, placa, [1])
    res_default_b = Bootstrap(tabla, placa, [1])
    global_after = np.random.get_state()
    assert isinstance(global_after, tuple)

    # Global NumPy RNG was not mutated by isolated RandomState execution.
    assert global_before[0] == global_after[0]
    assert np.array_equal(global_before[1], global_after[1])
    assert global_before[2:] == global_after[2:]

    assert res_default_a.initial_rng_state is not None
    assert res_default_a.initial_rng_state.seed == LEGACY_BOOTSTRAP_DEFAULT_SEED
    assert res_default_a.initial_rng_state.bit_generator == "MT19937"
    assert len(res_default_a.initial_rng_state.key) == 624
    assert res_default_a.initial_rng_state == res_default_b.initial_rng_state

    pd.testing.assert_frame_equal(res_default_a.ivr_df, res_default_b.ivr_df, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(
        res_default_a.ivr_1_df, res_default_b.ivr_1_df, rtol=0.0, atol=0.0
    )

    # Replaying directly from preserved initial_rng_state reproduces identically.
    res_from_state = Bootstrap(tabla, placa, [1], rng_state=res_default_a.initial_rng_state)
    pd.testing.assert_frame_equal(res_from_state.ivr_df, res_default_a.ivr_df, rtol=0.0, atol=0.0)

    # Using seed=None captures the caller's global state without mutating it.
    res_from_global = Bootstrap(tabla, placa, [1], seed=None)
    assert res_from_global.initial_rng_state is not None
    assert res_from_global.initial_rng_state.seed is None
    assert tuple(int(x) for x in global_before[1].tolist()) == res_from_global.initial_rng_state.key
    assert not res_from_global.ivr_df.equals(res_default_a.ivr_df)


def test_bootstrap_trimmed_mean_truncation_and_p3_formula() -> None:
    placa = build_preset_plate()
    # Deliberately set input power != V * I to verify legacy behavior:
    # Pstd comes from resampled input P, while IVR["P3"] is overwritten by V3 * I3.
    v1 = np.linspace(0.5, 40.0, 24)
    i1 = 8.0 * (1.0 - (v1 / 42.0) ** 3)
    p1 = v1 * i1 + 5.0
    v2 = np.linspace(0.6, 41.0, 18)
    i2 = 8.4 * (1.0 - (v2 / 43.0) ** 3)
    p2 = v2 * i2 + 9.0

    tabla = {
        "Df1": (v1, i1, p1),
        "Df2": (v2, i2, p2),
    }
    res = Bootstrap(tabla, placa, [1], seed=17)
    assert res.truncated_length == 18
    assert len(res.ivr_df) == 18
    assert len(res.ivr_1_df) == 18 + 95

    np.testing.assert_allclose(
        res.ivr_df["P3"].to_numpy(),
        (res.ivr_df["V3"] * res.ivr_df["I3"]).to_numpy(),
        rtol=0.0,
        atol=0.0,
    )

    # Verify position 0 against explicit 3000 x 12 RandomState draws and trim_mean(0.05).
    rng = np.random.RandomState(17)
    mv0 = rng.choice(np.array([v1[0], v2[0]]), size=(3000, 12), replace=True)
    mi0 = rng.choice(np.array([i1[0], i2[0]]), size=(3000, 12), replace=True)
    mp0 = rng.choice(np.array([p1[0], p2[0]]), size=(3000, 12), replace=True)
    assert res.ivr_df["V3"].iloc[0] == pytest.approx(float(mv0.mean(axis=1).mean()), rel=0, abs=0)
    assert res.ivr_df["I3"].iloc[0] == pytest.approx(float(mi0.mean(axis=1).mean()), rel=0, abs=0)
    assert res.ivr_df["Vstd"].iloc[0] == pytest.approx(
        float(trim_mean(mv0.std(axis=1, ddof=1), 0.05)), rel=0, abs=0
    )
    assert res.ivr_df["Istd"].iloc[0] == pytest.approx(
        float(trim_mean(mi0.std(axis=1, ddof=1), 0.05)), rel=0, abs=0
    )
    assert res.ivr_df["Pstd"].iloc[0] == pytest.approx(
        float(trim_mean(mp0.std(axis=1, ddof=1), 0.05)), rel=0, abs=0
    )


def test_comprobacion_n30_df29_and_3pct_band_boundaries() -> None:
    placa = build_preset_plate()
    ivr = pd.DataFrame(
        {
            "V3": [0.0, 20.0, placa.v_mp_v * 1.031, placa.v_oc_v * 0.969],
            "I3": [placa.i_sc_a + placa.i_sc_a * 0.03, 7.9, placa.i_mp_a * 0.969, 0.0],
            "Vstd": [0.05, 0.10, 0.25, 0.30],
            "Istd": [0.12, 0.08, 0.15, 0.02],
            "Pstd": [0.50, 1.20, 2.40, 0.10],
        }
    )
    ivr["P3"] = ivr["V3"] * ivr["I3"]

    comp = Comprobacion(ivr, placa)
    assert list(comp["Parámetro"]) == ["Voc", "Isc", "Pmax", "Vmax", "Imax"]

    t_crit = float(stats.t.ppf(0.975, 29))
    sqrt_30 = float(np.sqrt(30))

    voc_row = comp.loc[comp["Parámetro"] == "Voc"].iloc[0]
    assert voc_row["STC -3%"] == pytest.approx(placa.v_oc_v - placa.v_oc_v * 0.03, rel=0, abs=0)
    assert voc_row["STC +3%"] == pytest.approx(placa.v_oc_v + placa.v_oc_v * 0.03, rel=0, abs=0)
    assert voc_row["¿Dentro del Rango?"] == "No"
    expected_half = t_crit * (float(ivr["Vstd"].loc[ivr["V3"].idxmax()]) / sqrt_30)
    assert voc_row["IC 95% Max"] - voc_row["Medido"] == pytest.approx(expected_half, rel=1e-12)
    expected_res = f"{voc_row['Medido']:.3f} ± {(voc_row['IC 95% Max'] - voc_row['Medido']):.3f}"
    assert voc_row["Resultado"] == expected_res

    # Verify exact +/-3% boundary inclusion vs exclusion on Vmax / Imax / Isc.
    isc_row = comp.loc[comp["Parámetro"] == "Isc"].iloc[0]
    assert isc_row["¿Dentro del Rango?"] == "Sí"
    vmax_row = comp.loc[comp["Parámetro"] == "Vmax"].iloc[0]
    imax_row = comp.loc[comp["Parámetro"] == "Imax"].iloc[0]
    assert vmax_row["¿Dentro del Rango?"] == "No"
    assert imax_row["¿Dentro del Rango?"] == "No"


def test_run_bootstrap_end_to_end_across_actions_and_disabled_switch() -> None:
    placa = build_preset_plate()
    book = _synthetic_measurement_book(placa, count=5)

    for action in ("Medidos", "Simulados", "Simu_Med"):
        corr = run_correction(
            placa=placa,
            measurement_book=book,
            plate_identity="MOD-TEST",
            method="M2",
            measurement_mode="Completos",
            analysis_action=action,
            representative_curve=[REPRESENTATIVE_CURVE_ENABLED_CODE],
        )
        rep_out = run_bootstrap(corr, seed=7)
        assert rep_out.enabled is True
        assert rep_out.analysis_action == action
        if action in ("Medidos", "Simu_Med"):
            assert rep_out.measured is not None
            assert rep_out.measured.curve_count == 5
            assert not rep_out.measured_comprobacion_df.empty
            assert tuple(rep_out.measured_comprobacion_df.columns) == COMPROBACION_COLUMNS
        else:
            assert rep_out.measured is None
            assert rep_out.measured_comprobacion_df.empty

        if action in ("Simulados", "Simu_Med"):
            assert rep_out.simulated is not None
            assert rep_out.simulated.curve_count == 5
            assert not rep_out.simulated_comprobacion_df.empty
            assert tuple(rep_out.simulated_comprobacion_df.columns) == COMPROBACION_COLUMNS
        else:
            assert rep_out.simulated is None
            assert rep_out.simulated_comprobacion_df.empty

    corr_sm = run_correction(
        placa=placa,
        measurement_book=book,
        plate_identity="MOD-TEST",
        method="M2N",
        measurement_mode="Promedio",
        analysis_action="Simu_Med",
        representative_curve=[REPRESENTATIVE_CURVE_ENABLED_CODE],
    )
    disabled_out = run_bootstrap(corr_sm, switch=[REPRESENTATIVE_CURVE_DISABLED_CODE])
    assert disabled_out.enabled is False
    assert disabled_out.measured is None
    assert disabled_out.simulated is None
    assert disabled_out.measured_comprobacion_df.empty
    assert disabled_out.simulated_comprobacion_df.empty

    disabled_direct = Bootstrap({}, placa, [2])
    assert disabled_direct.enabled is False
    assert disabled_direct.ivr_df.empty
    assert disabled_direct.ivr_1_df.empty
    assert disabled_direct.initial_rng_state is None


def test_run_bootstrap_simu_med_exact_legacy_rng_continuation() -> None:
    legacy = _load_legacy_bootstrap_namespace()
    placa = build_preset_plate()
    placa_dict = _legacy_placa_dict(placa)
    book = _synthetic_measurement_book(placa, count=5)
    corr = run_correction(
        placa=placa,
        measurement_book=book,
        plate_identity="MOD-TEST",
        method="M2",
        measurement_mode="Completos",
        analysis_action="Simu_Med",
        representative_curve=[REPRESENTATIVE_CURVE_ENABLED_CODE],
    )
    tabla_corregidos, tabla_simuladas = corr.representative_curve.to_legacy_tables()

    seed = 7
    np.random.seed(seed)
    expected_initial_state = np.random.get_state()
    assert isinstance(expected_initial_state, tuple)
    leg_m_ivr, leg_m_ivr1, _ = legacy["Bootstrap"](copy.deepcopy(tabla_corregidos), placa_dict, [1])
    leg_m_comp = legacy["Comprobacion"](leg_m_ivr, placa_dict)
    leg_s_ivr, leg_s_ivr1, _ = legacy["Bootstrap2"](copy.deepcopy(tabla_simuladas), placa_dict)
    leg_s_comp = legacy["Comprobacion"](leg_s_ivr, placa_dict)

    # Sentinel global RNG state must remain untouched by seeded run_bootstrap.
    np.random.seed(987654)
    global_before = np.random.get_state()
    assert isinstance(global_before, tuple)

    rep_out = run_bootstrap(corr, seed=seed)

    global_after = np.random.get_state()
    assert isinstance(global_after, tuple)
    assert global_before[0] == global_after[0]
    assert np.array_equal(global_before[1], global_after[1])
    assert global_before[2:] == global_after[2:]

    assert rep_out.measured is not None
    assert rep_out.simulated is not None
    assert rep_out.measured.initial_rng_state is not None
    assert rep_out.measured.ending_rng_state is not None
    assert rep_out.simulated.initial_rng_state is not None
    assert rep_out.measured.initial_rng_state.seed == seed
    assert rep_out.measured.initial_rng_state.key == tuple(
        int(x) for x in expected_initial_state[1].tolist()
    )
    assert rep_out.simulated.initial_rng_state == rep_out.measured.ending_rng_state

    pd.testing.assert_frame_equal(rep_out.measured.ivr_df, leg_m_ivr, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(rep_out.measured.ivr_1_df, leg_m_ivr1, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(rep_out.measured_comprobacion_df, leg_m_comp, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(rep_out.simulated.ivr_df, leg_s_ivr, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(rep_out.simulated.ivr_1_df, leg_s_ivr1, rtol=0.0, atol=0.0)
    pd.testing.assert_frame_equal(rep_out.simulated_comprobacion_df, leg_s_comp, rtol=0.0, atol=0.0)

    # Continuing from caller's global RNG state (seed=None) also chains without mutating global RNG.
    np.random.seed(seed)
    rep_from_global = run_bootstrap(corr, seed=None)
    global_after_none = np.random.get_state()
    assert isinstance(global_after_none, tuple)
    assert np.array_equal(expected_initial_state[1], global_after_none[1])
    assert rep_from_global.measured is not None
    assert rep_from_global.simulated is not None
    assert rep_from_global.measured.initial_rng_state is not None
    assert rep_from_global.measured.initial_rng_state.seed is None
    assert rep_from_global.measured.initial_rng_state.key == tuple(
        int(x) for x in expected_initial_state[1].tolist()
    )
    assert rep_from_global.simulated.initial_rng_state == rep_from_global.measured.ending_rng_state
    pd.testing.assert_frame_equal(rep_from_global.simulated.ivr_df, leg_s_ivr, rtol=0.0, atol=0.0)

    # Explicit simulated_rng_state overrides automatic continuation when supplied.
    rep_override = run_bootstrap(
        corr,
        seed=seed,
        simulated_rng_state=rep_out.measured.initial_rng_state,
    )
    assert rep_override.simulated is not None
    assert rep_override.simulated.initial_rng_state == rep_out.measured.initial_rng_state


def test_bootstrap_and_comprobacion_validation_errors() -> None:
    placa = build_preset_plate()
    valid_table = _synthetic_bootstrap_table(placa, lengths=(12, 12))

    with pytest.raises(CorrectionValidationError):
        Bootstrap({}, placa, [1])
    with pytest.raises(CorrectionValidationError):
        Bootstrap({"Df1": valid_table["Df1"], "Df3": valid_table["Df2"]}, placa, [1])
    with pytest.raises(CorrectionValidationError):
        Bootstrap({"Df1": ([0.0, 1.0, 2.0, 3.0, 4.0], [1.0] * 5, [1.0] * 5)}, placa, [1])
    with pytest.raises(CorrectionValidationError):
        Bootstrap({"Df1": ([0.0] * 6, [1.0] * 6, [0.0] * 7)}, placa, [1])
    with pytest.raises(CorrectionValidationError):
        Bootstrap(valid_table, placa, [1], seed=-1)
    with pytest.raises(CorrectionValidationError):
        Bootstrap(valid_table, placa, [1], seed=True)
    with pytest.raises(CorrectionValidationError):
        Bootstrap(valid_table, placa, [1], rng_state=("MT19937", [1, 2], 0, 0, 0.0))
    with pytest.raises(CorrectionValidationError):
        Bootstrap(valid_table, {"Voc": 40.0}, [1])

    # Constant voltage triggers zero-slope polyfit failure.
    flat_v = np.ones(10, dtype=np.float64) * 20.0
    amps = np.linspace(8.0, 0.0, 10)
    with pytest.raises(CorrectionCalculationError):
        Bootstrap({"Df1": (flat_v, amps, flat_v * amps)}, placa, [1])

    with pytest.raises(CorrectionValidationError):
        Comprobacion(pd.DataFrame(), placa)
    with pytest.raises(CorrectionValidationError):
        Comprobacion(pd.DataFrame({"V3": [1.0], "I3": [1.0]}), placa)
    with pytest.raises(CorrectionValidationError):
        run_bootstrap("not-a-result")  # type: ignore[arg-type]
    assert isinstance(BootstrapRNGState(0, "MT19937", (0,) * 624, 624, 0, 0.0), BootstrapRNGState)
