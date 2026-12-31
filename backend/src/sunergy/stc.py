"""Part II only. Constrain the two terminal ratings and peak power at STC."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import exp, expm1, isclose, isfinite
from types import MappingProxyType
from typing import Literal

import pvlib
from scipy.optimize import brentq  # type: ignore[import-untyped]

from sunergy.contracts import Placa
from sunergy.iv import (
    LEGACY_IV_SOLVER_METHOD,
    CECIVResult,
    IVCalculationError,
    IVValidationError,
    SimulatedIVCurve,
    VECondition,
    _solve_single_diode_curve,
    calculate_cec_iv_v1,
)


@dataclass(frozen=True)
class STCFit:
    """Keep the unconstrained CEC result and every signed model-minus-plate residual."""

    baseline: CECIVResult
    curve: SimulatedIVCurve
    stc_residuals: Mapping[str, float]
    model_id: Literal["stc-endpoints-v1"] = "stc-endpoints-v1"


def fit_stc_v1(placa: Placa) -> STCFit:
    """Fit Isc, Voc and rated watts at 1000 W/m² and 25 °C, leaving Imp and Vmp free.

    Retain the CEC shunt resistance and modified ideality voltage to close the
    underdetermined problem. The resulting curve is for STC comparison only.
    It establishes neither the specimen identity nor its temperature response.
    """
    baseline = calculate_cec_iv_v1(placa, [VECondition(1000, 25, "STC")])
    isc, voc, watts = placa.i_sc_a, placa.v_oc_v, placa.p_max_w
    a, rsh = baseline.fit_parameters["a_ref"], baseline.fit_parameters["R_sh_ref"]
    # A positive, strictly concave I(V) lies above the line between its endpoints.
    # At Voc/2 this already gives more than one quarter of the bounding rectangle.
    if not 0.25 * isc * voc < watts < isc * voc:
        raise IVValidationError("Rated watts must lie strictly between Isc*Voc/4 and Isc*Voc")
    if rsh <= voc / isc:
        raise IVCalculationError("CEC shunt resistance cannot support the zero-Rs endpoint")

    def currents(rs: float) -> tuple[float, float]:
        # Subtract the diode equations at open and short circuit. Scale by
        # exp(-Voc/a) to avoid ever evaluating the large forward exponential.
        gap = voc - isc * rs
        at_open = (isc - gap / rsh) / -expm1(-gap / a)  # Io * exp(Voc/a)
        io = at_open * exp(-voc / a)
        il = voc / rsh - at_open * expm1(-voc / a)
        if not (isfinite(il) and isfinite(io) and il > 0 and io > 0):
            raise IVCalculationError("Invalid endpoint-constrained diode currents")
        return il, io

    def power_error(rs: float) -> float:
        il, io = currents(rs)
        point = pvlib.pvsystem.singlediode(il, io, rs, rsh, a, method=LEGACY_IV_SOLVER_METHOD)
        return float(point["p_mp"]) - watts

    # Any positive-current point has V + I*Rs < Voc. At P = V*I this
    # implies Rs < V*(Voc - V)/P <= Voc²/(4P). Never admit negative Rs.
    try:
        rs = float(brentq(power_error, 0.0, voc**2 / (4 * watts)))
        il, io = currents(rs)
    except IVCalculationError:
        raise
    except (ArithmeticError, RuntimeError, ValueError) as exc:
        raise IVCalculationError("No converged STC fit with nonnegative series resistance") from exc

    reference = baseline.curves[0]
    curve = _solve_single_diode_curve(
        condition_id=reference.condition_id,
        label=reference.label,
        placa=placa,
        fit={"a_ref": a, "R_sh_ref": rsh, "I_L_ref": il, "I_o_ref": io, "R_s": rs},
        effective_irradiance_w_m2=reference.effective_irradiance_w_m2,
        cell_temperature_c=reference.cell_temperature_c,
        alpha_sc_desoto=reference.desoto_inputs["alpha_sc"],
    )
    # Recheck closure on the returned curve. The relative guard covers solver
    # roundoff and says nothing about the accuracy of physical measurements.
    if not all(
        isclose(actual, target, rel_tol=1e-9)
        for actual, target in ((curve.i_sc_a, isc), (curve.v_oc_v, voc), (curve.p_mp_w, watts))
    ):
        raise IVCalculationError("STC fit failed to recover the specified endpoints and power")
    residuals = {
        "i_sc_a": curve.i_sc_a - isc,
        "v_oc_v": curve.v_oc_v - voc,
        "i_mp_a": curve.i_mp_a - placa.i_mp_a,
        "v_mp_v": curve.v_mp_v - placa.v_mp_v,
        "p_mp_w": curve.p_mp_w - watts,
    }
    return STCFit(baseline, curve, MappingProxyType(residuals))
