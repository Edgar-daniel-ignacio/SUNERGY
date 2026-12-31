"""S6 I-V curve families (PE, VE, and uncorrected CI) with explicit contracts.

Anchored read-only to legacy/Input_File_DIV_Mac_Informe.py:4268-4671 (IV_R, IV_R1, IV_R2,
IV_R_VE), :5607-5769 (IV_CI), :6651-6867 (IV_CI2) and legacy/GIU_Final_Presetacion.py:83-90,
:398-410, :4260-4450, :5434-5757.

Uses a single shared CEC/SAM + De Soto + Lambert W core and one execution path per family
(no copied branches, no Dash/Plotly/HTTP/legacy imports, no disk I/O, no input mutation).
"""

from collections.abc import Mapping, Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Any, Final, Literal

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib

from sunergy.contracts import Placa
from sunergy.electrical import (
    CombinationSelector,
    ElectricalCombinationSpec,
    ElectricalValidationError,
    resolve_combination,
)
from sunergy.measurements import (
    CURVE_CANONICAL_COLUMNS,
    CURVE_LEGACY_ALIAS_COLUMNS,
    IdentityVerificationMode,
    LoadedMeasurementBook,
    MeasuredCurve,
    MeasurementInfoRow,
    MissingSheetError,
    PlateIdentityError,
    PlateIdentityValidation,
    validate_plate_workbook_identity,
)
from sunergy.model import (
    DESOTO_NAMES,
    FIT_NAMES,
    METRIC_NAMES,
    LegacyCalculationError,
    LegacyModuleParameters,
    fit_legacy_iv,
    legacy_fit_inputs,
)
from sunergy.thermal import ThermalModelKey

type IVMethod = Literal["PE", "VE", "CI"]
type PEVariant = Literal["IV_R", "IV_R1", "IV_R2"]
type DataOrigin = Literal["sensor", "measured", "derived", "simulated"]
type ChainStage = Literal["sensor", "derivado", "correccion"]

LEGACY_IV_GRID_POINTS: Final[int] = 100
LEGACY_IV_FIT_CELLTYPE: Final[str] = "monoSi"
LEGACY_IV_FIT_TEMP_REF_C: Final[float] = 25.0
LEGACY_REFERENCE_IRRADIANCE_W_M2: Final[float] = 1000.0
KELVIN_OFFSET_C: Final[float] = 273.15
LEGACY_IV_DESOTO_EG_REF_EV: Final[float] = 1.121
LEGACY_IV_DESOTO_DEGDT: Final[float] = -0.0002677
LEGACY_IV_SOLVER_METHOD: Final[str] = "lambertw"
LEGACY_VE_GAMMA_PMP_PERCENT_PER_C: Final[float] = -0.36

DEFAULT_VE_GRID: Final[tuple[tuple[float, float], ...]] = (
    (1098.160944, 57.447914),
    (375.491531, 24.069324),
    (1098.160944, 57.447914),
    (1073.095209, 67.377506),
    (1098.160944, 57.447914),
    (1001.0, 27.5),
)

PE_INPUT_COLUMNS: Final[tuple[str, ...]] = (
    "Condiciones",
    "Geff",
    "Tcell",
    "Voc",
    "Isc",
    "Potencia",
    "Vm",
    "Im",
)
PE_TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "Condiciones",
    "ISC (Error %)",
    "VOC (Error %)",
    "IM (Error %)",
    "VM (Error %)",
    "POT (Error %)",
    "Irradiancia",
    "T_cell",
)
VE_TABLE_COLUMNS: Final[tuple[str, ...]] = DESOTO_NAMES
CI_TABLE_COLUMNS: Final[tuple[str, ...]] = ("Condicion", "ISC", "VOC", "IMP", "VMP", "PMP")
CI2_TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "Condicion",
    "ISC(Error porcentual)",
    "VOC(Error porcentual)",
    "IMP(Error porcentual)",
    "VMP(Error porcentual)",
    "PMP(Error porcentual)",
)
CI2_MEASURED_CONDITION_LABEL: Final[str] = "Condicion de Medicion"

CI2_MODEL_ORDER: Final[tuple[ThermalModelKey, ...]] = ("faiman", "sandia", "noct")


class IVError(ValueError):
    """Base error raised when S6 I-V inputs or calculations fail."""


class IVValidationError(IVError):
    """Raised when S6 I-V inputs, grids, modules, or selections violate contracts."""


class IVCalculationError(IVError):
    """Raised when CEC/SAM fitting, De Soto translation, or error-table arithmetic fails."""


class IVCorrectionUnavailableError(NotImplementedError):
    """Raised when CI curve correction is requested before F2-022/F2-023 are wired."""


@dataclass(frozen=True)
class IVMethodSpec:
    """Declarative metadata for one S6 I-V curve family."""

    method: IVMethod
    legacy_functions: tuple[str, ...]
    supports_two_modules: bool
    table_columns: tuple[str, ...]
    requires_measurement_book: bool


IV_METHODS: Final[Mapping[IVMethod, IVMethodSpec]] = MappingProxyType(
    {
        "PE": IVMethodSpec(
            method="PE",
            legacy_functions=("IV_R", "IV_R1", "IV_R2"),
            supports_two_modules=True,
            table_columns=PE_TABLE_COLUMNS,
            requires_measurement_book=False,
        ),
        "VE": IVMethodSpec(
            method="VE",
            legacy_functions=("IV_R_VE",),
            supports_two_modules=True,
            table_columns=VE_TABLE_COLUMNS,
            requires_measurement_book=False,
        ),
        "CI": IVMethodSpec(
            method="CI",
            legacy_functions=("IV_CI", "IV_CI2"),
            supports_two_modules=True,
            table_columns=CI_TABLE_COLUMNS,
            requires_measurement_book=True,
        ),
    }
)


@dataclass(frozen=True)
class CI2ModelSpec:
    """Mapping between an active thermal model and its IV_CI2 annual columns/label."""

    model_key: ThermalModelKey
    pmax_column: str
    temperature_column: str
    condition_label: str


CI2_MODEL_SPECS: Final[Mapping[ThermalModelKey, CI2ModelSpec]] = MappingProxyType(
    {
        "faiman": CI2ModelSpec("faiman", "Pmax_F", "T_Feinman", "Potencia Maxima Feynman"),
        "sandia": CI2ModelSpec("sandia", "Pmax_S", "T_Sandia", "Potencia Maxima Sandia"),
        "noct": CI2ModelSpec("noct", "Pmax_NOCT", "T_NOCT", "Potencia Maxima NOCT"),
    }
)


