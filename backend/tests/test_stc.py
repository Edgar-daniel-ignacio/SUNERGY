"""Check the STC proposal against the plate and the implicit diode equation."""

from math import exp, expm1

import pytest

from sunergy.iv import IVCalculationError, IVValidationError
from sunergy.plate import build_preset_plate
from sunergy.stc import fit_stc_v1


@pytest.mark.parametrize("candidate_sheet", [False, True], ids=["preset", "candidate-sheet"])
def test_fit_enforces_endpoints_and_watts_but_reports_mpp_tradeoff(candidate_sheet: bool) -> None:
    plate = build_preset_plate()
    if candidate_sheet:
        plate = plate.model_copy(
            update={
                "alpha_sc_percent_per_c": 0.062,
                "beta_voc_percent_per_c": -0.330,
                "gamma_pmp_percent_per_c": -0.45,
            }
        )
    fit = fit_stc_v1(plate)
    assert fit.model_id == "stc-endpoints-v1"
    assert fit.baseline.model_id == "cec-sam-v1"
    assert fit.baseline.placa == plate
    assert fit.baseline.stc_residuals["i_sc_a"] == pytest.approx(0.173865, abs=1e-7, rel=0)
    curve = fit.curve
    assert curve.effective_irradiance_w_m2 == 1000
    assert curve.cell_temperature_c == 25
    # Numerical closure to one part per billion, independent of physical accuracy.
    assert curve.i_sc_a == pytest.approx(plate.i_sc_a, rel=1e-9)
    assert curve.v_oc_v == pytest.approx(plate.v_oc_v, rel=1e-9)
    assert curve.p_mp_w == pytest.approx(plate.p_max_w, rel=1e-9)
    assert curve.i_mp_a * curve.v_mp_v == pytest.approx(curve.p_mp_w, rel=1e-12)
    assert fit.stc_residuals == {
        "i_sc_a": curve.i_sc_a - plate.i_sc_a,
        "v_oc_v": curve.v_oc_v - plate.v_oc_v,
        "i_mp_a": curve.i_mp_a - plate.i_mp_a,
        "v_mp_v": curve.v_mp_v - plate.v_mp_v,
        "p_mp_w": curve.p_mp_w - plate.p_max_w,
    }
    assert curve.i_mp_a < plate.i_mp_a and curve.v_mp_v > plate.v_mp_v

    # Independently substitute the specified endpoints, MPP and complete grid
    # into IV-03. The 1e-10 A floor covers floating-point cancellation.
    il, io, rs, rsh, a = curve.desoto_parameters.values()
    assert il > plate.i_sc_a and io > 0 and rs >= 0
    assert rsh == fit.baseline.fit_parameters["R_sh_ref"]
    assert a == fit.baseline.fit_parameters["a_ref"]
    assert len(curve.voltage_v) == len(curve.current_a) == 100
    points = [(0.0, plate.i_sc_a), (plate.v_oc_v, 0.0), (curve.v_mp_v, curve.i_mp_a)]
    points.extend(zip(curve.voltage_v, curve.current_a, strict=True))
    for v, i in points:
        junction = v + i * rs
        residual = i - il + io * expm1(junction / a) + junction / rsh
        assert abs(residual) < 1e-10
    # IV-04 developer diagnostic, in A, for zero slope of power at the maximum.
    slope = io * exp((curve.v_mp_v + curve.i_mp_a * rs) / a) / a + 1 / rsh
    assert abs(curve.i_mp_a - curve.v_mp_v * slope / (1 + rs * slope)) < 1e-6


def test_preset_cannot_fit_all_four_ratings_if_ideality_is_at_least_one() -> None:
    """Necessary condition under a stated assumption, not a bound on all technologies."""
    plate = build_preset_plate()
    imp, vmp = plate.i_mp_a, plate.v_mp_v
    drop = plate.i_sc_a - imp
    # At MPP, junction conductance D = Imp/(Vmp - Rs*Imp) >= Imp/Vmp.
    # Subtract the short- and MPP-current equations at x = Vmp - Rs*drop:
    # drop = a*(D - 1/Rsh)*(1 - exp(-x/a)) + x/Rsh.
    # Since Rs < Vmp/Imp and a*(1-exp(-x/a)) increases with both a and x,
    # even the following lower bound exceeds the supplied current difference.
    a_min = plate.cells_in_series * plate.boltzmann_j_per_k * 298.15 / plate.elementary_charge_c
    x_min = vmp * (1 - drop / imp)
    assert x_min > 0
    assert drop < a_min * imp / vmp * -expm1(-x_min / a_min)


def test_rejects_ambiguous_stc_and_infeasible_power_instead_of_relaxing_ratings() -> None:
    plate = build_preset_plate()
    with pytest.raises(IVValidationError, match="25 °C"):
        fit_stc_v1(plate.model_copy(update={"temp_ref_c": 45.0}))
    with pytest.raises(IVValidationError, match="Rated watts"):
        fit_stc_v1(plate.model_copy(update={"p_max_w": plate.i_sc_a * plate.v_oc_v}))
    # Below Isc*Voc but beyond the maximum under the retained a and Rsh.
    with pytest.raises(IVCalculationError, match="nonnegative series resistance"):
        fit_stc_v1(plate.model_copy(update={"p_max_w": 300.0}))
