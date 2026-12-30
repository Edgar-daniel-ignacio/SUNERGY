"""D-02. Separate the historical caller difference, CEC translation and fit residuals."""

from pathlib import Path

import pandas as pd  # type: ignore[import-untyped]
import pvlib
import pytest

from sunergy.iv import (
    IVValidationError,
    VECondition,
    calculate_cec_iv_v1,
    calculate_pe_iv,
    simulate_iv_for_correction,
)
from sunergy.plate import build_preset_plate
from sunergy.regression import CaptureManifest, verify_capture_artifacts

ROOT = Path(__file__).resolve().parents[2]


def test_matched_alpha_translations() -> None:
    """Use all five S5 rows, including the duplicate. Hold the historical fit fixed."""
    folder = ROOT / "tests/fixtures/legacy/s5"
    verify_capture_artifacts(
        ROOT, CaptureManifest.model_validate_json((folder / "meta.json").read_bytes())
    )
    rows = pd.read_csv(folder / "resume_IV.csv", float_precision="round_trip")
    plate = build_preset_plate()
    assert len(rows) == 5
    rows.loc[len(rows)] = [
        "Synthetic STC",
        1000,
        25,
        plate.v_oc_v,
        plate.i_sc_a,
        plate.p_max_w,
        plate.v_mp_v,
        plate.i_mp_a,
    ]
    pe = calculate_pe_iv(plate, rows).primary
    assert pe.fit_inputs["celltype"] == "monoSi"
    assert pe.effective_assumptions["desoto_alpha_sc_legacy_raw"] == 0.01
    assert len(pe.curves) == len(rows)
    grid = [VECondition(r.Geff, r.Tcell, r.Condiciones) for r in rows.itertuples()]
    candidate = calculate_cec_iv_v1(plate, grid)
    print("\nCase | W/m² | °C | PE W | IV_sim W | CEC W (same fit) | CEC W (plate)")
    for curve, corrected in zip(pe.curves, candidate.curves, strict=True):
        assert corrected.condition_id == curve.condition_id
        g, t = curve.effective_irradiance_w_m2, curve.cell_temperature_c
        sim = simulate_iv_for_correction(plate, irradiance_w_m2=g, cell_temperature_c=t)
        assert sim.fit_inputs == pe.fit_inputs and sim.fit_parameters == pe.fit_parameters
        assert dict(sim.curve.desoto_inputs, alpha_sc=0.01) == curve.desoto_inputs
        assert sim.curve.desoto_inputs["alpha_sc"] == pytest.approx(0.000865)
        # S4 and the temperature inference each consume this output only.
        assert curve.desoto_parameters["nNsVth"] == sim.curve.desoto_parameters["nNsVth"]
        delta = (
            curve.desoto_parameters["photocurrent"] - sim.curve.desoto_parameters["photocurrent"]
        )
        # Absolute tolerance covers subtraction of two ampere-scale floats.
        assert delta == pytest.approx(g / 1000 * (0.01 - 0.000865) * (t - 25), abs=1e-13, rel=0)
        if t == 25:
            assert curve.p_mp_w == sim.curve.p_mp_w
        else:
            assert (curve.p_mp_w - sim.curve.p_mp_w) * (t - 25) > 0
        params = pvlib.pvsystem.calcparams_cec(g, t, pe.fit_inputs["alpha_sc"], **pe.fit_parameters)
        cec = pvlib.pvsystem.singlediode(*params, method="lambertw")
        if t == 25:
            assert cec["p_mp"] == curve.p_mp_w
        print(
            f"{curve.condition_id} | {g} | {t} | {curve.p_mp_w} | {sim.curve.p_mp_w} | "
            f"{cec['p_mp']} | {corrected.p_mp_w}"
        )


def test_cec_applies_adjust_once_and_exposes_stc_residuals() -> None:
    plate = build_preset_plate()
    grid = [VECondition(g, t, str(t)) for g, t in [(300, 15), (1000, 25), (950, 45)]]
    result = calculate_cec_iv_v1(plate, grid)
    assert result.model_id == "cec-sam-v1"
    assert result.fit_inputs["celltype"] == plate.cell_type == "polySi"
    assert result.fit_inputs["alpha_sc"] == 0.01 / 100 * 8.65
    assert result.fit_inputs["beta_voc"] == -0.31 / 100 * 37.85
    assert result.fit_inputs["gamma_pmp"] == -0.5
    fit = result.fit_parameters
    assert fit["Adjust"] != 0
    for point, curve in zip(grid, result.curves, strict=True):
        assert curve.condition_id == point.condition_id
        assert len(curve.voltage_v) == len(curve.current_a) == 100
        expected = pvlib.pvsystem.calcparams_cec(
            point.effective_irradiance_w_m2,
            point.cell_temperature_c,
            result.fit_inputs["alpha_sc"],
            **fit,
        )
        # The same pinned backend should give identical translated parameters.
        assert tuple(curve.desoto_parameters.values()) == expected
    stc = result.curves[1]
    assert stc.desoto_parameters["photocurrent"] == fit["I_L_ref"]
    assert result.stc_residuals == {
        "i_sc_a": stc.i_sc_a - plate.i_sc_a,
        "v_oc_v": stc.v_oc_v - plate.v_oc_v,
        "i_mp_a": stc.i_mp_a - plate.i_mp_a,
        "v_mp_v": stc.v_mp_v - plate.v_mp_v,
        "p_mp_w": stc.p_mp_w - plate.p_max_w,
    }
    # Resolve the 0.173865 A displacement to better than its last printed digit.
    # This is a solver diagnostic. Physical acceptance still needs independent data.
    assert stc.i_sc_a == pytest.approx(plate.i_sc_a * 1.01**2, rel=0, abs=1e-7)
    print("\nCEC plate fit", dict(result.fit_inputs), dict(fit))
    print("STC model minus plate", dict(result.stc_residuals))


def test_cec_rejects_ambiguous_reference_and_empty_grid() -> None:
    plate = build_preset_plate()
    with pytest.raises(IVValidationError, match="25 °C"):
        calculate_cec_iv_v1(plate.model_copy(update={"temp_ref_c": 45.0}), [VECondition(1000, 25)])
    with pytest.raises(IVValidationError, match="empty"):
        calculate_cec_iv_v1(plate, [])