def _require_finite_float(value: object, *, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        raise IVValidationError(f"{name} must be a real number, got {type(value).__name__}")
    numeric = float(value)
    if not isfinite(numeric):
        raise IVValidationError(f"{name} must be finite, got {value!r}")
    return numeric


def _require_non_empty_str(value: object, *, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IVValidationError(f"{name} must be a non-empty string")
    return value.strip()


def _require_placa(placa: object, *, name: str) -> Placa:
    if not isinstance(placa, Placa):
        raise IVValidationError(f"{name} must be a validated Placa, got {type(placa).__name__}")
    return placa


def _validate_gamma_percent_per_c(value: object, *, name: str) -> float:
    gamma = _require_finite_float(value, name=name)
    if not (-1.0 <= gamma <= 1.0):
        raise IVValidationError(f"{name} must be within [-1.0, 1.0] %/degC, got {gamma}")
    return gamma


def _round2(value: float) -> float:
    return float(np.round(value, 2))


def _fit_plate(
    placa: Placa,
    *,
    gamma_pmp_override: float | None = None,
    temp_ref_c: float | None = None,
    cell_type: str = LEGACY_IV_FIT_CELLTYPE,
) -> tuple[Mapping[str, str | float], Mapping[str, float]]:
    gamma_effective = (
        placa.gamma_pmp_percent_per_c if gamma_pmp_override is None else gamma_pmp_override
    )
    module = LegacyModuleParameters(
        v_mp_v=placa.v_mp_v,
        i_mp_a=placa.i_mp_a,
        v_oc_v=placa.v_oc_v,
        i_sc_a=placa.i_sc_a,
        alpha_sc_percent_per_c=placa.alpha_sc_percent_per_c,
        beta_voc_percent_per_c=placa.beta_voc_percent_per_c,
        gamma_pmp_percent_per_c=gamma_effective,
        cells_in_series=placa.cells_in_series,
    )
    fit_inputs = legacy_fit_inputs(module)
    if cell_type == LEGACY_IV_FIT_CELLTYPE and temp_ref_c in (None, LEGACY_IV_FIT_TEMP_REF_C):
        try:
            fit_params = fit_legacy_iv(module)
        except LegacyCalculationError as error:
            raise IVCalculationError(str(error)) from error
        return MappingProxyType(dict(fit_inputs)), MappingProxyType(dict(fit_params))

    fit_inputs["celltype"] = cell_type
    if temp_ref_c is not None:
        fit_inputs["temp_ref"] = float(temp_ref_c)
    try:
        values = pvlib.ivtools.sdm.fit_cec_sam(**fit_inputs)
    except (ValueError, RuntimeError, OverflowError) as error:
        raise IVCalculationError(f"CEC/SAM fit failed: {error}") from error
    raw_params = tuple(float(value) for value in values)
    if not all(isfinite(value) for value in raw_params):
        raise IVCalculationError("Nonfinite CEC/SAM fit output")
    fit_params = dict(zip(FIT_NAMES, raw_params, strict=True))
    if (
        fit_params["I_L_ref"] <= 0.0
        or fit_params["I_o_ref"] <= 0.0
        or fit_params["R_s"] < 0.0
        or fit_params["R_sh_ref"] <= 0.0
        or fit_params["a_ref"] <= 0.0
    ):
        raise IVCalculationError("CEC/SAM fit returned unsupported diode parameters")
    return MappingProxyType(fit_inputs), MappingProxyType(fit_params)


@dataclass(frozen=True)
class SimulatedIVCurve:
    """Single De Soto + Lambert W I-V curve and its scalar single-diode metrics."""

    condition_id: str
    label: str
    effective_irradiance_w_m2: float
    cell_temperature_c: float
    desoto_inputs: Mapping[str, float]
    desoto_parameters: Mapping[str, float]
    metrics: Mapping[str, float]
    voltage_v: tuple[float, ...]
    current_a: tuple[float, ...]

    @property
    def i_sc_a(self) -> float:
        return self.metrics["i_sc"]

    @property
    def v_oc_v(self) -> float:
        return self.metrics["v_oc"]

    @property
    def i_mp_a(self) -> float:
        return self.metrics["i_mp"]

    @property
    def v_mp_v(self) -> float:
        return self.metrics["v_mp"]

    @property
    def p_mp_w(self) -> float:
        return self.metrics["p_mp"]

    @property
    def mpp_point(self) -> tuple[float, float, float]:
        return (self.v_mp_v, self.i_mp_a, self.p_mp_w)


def _translate_desoto(
    *,
    fit: Mapping[str, float],
    effective_irradiance_w_m2: float,
    cell_temperature_c: float,
    alpha_sc_desoto: float,
) -> tuple[dict[str, float], dict[str, float]]:
    if effective_irradiance_w_m2 <= 0.0 or cell_temperature_c <= -KELVIN_OFFSET_C:
        raise IVCalculationError(
            "Positive effective irradiance and cell temperature > -273.15 degC required"
        )
    desoto_inputs: dict[str, float] = {
        "effective_irradiance": effective_irradiance_w_m2,
        "temp_cell": cell_temperature_c,
        "alpha_sc": alpha_sc_desoto,
        "a_ref": fit["a_ref"],
        "I_L_ref": fit["I_L_ref"],
        "I_o_ref": fit["I_o_ref"],
        "R_sh_ref": fit["R_sh_ref"],
        "R_s": fit["R_s"],
        "EgRef": LEGACY_IV_DESOTO_EG_REF_EV,
        "dEgdT": LEGACY_IV_DESOTO_DEGDT,
    }
    try:
        translated = pvlib.pvsystem.calcparams_desoto(**desoto_inputs)
    except (ValueError, RuntimeError, OverflowError, ZeroDivisionError) as error:
        raise IVCalculationError(f"De Soto translation failed: {error}") from error
    translated_tuple = tuple(float(value) for value in translated)
    if not all(isfinite(value) for value in translated_tuple):
        raise IVCalculationError("Nonfinite De Soto translation output")
    return desoto_inputs, dict(zip(DESOTO_NAMES, translated_tuple, strict=True))


def _solve_single_diode_curve(
    *,
    condition_id: str,
    label: str,
    placa: Placa,
    fit: Mapping[str, float],
    effective_irradiance_w_m2: float,
    cell_temperature_c: float,
    alpha_sc_desoto: float | None = None,
    grid_points: int = LEGACY_IV_GRID_POINTS,
) -> SimulatedIVCurve:
    alpha_arg = placa.alpha_sc_percent_per_c if alpha_sc_desoto is None else alpha_sc_desoto
    desoto_inputs, desoto_parameters = _translate_desoto(
        fit=fit,
        effective_irradiance_w_m2=effective_irradiance_w_m2,
        cell_temperature_c=cell_temperature_c,
        alpha_sc_desoto=alpha_arg,
    )
    try:
        raw_metrics = pvlib.pvsystem.singlediode(
            method=LEGACY_IV_SOLVER_METHOD, **desoto_parameters
        )
        metrics = {key: float(raw_metrics[key]) for key in METRIC_NAMES}
        if not all(isfinite(value) for value in metrics.values()):
            raise IVCalculationError("Nonfinite single-diode metrics output")
        voltage_arr = np.linspace(0.0, metrics["v_oc"], grid_points)
        current_arr = pvlib.pvsystem.i_from_v(
            voltage=voltage_arr,
            method=LEGACY_IV_SOLVER_METHOD,
            **desoto_parameters,
        )
        voltage_v = tuple(float(value) for value in voltage_arr)
        current_a = tuple(float(value) for value in current_arr)
        if not (
            all(isfinite(value) for value in voltage_v)
            and all(isfinite(value) for value in current_a)
        ):
            raise IVCalculationError("Nonfinite I-V grid points returned by solver")
    except IVCalculationError:
        raise
    except (ValueError, RuntimeError, OverflowError, ZeroDivisionError) as error:
        raise IVCalculationError(f"Single-diode curve calculation failed: {error}") from error

    return SimulatedIVCurve(
        condition_id=condition_id,
        label=label,
        effective_irradiance_w_m2=effective_irradiance_w_m2,
        cell_temperature_c=cell_temperature_c,
        desoto_inputs=MappingProxyType(desoto_inputs),
        desoto_parameters=MappingProxyType(desoto_parameters),
        metrics=MappingProxyType(metrics),
        voltage_v=voltage_v,
        current_a=current_a,
    )


def _base_effective_assumptions(
    placa: Placa,
    *,
    gamma_effective: float,
    gamma_overridden: bool = False,
    fit_temp_ref_c: float = LEGACY_IV_FIT_TEMP_REF_C,
    desoto_alpha_sc: float | None = None,
    grid_points: int = LEGACY_IV_GRID_POINTS,
) -> Mapping[str, str | float | int | bool]:
    alpha = (
        {"desoto_alpha_sc_legacy_raw": placa.alpha_sc_percent_per_c}
        if desoto_alpha_sc is None
        else {"desoto_alpha_sc_a_per_c": desoto_alpha_sc}
    )
    return MappingProxyType(
        {
            "fit_cell_type": LEGACY_IV_FIT_CELLTYPE,
            "source_cell_type": placa.cell_type,
            "fit_temp_ref_c": fit_temp_ref_c,
            "source_temp_ref_c": placa.temp_ref_c,
            "desoto_temp_ref_c": LEGACY_IV_FIT_TEMP_REF_C,
            **alpha,
            "gamma_pmp_plate_percent_per_c": placa.gamma_pmp_percent_per_c,
            "gamma_pmp_effective_percent_per_c": gamma_effective,
            "gamma_overridden": gamma_overridden,
            "eg_ref_ev": LEGACY_IV_DESOTO_EG_REF_EV,
            "deg_dt_per_k": LEGACY_IV_DESOTO_DEGDT,
            "grid_points": grid_points,
            "solver": LEGACY_IV_SOLVER_METHOD,
        }
    )


# ---------------------------------------------------------------------------
# Family 1: PE (IV_R, IV_R1, IV_R2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PECondition:
    """Single S5-to-S6 statistical condition row for PE curves (IV_R / IV_R1 / IV_R2)."""

    condition_id: str
    effective_irradiance_w_m2: float
    cell_temperature_c: float
    comparison_v_oc_v: float
    comparison_i_sc_a: float
    comparison_p_mp_w: float
    comparison_v_mp_v: float
    comparison_i_mp_a: float

    def __post_init__(self) -> None:
        cid = _require_non_empty_str(self.condition_id, name="condition_id")
        geff = _require_finite_float(
            self.effective_irradiance_w_m2, name="effective_irradiance_w_m2"
        )
        tcell = _require_finite_float(self.cell_temperature_c, name="cell_temperature_c")
        voc = _require_finite_float(self.comparison_v_oc_v, name="comparison_v_oc_v")
        isc = _require_finite_float(self.comparison_i_sc_a, name="comparison_i_sc_a")
        pmp = _require_finite_float(self.comparison_p_mp_w, name="comparison_p_mp_w")
        vmp = _require_finite_float(self.comparison_v_mp_v, name="comparison_v_mp_v")
        imp = _require_finite_float(self.comparison_i_mp_a, name="comparison_i_mp_a")
        if geff <= 0.0:
            raise IVValidationError(f"Geff for condition {cid!r} must be > 0, got {geff}")
        if tcell <= -273.15:
            raise IVValidationError(
                f"Tcell for condition {cid!r} must be > -273.15 degC, got {tcell}"
            )
        if voc < 0.0 or isc < 0.0 or pmp < 0.0 or vmp < 0.0 or imp < 0.0:
            raise IVValidationError(
                f"Comparison magnitudes for condition {cid!r} must be nonnegative"
            )
        object.__setattr__(self, "condition_id", cid)
        object.__setattr__(self, "effective_irradiance_w_m2", geff)
        object.__setattr__(self, "cell_temperature_c", tcell)
        object.__setattr__(self, "comparison_v_oc_v", voc)
        object.__setattr__(self, "comparison_i_sc_a", isc)
        object.__setattr__(self, "comparison_p_mp_w", pmp)
        object.__setattr__(self, "comparison_v_mp_v", vmp)
        object.__setattr__(self, "comparison_i_mp_a", imp)


def _pe_condition_from_mapping(row: Mapping[str, Any], *, index: int) -> PECondition:
    if set(PE_INPUT_COLUMNS).issubset(row.keys()):
        return PECondition(
            condition_id=str(row["Condiciones"]),
            effective_irradiance_w_m2=row["Geff"],
            cell_temperature_c=row["Tcell"],
            comparison_v_oc_v=row["Voc"],
            comparison_i_sc_a=row["Isc"],
            comparison_p_mp_w=row["Potencia"],
            comparison_v_mp_v=row["Vm"],
            comparison_i_mp_a=row["Im"],
        )
    canonical_keys = {
        "condition_id",
        "effective_irradiance_w_m2",
        "cell_temperature_c",
        "comparison_v_oc_v",
        "comparison_i_sc_a",
        "comparison_p_mp_w",
        "comparison_v_mp_v",
        "comparison_i_mp_a",
    }
    if canonical_keys.issubset(row.keys()):
        return PECondition(
            condition_id=str(row["condition_id"]),
            effective_irradiance_w_m2=row["effective_irradiance_w_m2"],
            cell_temperature_c=row["cell_temperature_c"],
            comparison_v_oc_v=row["comparison_v_oc_v"],
            comparison_i_sc_a=row["comparison_i_sc_a"],
            comparison_p_mp_w=row["comparison_p_mp_w"],
            comparison_v_mp_v=row["comparison_v_mp_v"],
            comparison_i_mp_a=row["comparison_i_mp_a"],
        )
    raise IVValidationError(
        f"PE condition row {index} is missing required columns {PE_INPUT_COLUMNS}"
    )


def normalize_pe_conditions(
    conditions: pd.DataFrame | Sequence[PECondition | Mapping[str, Any]],
) -> tuple[PECondition, ...]:
    """Validate and normalize PE condition rows without mutating caller inputs."""
    if isinstance(conditions, pd.DataFrame):
        if conditions.empty:
            raise IVValidationError("PE conditions DataFrame cannot be empty")
        if conditions.columns.has_duplicates:
            raise IVValidationError("PE conditions DataFrame contains duplicate columns")
        missing = [col for col in PE_INPUT_COLUMNS if col not in conditions.columns]
        if missing:
            raise IVValidationError(
                "PE conditions DataFrame is missing required columns: " + ", ".join(missing)
            )
        parsed: list[PECondition] = []
        for idx, (_, row) in enumerate(conditions.iterrows()):
            raw_id = row["Condiciones"]
            if not isinstance(raw_id, str) or not raw_id.strip():
                raise IVValidationError(
                    f"PE conditions row {idx} must have non-empty string 'Condiciones'"
                )
            parsed.append(_pe_condition_from_mapping(row.to_dict(), index=idx))
        return tuple(parsed)

    if isinstance(conditions, Sequence) and not isinstance(conditions, (str, bytes, bytearray)):
        if not conditions:
            raise IVValidationError("PE conditions sequence cannot be empty")
        normalized: list[PECondition] = []
        for idx, item in enumerate(conditions):
            if isinstance(item, PECondition):
                normalized.append(item)
            elif isinstance(item, Mapping):
                normalized.append(_pe_condition_from_mapping(item, index=idx))
            else:
                raise IVValidationError(
                    f"PE condition item {idx} must be PECondition or mapping, "
                    f"got {type(item).__name__}"
                )
        return tuple(normalized)

    raise IVValidationError(
        f"PE conditions must be a DataFrame or sequence, got {type(conditions).__name__}"
    )


@dataclass(frozen=True)
class PEModuleIVResult:
    """Single-module PE result covering IV_R (1 module) or IV_R1 / IV_R2 (2 modules)."""

    module_index: Literal[1, 2]
    legacy_variant: PEVariant
    placa: Placa
    fit_inputs: Mapping[str, str | float]
    fit_parameters: Mapping[str, float]
    effective_assumptions: Mapping[str, str | float | int | bool]
    curves: tuple[SimulatedIVCurve, ...]
    table_columns: tuple[str, ...]
    table_records: tuple[tuple[str | float, ...], ...]

    def table_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame matching legacy IV_R / IV_R1 / IV_R2 error table shape."""
        return pd.DataFrame([list(row) for row in self.table_records], columns=self.table_columns)


@dataclass(frozen=True)
class PEIVResult:
    """Combined S6 PE output for 1 module (IV_R) or 2 modules (IV_R1 + IV_R2)."""

    method: Literal["PE"]
    modules: tuple[PEModuleIVResult, ...]

    @property
    def module_count(self) -> Literal[1, 2]:
        return 1 if len(self.modules) == 1 else 2

    @property
    def primary(self) -> PEModuleIVResult:
        return self.modules[0]

    @property
    def secondary(self) -> PEModuleIVResult | None:
        return self.modules[1] if len(self.modules) == 2 else None


def _compute_pe_module(
    *,
    module_index: Literal[1, 2],
    legacy_variant: PEVariant,
    placa: Placa,
    conditions: tuple[PECondition, ...],
) -> PEModuleIVResult:
    fit_inputs, fit_params = _fit_plate(placa)
    curves: list[SimulatedIVCurve] = []
    rows: list[tuple[str | float, ...]] = []
    for cond in conditions:
        curve = _solve_single_diode_curve(
            condition_id=cond.condition_id,
            label=cond.condition_id,
            placa=placa,
            fit=fit_params,
            effective_irradiance_w_m2=cond.effective_irradiance_w_m2,
            cell_temperature_c=cond.cell_temperature_c,
        )
        predicted = (
            curve.i_sc_a,
            curve.v_oc_v,
            curve.i_mp_a,
            curve.v_mp_v,
            curve.p_mp_w,
        )
        if any(value <= 0.0 for value in predicted):
            raise IVCalculationError(
                f"PE error table for condition {cond.condition_id!r} has non-positive denominator"
            )
        compared = (
            cond.comparison_i_sc_a,
            cond.comparison_v_oc_v,
            cond.comparison_i_mp_a,
            cond.comparison_v_mp_v,
            cond.comparison_p_mp_w,
        )
        errors = tuple(
            _round2((abs(sim_val - cmp_val) / sim_val) * 100.0)
            for sim_val, cmp_val in zip(predicted, compared, strict=True)
        )
        rows.append(
            (
                cond.condition_id,
                *errors,
                _round2(cond.effective_irradiance_w_m2),
                _round2(cond.cell_temperature_c),
            )
        )
        curves.append(curve)

    return PEModuleIVResult(
        module_index=module_index,
        legacy_variant=legacy_variant,
        placa=placa,
        fit_inputs=fit_inputs,
        fit_parameters=fit_params,
        effective_assumptions=_base_effective_assumptions(
            placa, gamma_effective=placa.gamma_pmp_percent_per_c
        ),
        curves=tuple(curves),
        table_columns=PE_TABLE_COLUMNS,
        table_records=tuple(rows),
    )


def calculate_pe_iv(
    placa: Placa,
    conditions: pd.DataFrame | Sequence[PECondition | Mapping[str, Any]],
    *,
    second_placa: Placa | None = None,
    second_conditions: pd.DataFrame | Sequence[PECondition | Mapping[str, Any]] | None = None,
) -> PEIVResult:
    """Calculate PE I-V curves for 1 module (IV_R) or 2 modules (IV_R1 + IV_R2).

    Both module slots share the exact same single-diode kernel and table builder, fixing
    legacy B-02 where module 2's table was computed with module 1's plate and conditions.
    """
    primary_placa = _require_placa(placa, name="placa")
    primary_conditions = normalize_pe_conditions(conditions)

    if (second_placa is None) != (second_conditions is None):
        raise IVValidationError(
            "Both second_placa and second_conditions must be supplied together for 2-module PE"
        )

    if second_placa is None:
        return PEIVResult(
            method="PE",
            modules=(
                _compute_pe_module(
                    module_index=1,
                    legacy_variant="IV_R",
                    placa=primary_placa,
                    conditions=primary_conditions,
                ),
            ),
        )

    assert second_conditions is not None
    secondary_placa = _require_placa(second_placa, name="second_placa")
    secondary_conditions = normalize_pe_conditions(second_conditions)
    return PEIVResult(
        method="PE",
        modules=(
            _compute_pe_module(
                module_index=1,
                legacy_variant="IV_R1",
                placa=primary_placa,
                conditions=primary_conditions,
            ),
            _compute_pe_module(
                module_index=2,
                legacy_variant="IV_R2",
                placa=secondary_placa,
                conditions=secondary_conditions,
            ),
        ),
    )


# ---------------------------------------------------------------------------
# Family 2: VE (IV_R_VE)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VECondition:
    """Single user-supplied (Geff, Tcell) pair for VE curves (IV_R_VE)."""

    effective_irradiance_w_m2: float
    cell_temperature_c: float
    condition_id: str | None = None

    def __post_init__(self) -> None:
        geff = _require_finite_float(
            self.effective_irradiance_w_m2, name="effective_irradiance_w_m2"
        )
        tcell = _require_finite_float(self.cell_temperature_c, name="cell_temperature_c")
        if geff <= 0.0:
            raise IVValidationError(f"VE Geff must be > 0, got {geff}")
        if tcell <= -273.15:
            raise IVValidationError(f"VE Tcell must be > -273.15 degC, got {tcell}")
        normalized_id: str | None = None
        if self.condition_id is not None:
            normalized_id = _require_non_empty_str(self.condition_id, name="condition_id")
        object.__setattr__(self, "effective_irradiance_w_m2", geff)
        object.__setattr__(self, "cell_temperature_c", tcell)
        object.__setattr__(self, "condition_id", normalized_id)

    @property
    def label(self) -> str:
        """Trace label matching legacy IV_R_VE format unless explicitly named."""
        if self.condition_id is not None:
            return self.condition_id
        return f"T :{self.cell_temperature_c}, I :{self.effective_irradiance_w_m2}"


def _ve_condition_from_item(item: Any, *, index: int) -> VECondition:
    if isinstance(item, VECondition):
        return item
    if isinstance(item, tuple) and len(item) == 2:
        return VECondition(effective_irradiance_w_m2=item[0], cell_temperature_c=item[1])
    if isinstance(item, Mapping):
        if "Geff" in item and "Tcell" in item:
            return VECondition(
                effective_irradiance_w_m2=item["Geff"],
                cell_temperature_c=item["Tcell"],
                condition_id=item.get("condition_id"),
            )
        if "irradiancia" in item and "temperatura" in item:
            return VECondition(
                effective_irradiance_w_m2=item["irradiancia"],
                cell_temperature_c=item["temperatura"],
                condition_id=item.get("condition_id"),
            )
        if "effective_irradiance_w_m2" in item and "cell_temperature_c" in item:
            return VECondition(
                effective_irradiance_w_m2=item["effective_irradiance_w_m2"],
                cell_temperature_c=item["cell_temperature_c"],
                condition_id=item.get("condition_id"),
            )
    raise IVValidationError(
        f"VE grid item {index} must be VECondition, (Geff, Tcell) tuple, or valid mapping"
    )


def normalize_ve_grid(
    grid: pd.DataFrame | Sequence[VECondition | tuple[float, float] | Mapping[str, Any]],
) -> tuple[VECondition, ...]:
    """Validate and normalize a VE (Geff, Tcell) grid without mutating caller inputs."""
    if isinstance(grid, pd.DataFrame):
        if grid.empty:
            raise IVValidationError("VE grid DataFrame cannot be empty")
        if grid.columns.has_duplicates:
            raise IVValidationError("VE grid DataFrame contains duplicate columns")
        if "Geff" in grid.columns and "Tcell" in grid.columns:
            geff_col, tcell_col = "Geff", "Tcell"
        elif "irradiancia" in grid.columns and "temperatura" in grid.columns:
            geff_col, tcell_col = "irradiancia", "temperatura"
        else:
            raise IVValidationError(
                "VE grid DataFrame must contain ('Geff', 'Tcell') or ('irradiancia', 'temperatura')"
            )
        return tuple(
            VECondition(
                effective_irradiance_w_m2=row[geff_col],
                cell_temperature_c=row[tcell_col],
            )
            for _, row in grid.iterrows()
        )

    if isinstance(grid, Sequence) and not isinstance(grid, (str, bytes, bytearray)):
        if not grid:
            raise IVValidationError("VE grid sequence cannot be empty")
        return tuple(_ve_condition_from_item(item, index=idx) for idx, item in enumerate(grid))

    raise IVValidationError(f"VE grid must be a DataFrame or sequence, got {type(grid).__name__}")


@dataclass(frozen=True)
class VEModuleIVResult:
    """Single-module VE result (IV_R_VE) with De Soto parameter table for 1 or 2 modules."""

    module_index: Literal[1, 2]
    legacy_variant: Literal["IV_R_VE"]
    placa: Placa
    plate_gamma_pmp_percent_per_c: float
    effective_gamma_pmp_percent_per_c: float
    fit_inputs: Mapping[str, str | float]
    fit_parameters: Mapping[str, float]
    effective_assumptions: Mapping[str, str | float | int | bool]
    curves: tuple[SimulatedIVCurve, ...]
    table_columns: tuple[str, ...]
    table_records: tuple[tuple[float, float, float, float, float], ...]

    def table_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame of the 5 De Soto parameters per grid point."""
        return pd.DataFrame([list(row) for row in self.table_records], columns=self.table_columns)


@dataclass(frozen=True)
class VEIVResult:
    """Combined S6 VE result guaranteeing curves and De Soto table for 1 or 2 modules."""

    method: Literal["VE"]
    grid: tuple[VECondition, ...]
    modules: tuple[VEModuleIVResult, ...]

    @property
    def module_count(self) -> Literal[1, 2]:
        return 1 if len(self.modules) == 1 else 2

    @property
    def primary(self) -> VEModuleIVResult:
        return self.modules[0]

    @property
    def secondary(self) -> VEModuleIVResult | None:
        return self.modules[1] if len(self.modules) == 2 else None

    def primary_table(self) -> pd.DataFrame:
        return self.primary.table_dataframe()

    def secondary_table(self) -> pd.DataFrame | None:
        return None if self.secondary is None else self.secondary.table_dataframe()


def _compute_ve_module(
    *,
    module_index: Literal[1, 2],
    placa: Placa,
    grid: tuple[VECondition, ...],
    effective_gamma: float,
) -> VEModuleIVResult:
    fit_inputs, fit_params = _fit_plate(placa, gamma_pmp_override=effective_gamma)
    curves: list[SimulatedIVCurve] = []
    table_rows: list[tuple[float, float, float, float, float]] = []
    for idx, cond in enumerate(grid):
        cid = cond.condition_id if cond.condition_id is not None else f"VE{idx + 1}"
        curve = _solve_single_diode_curve(
            condition_id=cid,
            label=cond.label,
            placa=placa,
            fit=fit_params,
            effective_irradiance_w_m2=cond.effective_irradiance_w_m2,
            cell_temperature_c=cond.cell_temperature_c,
        )
        curves.append(curve)
        params = curve.desoto_parameters
        table_rows.append(
            (
                params["photocurrent"],
                params["saturation_current"],
                params["resistance_series"],
                params["resistance_shunt"],
                params["nNsVth"],
            )
        )

    gamma_overridden = effective_gamma != placa.gamma_pmp_percent_per_c
    return VEModuleIVResult(
        module_index=module_index,
        legacy_variant="IV_R_VE",
        placa=placa,
        plate_gamma_pmp_percent_per_c=placa.gamma_pmp_percent_per_c,
        effective_gamma_pmp_percent_per_c=effective_gamma,
        fit_inputs=fit_inputs,
        fit_parameters=fit_params,
        effective_assumptions=_base_effective_assumptions(
            placa, gamma_effective=effective_gamma, gamma_overridden=gamma_overridden
        ),
        curves=tuple(curves),
        table_columns=VE_TABLE_COLUMNS,
        table_records=tuple(table_rows),
    )


def calculate_ve_iv(
    placa: Placa,
    grid: pd.DataFrame | Sequence[VECondition | tuple[float, float] | Mapping[str, Any]],
    *,
    gamma_pmp_percent_per_c: float = LEGACY_VE_GAMMA_PMP_PERCENT_PER_C,
    second_placa: Placa | None = None,
    second_gamma_pmp_percent_per_c: float | None = None,
) -> VEIVResult:
    """Calculate VE (IV_R_VE) I-V curves and De Soto parameter tables for 1 or 2 modules.

    Defaults to legacy IV_R_VE's hardcoded gamma_pmp=-0.36 %/degC and always produces both
    the curve family and the 5-column De Soto parameter table for module 1 and module 2.
    """
    primary_placa = _require_placa(placa, name="placa")
    normalized_grid = normalize_ve_grid(grid)
    gamma_primary = _validate_gamma_percent_per_c(
        gamma_pmp_percent_per_c, name="gamma_pmp_percent_per_c"
    )

    if second_placa is None:
        if second_gamma_pmp_percent_per_c is not None:
            raise IVValidationError(
                "second_gamma_pmp_percent_per_c requires second_placa to be supplied"
            )
        return VEIVResult(
            method="VE",
            grid=normalized_grid,
            modules=(
                _compute_ve_module(
                    module_index=1,
                    placa=primary_placa,
                    grid=normalized_grid,
                    effective_gamma=gamma_primary,
                ),
            ),
        )

    secondary_placa = _require_placa(second_placa, name="second_placa")
    gamma_secondary = (
        gamma_primary
        if second_gamma_pmp_percent_per_c is None
        else _validate_gamma_percent_per_c(
            second_gamma_pmp_percent_per_c, name="second_gamma_pmp_percent_per_c"
        )
    )
    return VEIVResult(
        method="VE",
        grid=normalized_grid,
        modules=(
            _compute_ve_module(
                module_index=1,
                placa=primary_placa,
                grid=normalized_grid,
                effective_gamma=gamma_primary,
            ),
            _compute_ve_module(
                module_index=2,
                placa=secondary_placa,
                grid=normalized_grid,
                effective_gamma=gamma_secondary,
            ),
        ),
    )


# ---------------------------------------------------------------------------
# Family 3: CI (IV_CI, IV_CI2, uncorrected path)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MeasuredCurveSummary:
    """Extracted scalar characteristics of a measured I-V curve for CI / CI2 tables."""

    condition_label: str
    sheet_name: str
    curve_id: str
    i_sc_a: float
    v_oc_v: float
    i_mp_a: float
    v_mp_v: float
    p_mp_w: float
    endpoint_i_sc_a: float
    endpoint_v_oc_v: float
    curve: MeasuredCurve


@dataclass(frozen=True)
class CIModuleIVResult:
    """Primary CI module result (legacy IV_CI, uncorrected measurement comparison)."""

    module_index: Literal[1]
    legacy_variant: Literal["IV_CI"]
    placa: Placa
    measurement_irradiance_w_m2: float
    measurement_temperature_c: float
    fit_inputs: Mapping[str, str | float]
    fit_parameters: Mapping[str, float]
    effective_assumptions: Mapping[str, str | float | int | bool]
    simulated_curve: SimulatedIVCurve
    measured_curves: tuple[MeasuredCurveSummary, ...]
    measurement_book_sha256: str
    identity_validation: PlateIdentityValidation | None
    table_columns: tuple[str, ...]
    table_records: tuple[tuple[str | float, ...], ...]
    identity_verification_mode: IdentityVerificationMode | Literal["bypassed"] = (
        "strict_plate_verified"
    )
    identity_verified_against_plate: bool = True
    identity_confirmed_by_user: bool = False
    missing_plate_fields: tuple[str, ...] = ()
    identity_warning: str | None = None

    def table_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame matching legacy IV_CI summary table."""
        return pd.DataFrame([list(row) for row in self.table_records], columns=self.table_columns)


@dataclass(frozen=True)
class CI2ModuleIVResult:
    """Secondary/annual-matched CI result (legacy IV_CI2, single unified path)."""

    module_index: Literal[1, 2]
    legacy_variant: Literal["IV_CI2"]
    placa: Placa
    selection: ElectricalCombinationSpec
    measurement_irradiance_w_m2: float
    measurement_temperature_c: float
    fit_inputs: Mapping[str, str | float]
    fit_parameters: Mapping[str, float]
    effective_assumptions: Mapping[str, str | float | int | bool]
    simulated_curves: tuple[SimulatedIVCurve, ...]
    measured_curve: MeasuredCurveSummary
    matched_annual_indices: Mapping[ThermalModelKey, object]
    table_columns: tuple[str, ...]
    table_records: tuple[tuple[str | float, ...], ...]

    def table_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame matching legacy IV_CI2 relative-error table."""
        return pd.DataFrame([list(row) for row in self.table_records], columns=self.table_columns)


@dataclass(frozen=True)
class CIIVResult:
    """Combined S6 uncorrected CI output for 1 module (IV_CI) or 2 modules (IV_CI + IV_CI2)."""

    method: Literal["CI"]
    correction_enabled: Literal[False]
    primary: CIModuleIVResult
    secondary: CI2ModuleIVResult | None = None

    @property
    def module_count(self) -> Literal[1, 2]:
        return 1 if self.secondary is None else 2

    @property
    def identity_verification_mode(self) -> IdentityVerificationMode | Literal["bypassed"]:
        return self.primary.identity_verification_mode

    @property
    def identity_verified_against_plate(self) -> bool:
        return self.primary.identity_verified_against_plate

    @property
    def identity_confirmed_by_user(self) -> bool:
        return self.primary.identity_confirmed_by_user

    @property
    def missing_plate_fields(self) -> tuple[str, ...]:
        return self.primary.missing_plate_fields

    @property
    def identity_warning(self) -> str | None:
        return self.primary.identity_warning


def _guard_uncorrected_ci(correction_enabled: bool) -> None:
    if not isinstance(correction_enabled, bool):
        raise IVValidationError(
            f"correction_enabled must be bool, got {type(correction_enabled).__name__}"
        )
    if correction_enabled:
        raise IVCorrectionUnavailableError(
            "CI curve correction (IV_CI_cor / M2 / M2N) belongs to F2-022/F2-023 "
            "and is not implemented in F2-018."
        )


def _validate_ci_conditions(
    measurement_irradiance_w_m2: object,
    measurement_temperature_c: object,
) -> tuple[float, float]:
    io = _require_finite_float(measurement_irradiance_w_m2, name="measurement_irradiance_w_m2")
    to = _require_finite_float(measurement_temperature_c, name="measurement_temperature_c")
    if io <= 0.0:
        raise IVValidationError(
            f"measurement_irradiance_w_m2 must be > 0 for uncorrected CI, got {io}"
        )
    if to <= -273.15:
        raise IVValidationError(
            f"measurement_temperature_c must be > -273.15 degC for uncorrected CI, got {to}"
        )
    return io, to


def _coerce_measured_curve(
    curve: MeasuredCurve | pd.DataFrame,
    *,
    fallback_name: str = "measured",
) -> MeasuredCurve:
    if isinstance(curve, MeasuredCurve):
        if not curve.volts or not curve.amps or not curve.watts:
            raise IVValidationError("MeasuredCurve cannot be empty")
        if not (len(curve.volts) == len(curve.amps) == len(curve.watts)):
            raise IVValidationError("MeasuredCurve volts, amps, and watts lengths must match")
        volts = tuple(_require_finite_float(val, name="MeasuredCurve.volts") for val in curve.volts)
        amps = tuple(_require_finite_float(val, name="MeasuredCurve.amps") for val in curve.amps)
        watts = tuple(_require_finite_float(val, name="MeasuredCurve.watts") for val in curve.watts)
        return MeasuredCurve(
            sheet_name=curve.sheet_name,
            curve_id=curve.curve_id,
            volts=volts,
            amps=amps,
            watts=watts,
        )

    if isinstance(curve, pd.DataFrame):
        if curve.empty:
            raise IVValidationError("Measured curve DataFrame cannot be empty")
        if curve.columns.has_duplicates:
            raise IVValidationError("Measured curve DataFrame contains duplicate columns")
        if len(curve.columns) != 3:
            raise IVValidationError(
                f"Measured curve DataFrame must have 3 columns, got {list(curve.columns)}"
            )
        cols = tuple(str(col).strip() for col in curve.columns)
        if cols != CURVE_CANONICAL_COLUMNS and cols != CURVE_LEGACY_ALIAS_COLUMNS:
            raise IVValidationError(
                f"Measured curve DataFrame columns {cols!r} must be "
                f"{CURVE_CANONICAL_COLUMNS} or {CURVE_LEGACY_ALIAS_COLUMNS}"
            )
        volts = tuple(_require_finite_float(val, name=cols[0]) for val in curve.iloc[:, 0].tolist())
        amps = tuple(_require_finite_float(val, name=cols[1]) for val in curve.iloc[:, 1].tolist())
        watts = tuple(_require_finite_float(val, name=cols[2]) for val in curve.iloc[:, 2].tolist())
        return MeasuredCurve(
            sheet_name=fallback_name,
            curve_id=fallback_name,
            volts=volts,
            amps=amps,
            watts=watts,
        )

    raise IVValidationError(
        f"Measured curve must be MeasuredCurve or DataFrame, got {type(curve).__name__}"
    )


def _summarize_measured_curve(
    curve: MeasuredCurve,
    *,
    condition_label: str,
) -> MeasuredCurveSummary:
    watts_arr = np.asarray(curve.watts, dtype=np.float64)
    id_max = int(np.argmax(watts_arr))
    return MeasuredCurveSummary(
        condition_label=condition_label,
        sheet_name=curve.sheet_name,
        curve_id=curve.curve_id,
        i_sc_a=float(max(curve.amps)),
        v_oc_v=float(max(curve.volts)),
        i_mp_a=float(curve.amps[id_max]),
        v_mp_v=float(curve.volts[id_max]),
        p_mp_w=float(curve.watts[id_max]),
        endpoint_i_sc_a=float(curve.amps[0]),
        endpoint_v_oc_v=float(curve.volts[-1]),
        curve=curve,
    )


def _compute_ci_module(
    *,
    placa: Placa,
    measurement_irradiance_w_m2: float,
    measurement_temperature_c: float,
    measurement_book: LoadedMeasurementBook,
    validate_identity: bool,
    plate_identity: str | None,
    require_explicit_identity: bool,
    user_confirmation: str | None = None,
) -> CIModuleIVResult:
    if not isinstance(measurement_book, LoadedMeasurementBook):
        raise IVValidationError(
            "measurement_book must be a LoadedMeasurementBook from sunergy.measurements"
        )
    if not measurement_book.curves:
        raise IVValidationError("LoadedMeasurementBook contains no measured curves")

    identity_validation: PlateIdentityValidation | None = None
    verification_mode: IdentityVerificationMode | Literal["bypassed"] = "bypassed"
    verified_against_plate = False
    confirmed_by_user = False
    missing_fields: tuple[str, ...] = ()
    identity_warning: str | None = (
        "Validacion de identidad placa-libro deshabilitada (validate_identity=False)."
    )
    if validate_identity:
        identity_validation = validate_plate_workbook_identity(
            measurement_book,
            placa,
            plate_identity=plate_identity,
            require_explicit_identity=require_explicit_identity,
            user_confirmation=user_confirmation,
        )
        if not identity_validation.passed:
            raise PlateIdentityError(
                identity_validation.warning
                or "Plate-workbook identity confirmation is required (R-04)",
                validation=identity_validation,
            )
        verification_mode = identity_validation.verification_mode
        verified_against_plate = identity_validation.verified_against_plate
        confirmed_by_user = identity_validation.confirmed_by_user
        missing_fields = identity_validation.missing_plate_fields
        identity_warning = identity_validation.warning

    fit_inputs, fit_params = _fit_plate(placa)
    simulated_curve = _solve_single_diode_curve(
        condition_id="CI_ref",
        label=f"Temp:{measurement_temperature_c:.2f}, Irr: {measurement_irradiance_w_m2:.2f}",
        placa=placa,
        fit=fit_params,
        effective_irradiance_w_m2=measurement_irradiance_w_m2,
        cell_temperature_c=measurement_temperature_c,
    )

    summaries: list[MeasuredCurveSummary] = []
    rows: list[tuple[str | float, ...]] = []
    for idx, raw_curve in enumerate(measurement_book.curves):
        checked_curve = _coerce_measured_curve(raw_curve)
        label = f"IV{idx + 1}"
        summary = _summarize_measured_curve(checked_curve, condition_label=label)
        summaries.append(summary)
        rows.append(
            (
                label,
                _round2(summary.i_sc_a),
                _round2(summary.v_oc_v),
                _round2(summary.i_mp_a),
                _round2(summary.v_mp_v),
                _round2(summary.p_mp_w),
            )
        )

    assumptions = dict(
        _base_effective_assumptions(placa, gamma_effective=placa.gamma_pmp_percent_per_c)
    )
    assumptions["identity_verification_mode"] = verification_mode
    assumptions["identity_verified_against_plate"] = verified_against_plate
    assumptions["identity_confirmed_by_user"] = confirmed_by_user

    return CIModuleIVResult(
        module_index=1,
        legacy_variant="IV_CI",
        placa=placa,
        measurement_irradiance_w_m2=measurement_irradiance_w_m2,
        measurement_temperature_c=measurement_temperature_c,
        fit_inputs=fit_inputs,
        fit_parameters=fit_params,
        effective_assumptions=MappingProxyType(assumptions),
        simulated_curve=simulated_curve,
        measured_curves=tuple(summaries),
        measurement_book_sha256=measurement_book.sha256,
        identity_validation=identity_validation,
        table_columns=CI_TABLE_COLUMNS,
        table_records=tuple(rows),
        identity_verification_mode=verification_mode,
        identity_verified_against_plate=verified_against_plate,
        identity_confirmed_by_user=confirmed_by_user,
        missing_plate_fields=missing_fields,
        identity_warning=identity_warning,
    )


def _extract_numeric_column(frame: pd.DataFrame, column_name: str) -> np.ndarray[Any, Any]:
    series = frame[column_name]
    if pd.api.types.is_bool_dtype(series.dtype):
        raise IVValidationError(f"Annual series column {column_name!r} cannot be boolean")
    if series.dtype == object and any(isinstance(item, bool) for item in series):
        raise IVValidationError(f"Annual series column {column_name!r} cannot contain booleans")
    try:
        values = pd.to_numeric(series, errors="raise").to_numpy(dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise IVValidationError(f"Annual series column {column_name!r} must be numeric") from exc
    if not np.isfinite(values).all():
        raise IVValidationError(f"Annual series column {column_name!r} contains non-finite values")
    return np.asarray(values, dtype=np.float64)


type CI2ErrorProfile = Literal["legacy-v1", "numeric-v2"]


def _compute_ci2_module(
    *,
    module_index: Literal[1, 2],
    placa: Placa,
    annual_series: pd.DataFrame,
    measurement_irradiance_w_m2: float,
    measurement_temperature_c: float,
    measured_curve: MeasuredCurve | pd.DataFrame,
    selection: CombinationSelector,
    error_profile: CI2ErrorProfile,
) -> CI2ModuleIVResult:
    if error_profile not in ("legacy-v1", "numeric-v2"):
        raise IVValidationError(f"Unknown CI2 error profile: {error_profile!r}")
    try:
        combination = resolve_combination(selection)
    except ElectricalValidationError as error:
        raise IVValidationError(str(error)) from error

    if not isinstance(annual_series, pd.DataFrame):
        raise IVValidationError(
            f"annual_series must be a pandas DataFrame, got {type(annual_series).__name__}"
        )
    if annual_series.empty:
        raise IVValidationError("annual_series DataFrame cannot be empty")
    if annual_series.columns.has_duplicates:
        raise IVValidationError("annual_series DataFrame contains duplicate columns")

    active_models = tuple(model for model in CI2_MODEL_ORDER if model in combination.models)
    required_cols = ["Poa_global"]
    for model_key in active_models:
        spec = CI2_MODEL_SPECS[model_key]
        required_cols.extend([spec.pmax_column, spec.temperature_column])
    missing_cols = [col for col in required_cols if col not in annual_series.columns]
    if missing_cols:
        raise IVValidationError(
            "annual_series is missing required columns for selection "
            f"{combination.key!r}: " + ", ".join(missing_cols)
        )

    poa_arr = _extract_numeric_column(annual_series, "Poa_global")
    checked_curve = _coerce_measured_curve(measured_curve)
    summary = _summarize_measured_curve(checked_curve, condition_label=CI2_MEASURED_CONDITION_LABEL)

    measured_denominators = (
        summary.endpoint_i_sc_a,
        summary.endpoint_v_oc_v,
        summary.i_mp_a,
        summary.v_mp_v,
        summary.p_mp_w,
    )
    if any(value <= 0.0 for value in measured_denominators):
        raise IVCalculationError(
            "IV_CI2 relative-error denominators (endpoint Isc/Voc and measured MPP) must be > 0"
        )

    # Only V1 re-reads pandas scalars. Numeric v2 uses the validated endpoint and
    # MPP values for all inputs, including object columns containing Python floats.
    if error_profile == "legacy-v1" and isinstance(measured_curve, pd.DataFrame):
        id_max_pos = int(np.argmax(np.asarray(checked_curve.watts, dtype=np.float64)))
        v_col = measured_curve.iloc[:, 0]
        i_col = measured_curve.iloc[:, 1]
        p_col = measured_curve.iloc[:, 2]
        misc_scalar: Any = i_col.iloc[0]
        mvoc_scalar: Any = v_col.iloc[-1]
        i_mpm_scalar: Any = i_col.iloc[id_max_pos]
        v_mpm_scalar: Any = v_col.iloc[id_max_pos]
        p_mpm_scalar: Any = p_col.iloc[id_max_pos]
    else:
        misc_scalar, mvoc_scalar, i_mpm_scalar, v_mpm_scalar, p_mpm_scalar = np.asarray(
            measured_denominators, dtype=np.float64
        )

    conditions: list[tuple[str, float, float]] = [
        (
            CI2_MEASURED_CONDITION_LABEL,
            measurement_irradiance_w_m2,
            measurement_temperature_c,
        )
    ]
    matched_indices: dict[ThermalModelKey, object] = {}

    for model_key in active_models:
        spec = CI2_MODEL_SPECS[model_key]
        pmax_arr = _extract_numeric_column(annual_series, spec.pmax_column)
        temp_arr = _extract_numeric_column(annual_series, spec.temperature_column)
        match_pos = int(np.argmin(np.abs(pmax_arr - summary.p_mp_w)))
        matched_geff = float(poa_arr[match_pos])
        matched_tcell = float(temp_arr[match_pos])
        if matched_geff <= 0.0 or matched_tcell <= -273.15:
            raise IVCalculationError(
                f"Matched annual condition for {model_key!r} at index "
                f"{annual_series.index[match_pos]!r} has invalid operating point "
                f"(Geff={matched_geff}, Tcell={matched_tcell})"
            )
        matched_indices[model_key] = annual_series.index[match_pos]
        conditions.append((spec.condition_label, matched_geff, matched_tcell))

    fit_inputs, fit_params = _fit_plate(placa)
    simulated_curves: list[SimulatedIVCurve] = []
    for idx, (_label, geff, tcell) in enumerate(conditions):
        curve = _solve_single_diode_curve(
            condition_id=f"CI2_{idx}",
            label=f"Temp:{tcell:.2f}, Irr: {geff:.2f}",
            placa=placa,
            fit=fit_params,
            effective_irradiance_w_m2=geff,
            cell_temperature_c=tcell,
        )
        simulated_curves.append(curve)

    i_sc_list = [curve.i_sc_a for curve in simulated_curves]
    v_oc_list = [curve.v_oc_v for curve in simulated_curves]
    i_mp_list = [curve.i_mp_a for curve in simulated_curves]
    v_mp_list = [curve.v_mp_v for curve in simulated_curves]
    p_mp_list = [curve.p_mp_w for curve in simulated_curves]

    # V2 rejects overflow, including overflow introduced by percentage rounding.
    with np.errstate(over="ignore") if error_profile == "numeric-v2" else nullcontext():
        # B-09 in V1: NumPy scalars broadcast here, Python float minus list raises.
        isc_errors = (abs(misc_scalar - i_sc_list) / misc_scalar) * 100.0
        voc_errors = (abs(mvoc_scalar - v_oc_list) / mvoc_scalar) * 100.0
        imp_errors = (abs(i_mpm_scalar - i_mp_list) / i_mpm_scalar) * 100.0
        vmp_errors = (abs(v_mpm_scalar - v_mp_list) / v_mpm_scalar) * 100.0
        pmp_errors = (abs(p_mpm_scalar - p_mp_list) / p_mpm_scalar) * 100.0

        rows: list[tuple[str | float, ...]] = [
            (
                label,
                _round2(float(isc_errors[idx])),
                _round2(float(voc_errors[idx])),
                _round2(float(imp_errors[idx])),
                _round2(float(vmp_errors[idx])),
                _round2(float(pmp_errors[idx])),
            )
            for idx, (label, _, _) in enumerate(conditions)
        ]

    assumptions = _base_effective_assumptions(placa, gamma_effective=placa.gamma_pmp_percent_per_c)
    if error_profile == "numeric-v2":
        if any(not isfinite(float(value)) for row in rows for value in row[1:]):
            raise IVCalculationError("CI2 percentage overflow")
        assumptions = MappingProxyType({**assumptions, "ci2_error_profile": error_profile})
    return CI2ModuleIVResult(
        module_index=module_index,
        legacy_variant="IV_CI2",
        placa=placa,
        selection=combination,
        measurement_irradiance_w_m2=measurement_irradiance_w_m2,
        measurement_temperature_c=measurement_temperature_c,
        fit_inputs=fit_inputs,
        fit_parameters=fit_params,
        effective_assumptions=assumptions,
        simulated_curves=tuple(simulated_curves),
        measured_curve=summary,
        matched_annual_indices=MappingProxyType(matched_indices),
        table_columns=CI2_TABLE_COLUMNS,
        table_records=tuple(rows),
    )


def calculate_ci2_iv(
    placa: Placa,
    annual_series: pd.DataFrame,
    *,
    measurement_irradiance_w_m2: float,
    measurement_temperature_c: float,
    measured_curve: MeasuredCurve | pd.DataFrame,
    selection: CombinationSelector,
    correction_enabled: bool = False,
    module_index: Literal[1, 2] = 2,
    error_profile: CI2ErrorProfile = "legacy-v1",
) -> CI2ModuleIVResult:
    """Compute IV_CI2. Opt into numeric-v2 for dtype-independent relative errors."""
    _guard_uncorrected_ci(correction_enabled)
    checked_placa = _require_placa(placa, name="placa")
    if module_index not in (1, 2):
        raise IVValidationError(f"module_index must be 1 or 2, got {module_index!r}")
    io, to = _validate_ci_conditions(measurement_irradiance_w_m2, measurement_temperature_c)
    return _compute_ci2_module(
        module_index=module_index,
        placa=checked_placa,
        annual_series=annual_series,
        measurement_irradiance_w_m2=io,
        measurement_temperature_c=to,
        measured_curve=measured_curve,
        selection=selection,
        error_profile=error_profile,
    )


def calculate_ci_iv(
    placa: Placa,
    *,
    measurement_irradiance_w_m2: float,
    measurement_temperature_c: float,
    measurement_book: LoadedMeasurementBook,
    correction_enabled: bool = False,
    validate_identity: bool = True,
    plate_identity: str | None = None,
    require_explicit_identity: bool = False,
    user_confirmation: str | None = None,
    second_placa: Placa | None = None,
    second_annual_series: pd.DataFrame | None = None,
    second_measured_curve: MeasuredCurve | pd.DataFrame | None = None,
    second_selection: CombinationSelector | None = None,
    ci2_error_profile: CI2ErrorProfile = "legacy-v1",
) -> CIIVResult:
    """Calculate uncorrected CI I-V curves for 1 module (IV_CI) or 2 modules (IV_CI + IV_CI2)."""
    _guard_uncorrected_ci(correction_enabled)
    primary_placa = _require_placa(placa, name="placa")
    io, to = _validate_ci_conditions(measurement_irradiance_w_m2, measurement_temperature_c)

    second_args = (
        second_placa,
        second_annual_series,
        second_measured_curve,
        second_selection,
    )
    has_second = not all(arg is None for arg in second_args)
    if not has_second and ci2_error_profile != "legacy-v1":
        raise IVValidationError("ci2_error_profile requires a second module")
    if has_second and any(arg is None for arg in second_args):
        raise IVValidationError(
            "All of second_placa, second_annual_series, second_measured_curve, and "
            "second_selection must be provided together for 2-module CI"
        )

    primary_result = _compute_ci_module(
        placa=primary_placa,
        measurement_irradiance_w_m2=io,
        measurement_temperature_c=to,
        measurement_book=measurement_book,
        validate_identity=validate_identity,
        plate_identity=plate_identity,
        require_explicit_identity=require_explicit_identity,
        user_confirmation=user_confirmation,
    )

    if not has_second:
        return CIIVResult(
            method="CI",
            correction_enabled=False,
            primary=primary_result,
            secondary=None,
        )

    assert second_placa is not None
    assert second_annual_series is not None
    assert second_measured_curve is not None
    assert second_selection is not None

    secondary_placa = _require_placa(second_placa, name="second_placa")
    secondary_result = _compute_ci2_module(
        module_index=2,
        placa=secondary_placa,
        annual_series=second_annual_series,
        measurement_irradiance_w_m2=io,
        measurement_temperature_c=to,
        measured_curve=second_measured_curve,
        selection=second_selection,
        error_profile=ci2_error_profile,
    )
    return CIIVResult(
        method="CI",
        correction_enabled=False,
        primary=primary_result,
        secondary=secondary_result,
    )


# ---------------------------------------------------------------------------
# Family 4: Correction chain (sensor -> derivado -> correccion) & IV_sim
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChainStageContract:
    """Declarative contract for one stage in the sensor -> derivado -> correccion chain."""

    stage: ChainStage
    data_origin: DataOrigin
    temperature_role: Literal["sensor_mean", "voc_derived", "effective_for_correction"]
    legacy_anchor: str
    consumes: tuple[str, ...]
    produces: tuple[str, ...]
    preserves_measured_isolation: bool = True


IV_CORRECTION_CHAIN_STAGES: Final[tuple[ChainStage, ...]] = (
    "sensor",
    "derivado",
    "correccion",
)

IV_CORRECTION_CHAIN_CONTRACTS: Final[Mapping[ChainStage, ChainStageContract]] = MappingProxyType(
    {
        "sensor": ChainStageContract(
            stage="sensor",
            data_origin="sensor",
            temperature_role="sensor_mean",
            legacy_anchor="Input_File_DIV_Mac_Informe.py:5949-5960",
            consumes=("Irrad1", "Temp1", "Temp2", "Voc"),
            produces=(
                "irradiance_w_m2",
                "temp1_c",
                "temp2_c",
                "sensor_mean_temperature_c",
                "voc_measured_v",
            ),
        ),
        "derivado": ChainStageContract(
            stage="derivado",
            data_origin="derived",
            temperature_role="voc_derived",
            legacy_anchor="Input_File_DIV_Mac_Informe.py:5957-5989",
            consumes=("Placa", "SensorThermalCondition"),
            produces=(
                "initial_desoto_parameters",
                "delta_thermal_voltage_v",
                "derived_temperature_c",
                "reported_temperature_c",
            ),
        ),
        "correccion": ChainStageContract(
            stage="correccion",
            data_origin="simulated",
            temperature_role="effective_for_correction",
            legacy_anchor="Input_File_DIV_Mac_Informe.py:5771-5815,5993-6231",
            consumes=(
                "Placa",
                "MeasuredCurve",
                "SensorThermalCondition",
                "DerivedModuleTemperature",
            ),
            produces=(
                "measured_curve",
                "simulated_curve",
                "effective_correction_temperature_c",
                "reported_temperature_c",
            ),
        ),
    }
)


@dataclass(frozen=True)
class SensorThermalCondition:
    """Link 1 (sensor): raw measured Info readings without overwriting or derived temperature."""

    irradiance_w_m2: float
    temp1_c: float
    temp2_c: float
    voc_measured_v: float
    row_index: int | None = None
    curve_id: str | None = None
    curve_sheet_name: str | None = None
    stage: Literal["sensor"] = "sensor"
    data_origin: Literal["sensor"] = "sensor"

    def __post_init__(self) -> None:
        irrad = _require_finite_float(self.irradiance_w_m2, name="irradiance_w_m2")
        t1 = _require_finite_float(self.temp1_c, name="temp1_c")
        t2 = _require_finite_float(self.temp2_c, name="temp2_c")
        voc = _require_finite_float(self.voc_measured_v, name="voc_measured_v")
        if irrad <= 0.0:
            raise IVValidationError(f"irradiance_w_m2 must be > 0, got {irrad}")
        if t1 <= -KELVIN_OFFSET_C or t2 <= -KELVIN_OFFSET_C:
            raise IVValidationError(
                f"Sensor temperatures temp1_c and temp2_c must be > -273.15 degC, got ({t1}, {t2})"
            )
        if voc <= 0.0:
            raise IVValidationError(f"voc_measured_v must be > 0, got {voc}")
        if self.row_index is not None:
            if isinstance(self.row_index, bool) or not isinstance(self.row_index, int):
                raise IVValidationError("row_index must be an int when provided")
            if self.row_index < 0:
                raise IVValidationError(f"row_index must be >= 0, got {self.row_index}")
        cid = (
            None
            if self.curve_id is None
            else _require_non_empty_str(self.curve_id, name="curve_id")
        )
        sheet = (
            None
            if self.curve_sheet_name is None
            else _require_non_empty_str(self.curve_sheet_name, name="curve_sheet_name")
        )
        if self.stage != "sensor" or self.data_origin != "sensor":
            raise IVValidationError("SensorThermalCondition stage and data_origin must be 'sensor'")
        object.__setattr__(self, "irradiance_w_m2", irrad)
        object.__setattr__(self, "temp1_c", t1)
        object.__setattr__(self, "temp2_c", t2)
        object.__setattr__(self, "voc_measured_v", voc)
        object.__setattr__(self, "curve_id", cid)
        object.__setattr__(self, "curve_sheet_name", sheet)

    @property
    def sensor_mean_temperature_c(self) -> float:
        """Mean sensor temperature (T1 + T2) / 2 used for initial De Soto and reported metadata."""
        return (self.temp1_c + self.temp2_c) / 2.0


def sensor_condition_from_info_row(row: MeasurementInfoRow) -> SensorThermalCondition:
    """Build Link 1 (sensor) from a parsed workbook MeasurementInfoRow without mutating it."""
    if not isinstance(row, MeasurementInfoRow):
        raise IVValidationError(
            f"row must be a MeasurementInfoRow from sunergy.measurements, got {type(row).__name__}"
        )
    return SensorThermalCondition(
        irradiance_w_m2=row.irrad1_w_m2,
        temp1_c=row.temp1_c,
        temp2_c=row.temp2_c,
        voc_measured_v=row.voc_v,
        row_index=row.row_index,
        curve_id=row.curve_id,
        curve_sheet_name=row.curve_sheet_name,
    )


@dataclass(frozen=True)
class DerivedModuleTemperature:
    """Link 2 (derivado): Voc-derived Tmod keeping sensor mean intact as reported metadata."""

    sensor: SensorThermalCondition
    sensor_mean_temperature_c: float
    reported_temperature_c: float
    derived_temperature_c: float
    delta_thermal_voltage_v: float
    initial_desoto_parameters: Mapping[str, float]
    fit_inputs: Mapping[str, str | float]
    fit_parameters: Mapping[str, float]
    effective_assumptions: Mapping[str, str | float | int | bool]
    stage: Literal["derivado"] = "derivado"
    data_origin: Literal["derived"] = "derived"


def derive_tmod_from_voc(
    placa: Placa,
    sensor: SensorThermalCondition,
) -> DerivedModuleTemperature:
    """Derive effective Tmod from Voc_med while preserving sensor mean as reported metadata.

    Anchored read-only to legacy IV_CI_cor (Input_File_DIV_Mac_Informe.py:5830-5841,
    5957-5989): fits CEC/SAM at temp_ref=25 degC, translates De Soto at sensor mean
    (T1 + T2) / 2 with raw alpha_sc, computes deltha = nNsVth * K * (Tmean + 273.15) / q,
    and solves Tmod from Voc_med / Placa['Voc'].
    """
    checked_placa = _require_placa(placa, name="placa")
    if not isinstance(sensor, SensorThermalCondition):
        raise IVValidationError(
            f"sensor must be a SensorThermalCondition, got {type(sensor).__name__}"
        )
    if checked_placa.beta_voc_percent_per_c == 0.0:
        raise IVValidationError("beta_voc_percent_per_c must be non-zero to derive Tmod from Voc")

    fit_inputs, fit_params = _fit_plate(checked_placa)
    sensor_mean = sensor.sensor_mean_temperature_c
    _, initial_desoto = _translate_desoto(
        fit=fit_params,
        effective_irradiance_w_m2=sensor.irradiance_w_m2,
        cell_temperature_c=sensor_mean,
        alpha_sc_desoto=checked_placa.alpha_sc_percent_per_c,
    )

    n_ns_vth = initial_desoto["nNsVth"]
    delta_thermal = (
        n_ns_vth * checked_placa.boltzmann_j_per_k * (sensor_mean + KELVIN_OFFSET_C)
    ) / checked_placa.elementary_charge_c
    beta_fraction = checked_placa.beta_voc_percent_per_c / 100.0
    log_irrad_ratio = float(np.log(sensor.irradiance_w_m2 / LEGACY_REFERENCE_IRRADIANCE_W_M2))
    derived_tmod = LEGACY_IV_FIT_TEMP_REF_C + (
        (1.0 / beta_fraction)
        * (
            (sensor.voc_measured_v / checked_placa.v_oc_v)
            - 1.0
            - ((delta_thermal / 100.0) * log_irrad_ratio)
        )
    )
    if not isfinite(delta_thermal) or not isfinite(derived_tmod):
        raise IVCalculationError("Nonfinite Voc-derived module temperature output")
    if derived_tmod <= -KELVIN_OFFSET_C:
        raise IVCalculationError(f"Voc-derived Tmod must be > -273.15 degC, got {derived_tmod}")

    return DerivedModuleTemperature(
        sensor=sensor,
        sensor_mean_temperature_c=sensor_mean,
        reported_temperature_c=sensor_mean,
        derived_temperature_c=float(derived_tmod),
        delta_thermal_voltage_v=float(delta_thermal),
        initial_desoto_parameters=MappingProxyType(initial_desoto),
        fit_inputs=fit_inputs,
        fit_parameters=fit_params,
        effective_assumptions=_base_effective_assumptions(
            checked_placa, gamma_effective=checked_placa.gamma_pmp_percent_per_c
        ),
    )


@dataclass(frozen=True)
class SimulatedCorrectionCurve:
    """Simulated I-V curve produced by IV_sim (strictly tagged simulated, never measured)."""

    curve: SimulatedIVCurve
    power_w: tuple[float, ...]
    fit_inputs: Mapping[str, str | float]
    fit_parameters: Mapping[str, float]
    effective_assumptions: Mapping[str, str | float | int | bool]
    data_origin: Literal["simulated"] = "simulated"

    @property
    def voltage_v(self) -> tuple[float, ...]:
        return self.curve.voltage_v

    @property
    def current_a(self) -> tuple[float, ...]:
        return self.curve.current_a

    @property
    def point_count(self) -> int:
        return len(self.curve.voltage_v)

    @property
    def effective_irradiance_w_m2(self) -> float:
        return self.curve.effective_irradiance_w_m2

    @property
    def cell_temperature_c(self) -> float:
        return self.curve.cell_temperature_c

    def to_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame (Volts, Amps, Watts) matching IV_CI_cor's dt input."""
        return pd.DataFrame(
            {
                "Volts": list(self.voltage_v),
                "Amps": list(self.current_a),
                "Watts": list(self.power_w),
            }
        )


def simulate_iv_for_correction(
    placa: Placa,
    *,
    irradiance_w_m2: float,
    cell_temperature_c: float,
    point_count: int = LEGACY_IV_GRID_POINTS,
    condition_id: str = "IV_sim",
) -> SimulatedCorrectionCurve:
    """Simulate a full I-V curve for correction (legacy IV_sim, :5771-5815).

    Preserves IV_sim's exact legacy physics without mutating any caller DataFrame:
    fits CEC/SAM at placa.temp_ref_c, translates De Soto with alpha_sc = (alpha/100)*Isc,
    and evaluates (V_sim, I_sim, P_sim = V_sim * I_sim) on a point_count-point grid.
    """
    checked_placa = _require_placa(placa, name="placa")
    geff = _require_finite_float(irradiance_w_m2, name="irradiance_w_m2")
    tcell = _require_finite_float(cell_temperature_c, name="cell_temperature_c")
    if geff <= 0.0:
        raise IVValidationError(f"irradiance_w_m2 must be > 0, got {geff}")
    if tcell <= -KELVIN_OFFSET_C:
        raise IVValidationError(f"cell_temperature_c must be > -273.15 degC, got {tcell}")
    if isinstance(point_count, bool) or not isinstance(point_count, int):
        raise IVValidationError(f"point_count must be an int, got {type(point_count).__name__}")
    if point_count < 2:
        raise IVValidationError(f"point_count must be >= 2, got {point_count}")
    cid = _require_non_empty_str(condition_id, name="condition_id")

    fit_inputs, fit_params = _fit_plate(checked_placa, temp_ref_c=checked_placa.temp_ref_c)
    alpha_sc_a_per_c = float(fit_inputs["alpha_sc"])
    curve = _solve_single_diode_curve(
        condition_id=cid,
        label=f"IV_sim Temp:{tcell:.2f}, Irr: {geff:.2f}",
        placa=checked_placa,
        fit=fit_params,
        effective_irradiance_w_m2=geff,
        cell_temperature_c=tcell,
        alpha_sc_desoto=alpha_sc_a_per_c,
        grid_points=point_count,
    )
    power_w = tuple(float(v * i) for v, i in zip(curve.voltage_v, curve.current_a, strict=True))
    return SimulatedCorrectionCurve(
        curve=curve,
        power_w=power_w,
        fit_inputs=fit_inputs,
        fit_parameters=fit_params,
        effective_assumptions=_base_effective_assumptions(
            checked_placa,
            gamma_effective=checked_placa.gamma_pmp_percent_per_c,
            fit_temp_ref_c=checked_placa.temp_ref_c,
            desoto_alpha_sc=alpha_sc_a_per_c,
            grid_points=point_count,
        ),
    )


@dataclass(frozen=True)
class CorrectionChainLink:
    """Link 3 (correccion): isolated measured and simulated (IV_sim) payloads."""

    sensor: SensorThermalCondition
    derived: DerivedModuleTemperature
    measured_curve: MeasuredCurve
    simulated_curve: SimulatedCorrectionCurve
    stage: Literal["correccion"] = "correccion"
    measured_data_origin: Literal["measured"] = "measured"
    simulated_data_origin: Literal["simulated"] = "simulated"
    correction_applied: Literal[False] = False

    def __post_init__(self) -> None:
        if not isinstance(self.sensor, SensorThermalCondition):
            raise IVValidationError("sensor must be a SensorThermalCondition")
        if not isinstance(self.derived, DerivedModuleTemperature):
            raise IVValidationError("derived must be a DerivedModuleTemperature")
        if self.derived.sensor != self.sensor:
            raise IVValidationError("derived.sensor must match sensor")
        if not isinstance(self.measured_curve, MeasuredCurve):
            raise IVValidationError("measured_curve must be a MeasuredCurve")
        if not isinstance(self.simulated_curve, SimulatedCorrectionCurve):
            raise IVValidationError("simulated_curve must be a SimulatedCorrectionCurve")
        if self.simulated_curve.data_origin != "simulated":
            raise IVValidationError("simulated_curve must retain data_origin='simulated'")
        if self.simulated_curve.cell_temperature_c != self.derived.derived_temperature_c:
            raise IVValidationError(
                "simulated_curve.cell_temperature_c must match derived.derived_temperature_c"
            )
        if self.simulated_curve.effective_irradiance_w_m2 != self.sensor.irradiance_w_m2:
            raise IVValidationError(
                "simulated_curve.effective_irradiance_w_m2 must match sensor.irradiance_w_m2"
            )
        if self.simulated_curve.point_count != len(self.measured_curve.volts):
            raise IVValidationError("simulated_curve.point_count must match measured_curve length")

    @property
    def irradiance_w_m2(self) -> float:
        return self.sensor.irradiance_w_m2

    @property
    def voc_measured_v(self) -> float:
        return self.sensor.voc_measured_v

    @property
    def reported_temperature_c(self) -> float:
        """Sensor-mean temperature retained for reporting tables."""
        return self.derived.reported_temperature_c

    @property
    def effective_correction_temperature_c(self) -> float:
        """Voc-derived Tmod passed to IV_sim and downstream M2/M2N corrections."""
        return self.derived.derived_temperature_c


@dataclass(frozen=True)
class CorrectionChainResult:
    """Full declared sensor -> derivado -> correccion chain across a measurement set."""

    placa: Placa
    stages: tuple[ChainStage, ...]
    stage_contracts: Mapping[ChainStage, ChainStageContract]
    items: tuple[CorrectionChainLink, ...]
    measurement_book_sha256: str | None = None
    identity_validation: PlateIdentityValidation | None = None


def prepare_correction_chain_item(
    placa: Placa,
    *,
    sensor: SensorThermalCondition,
    measured_curve: MeasuredCurve | pd.DataFrame,
) -> CorrectionChainLink:
    """Execute sensor -> derivado -> correccion preparation for one curve without mixing origins."""
    checked_placa = _require_placa(placa, name="placa")
    if not isinstance(sensor, SensorThermalCondition):
        raise IVValidationError(
            f"sensor must be a SensorThermalCondition, got {type(sensor).__name__}"
        )
    fallback = sensor.curve_sheet_name or sensor.curve_id or "measured"
    checked_curve = _coerce_measured_curve(measured_curve, fallback_name=fallback)
    derived = derive_tmod_from_voc(checked_placa, sensor)
    simulated = simulate_iv_for_correction(
        checked_placa,
        irradiance_w_m2=sensor.irradiance_w_m2,
        cell_temperature_c=derived.derived_temperature_c,
        point_count=len(checked_curve.volts),
        condition_id=f"IV_sim_{checked_curve.curve_id}",
    )
    return CorrectionChainLink(
        sensor=sensor,
        derived=derived,
        measured_curve=checked_curve,
        simulated_curve=simulated,
    )


def prepare_correction_chain(
    placa: Placa,
    *,
    measurement_book: LoadedMeasurementBook,
    validate_identity: bool = True,
    plate_identity: str | None = None,
    require_explicit_identity: bool = False,
    user_confirmation: str | None = None,
) -> CorrectionChainResult:
    """Build the declared sensor -> derivado -> correccion chain for a LoadedMeasurementBook."""
    checked_placa = _require_placa(placa, name="placa")
    if not isinstance(measurement_book, LoadedMeasurementBook):
        raise IVValidationError(
            "measurement_book must be a LoadedMeasurementBook from sunergy.measurements"
        )
    if not measurement_book.info_rows or not measurement_book.curves:
        raise IVValidationError("LoadedMeasurementBook must contain Info rows and measured curves")

    identity_validation: PlateIdentityValidation | None = None
    if validate_identity:
        identity_validation = validate_plate_workbook_identity(
            measurement_book,
            checked_placa,
            plate_identity=plate_identity,
            require_explicit_identity=require_explicit_identity,
            user_confirmation=user_confirmation,
        )
        if not identity_validation.passed:
            raise PlateIdentityError(
                identity_validation.warning
                or "Plate-workbook identity confirmation is required (R-04)",
                validation=identity_validation,
            )

    links: list[CorrectionChainLink] = []
    for info_row in measurement_book.info_rows:
        sensor = sensor_condition_from_info_row(info_row)
        try:
            curve = measurement_book.curve_by_name(info_row.curve_sheet_name)
        except MissingSheetError as error:
            raise IVValidationError(str(error)) from error
        links.append(
            prepare_correction_chain_item(
                checked_placa,
                sensor=sensor,
                measured_curve=curve,
            )
        )

    return CorrectionChainResult(
        placa=checked_placa,
        stages=IV_CORRECTION_CHAIN_STAGES,
        stage_contracts=IV_CORRECTION_CHAIN_CONTRACTS,
        items=tuple(links),
        measurement_book_sha256=measurement_book.sha256,
        identity_validation=identity_validation,
    )


@dataclass(frozen=True)
class CECIVResult:
    """Part II comparison. STC residuals are simulated minus supplied, in native units."""

    placa: Placa
    fit_inputs: Mapping[str, str | float]
    fit_parameters: Mapping[str, float]
    stc_residuals: Mapping[str, float]
    curves: tuple[SimulatedIVCurve, ...]
    model_id: Literal["cec-sam-v1"] = "cec-sam-v1"


def calculate_cec_iv_v1(placa: Placa, grid: Sequence[VECondition]) -> CECIVResult:
    """Evaluate an STC nameplate on an explicit grid, independent of V1 replay."""
    placa = _require_placa(placa, name="placa")
    if placa.temp_ref_c != LEGACY_IV_FIT_TEMP_REF_C:
        raise IVValidationError("cec-sam-v1 requires a 25 °C nameplate reference")
    if (
        not isinstance(grid, Sequence)
        or not grid
        or not all(isinstance(c, VECondition) for c in grid)
    ):
        raise IVValidationError("cec-sam-v1 requires a non-empty sequence of VECondition")
    inputs, fit = _fit_plate(placa, cell_type=placa.cell_type)
    # pvlib.calcparams_cec applies Adjust once before delegating to De Soto.
    alpha = float(inputs["alpha_sc"]) * (1.0 - fit["Adjust"] / 100.0)

    def solve(condition: VECondition, index: int) -> SimulatedIVCurve:
        return _solve_single_diode_curve(
            condition_id=condition.condition_id or f"CEC{index}",
            label=condition.label,
            placa=placa,
            fit=fit,
            effective_irradiance_w_m2=condition.effective_irradiance_w_m2,
            cell_temperature_c=condition.cell_temperature_c,
            alpha_sc_desoto=alpha,
        )

    # A successful fit can still miss Isc. Compare terminal current, not photocurrent.
    stc = solve(VECondition(LEGACY_REFERENCE_IRRADIANCE_W_M2, placa.temp_ref_c, "STC"), 0)
    residuals = {
        "i_sc_a": stc.i_sc_a - placa.i_sc_a,
        "v_oc_v": stc.v_oc_v - placa.v_oc_v,
        "i_mp_a": stc.i_mp_a - placa.i_mp_a,
        "v_mp_v": stc.v_mp_v - placa.v_mp_v,
        "p_mp_w": stc.p_mp_w - placa.p_max_w,
    }
    return CECIVResult(
        placa=placa,
        fit_inputs=inputs,
        fit_parameters=fit,
        stc_residuals=MappingProxyType(residuals),
        curves=tuple(solve(condition, i) for i, condition in enumerate(grid, 1)),
    )


__all__ = [
    "CECIVResult",
    "CI2ErrorProfile",
    "CI2ModelSpec",
    "CI2ModuleIVResult",
    "CI2_MEASURED_CONDITION_LABEL",
    "CI2_MODEL_ORDER",
    "CI2_MODEL_SPECS",
    "CI2_TABLE_COLUMNS",
    "CIIVResult",
    "CIModuleIVResult",
    "CI_TABLE_COLUMNS",
    "ChainStage",
    "ChainStageContract",
    "CorrectionChainLink",
    "CorrectionChainResult",
    "DEFAULT_VE_GRID",
    "DataOrigin",
    "DerivedModuleTemperature",
    "IVCalculationError",
    "IVCorrectionUnavailableError",
    "IVError",
    "IVMethod",
    "IVMethodSpec",
    "IVValidationError",
    "IV_CORRECTION_CHAIN_CONTRACTS",
    "IV_CORRECTION_CHAIN_STAGES",
    "IV_METHODS",
    "KELVIN_OFFSET_C",
    "LEGACY_IV_DESOTO_DEGDT",
    "LEGACY_IV_DESOTO_EG_REF_EV",
    "LEGACY_IV_FIT_CELLTYPE",
    "LEGACY_IV_FIT_TEMP_REF_C",
    "LEGACY_IV_GRID_POINTS",
    "LEGACY_IV_SOLVER_METHOD",
    "LEGACY_REFERENCE_IRRADIANCE_W_M2",
    "LEGACY_VE_GAMMA_PMP_PERCENT_PER_C",
    "MeasuredCurveSummary",
    "PECondition",
    "PEIVResult",
    "PEModuleIVResult",
    "PEVariant",
    "PE_INPUT_COLUMNS",
    "PE_TABLE_COLUMNS",
    "SensorThermalCondition",
    "SimulatedCorrectionCurve",
    "SimulatedIVCurve",
    "VECondition",
    "VEIVResult",
    "VEModuleIVResult",
    "VE_TABLE_COLUMNS",
    "calculate_cec_iv_v1",
    "calculate_ci2_iv",
    "calculate_ci_iv",
    "calculate_pe_iv",
    "calculate_ve_iv",
    "derive_tmod_from_voc",
    "normalize_pe_conditions",
    "normalize_ve_grid",
    "prepare_correction_chain",
    "prepare_correction_chain_item",
    "sensor_condition_from_info_row",
    "simulate_iv_for_correction",
]
