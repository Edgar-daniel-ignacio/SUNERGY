"""S7 I-V curve correction (M2 and M2N), bootstrap, and STC compliance check.

Anchored read-only to legacy/Input_File_DIV_Mac_Informe.py:5819-6488 (IV_CI_cor),
:7080-7800 (Rs_e, find_k_sweep, Temperature_coeffs, linear_fit, correction_IV,
correction_IV_s), :7803-8052 (minimos, minimos_s), :8358-8850 (Bootstrap,
Bootstrap2, Comprobacion), and legacy/GIU_Final_Presetacion.py:535-629,
:3791-4127 (Tipo_d_Metodo, Tipo_d_Medicion, Tipo_d_Analisis, Table_Selection,
Real_Average, Tabla_R_Boots).

Preserves the exact legacy mathematics and reporting column/row labels while keeping
method (M2/M2N), curve origin (measured/simulated), analysis action (Medidos/Simulados/
Simu_Med), measurement mode (Completos/Promedio), table selection, representative-
curve switch, and 3,000 x 12 trimmed-mean bootstrap + Comprobacion (n=30, df=29, +-3%)
decoupled with one execution path per operation.

Legacy Bootstrap/Bootstrap2 draw from global NumPy MT19937 without fixing a seed;
modern helpers default to LEGACY_BOOTSTRAP_DEFAULT_SEED = 0 on an isolated
numpy.random.RandomState and record the exact initial MT19937 generator state for
reproducible replay.

No Dash, Plotly, HTTP, FastAPI, disk I/O, input mutation, or legacy imports.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Any, Final, Literal

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib
from scipy import stats  # type: ignore[import-untyped]
from scipy.stats import ks_2samp, trim_mean  # type: ignore[import-untyped]

from sunergy.contracts import Placa
from sunergy.iv import (
    KELVIN_OFFSET_C,
    LEGACY_IV_DESOTO_DEGDT,
    LEGACY_IV_DESOTO_EG_REF_EV,
    LEGACY_IV_FIT_TEMP_REF_C,
    LEGACY_IV_GRID_POINTS,
    LEGACY_IV_SOLVER_METHOD,
    LEGACY_REFERENCE_IRRADIANCE_W_M2,
    CorrectionChainLink,
    CorrectionChainResult,
    IVCalculationError,
    IVValidationError,
    SimulatedIVCurve,
    _fit_plate,
    _solve_single_diode_curve,
    prepare_correction_chain,
)
from sunergy.measurements import LoadedMeasurementBook, MeasuredCurve

type Float64Array = np.ndarray[Any, np.dtype[np.float64]]
type CorrectionMethod = Literal["M2", "M2N"]
type MeasurementMode = Literal["Completos", "Promedio"]
type AnalysisAction = Literal["Medidos", "Simulados", "Simu_Med"]
type TableSelection = Literal["Med_i", "Sim_u", "Med_i/Sim_u"]
type CurveOrigin = Literal["measured", "simulated"]
type KStrategy = Literal["find_k_sweep", "ri_2_div_100"]
type RepresentativeCurveStatus = Literal["disabled", "pending_f2_024_bootstrap"]
type RepresentativeCurveSwitchInput = (
    bool | int | Sequence[int] | Literal["Curva representativa", "Sin curva representativa"]
)

CORRECTION_METHODS: Final[tuple[CorrectionMethod, ...]] = ("M2", "M2N")
MEASUREMENT_MODES: Final[tuple[MeasurementMode, ...]] = ("Completos", "Promedio")
ANALYSIS_ACTIONS: Final[tuple[AnalysisAction, ...]] = ("Medidos", "Simulados", "Simu_Med")
TABLE_SELECTIONS: Final[tuple[TableSelection, ...]] = ("Med_i", "Sim_u", "Med_i/Sim_u")
CURVE_ORIGINS: Final[tuple[CurveOrigin, ...]] = ("measured", "simulated")

LEGACY_REFERENCE_CURVE_POINTS: Final[int] = 250
LEGACY_M2_KELVIN_OFFSET_C: Final[float] = 273.0
LEGACY_TEMP_COEFF_TEMPERATURES_C: Final[tuple[int, ...]] = (25, 30, 40, 50, 60, 70)
LEGACY_M2N_MEASURED_IRRADIANCE_GRID_W_M2: Final[tuple[int, ...]] = (
    400,
    500,
    600,
    700,
    800,
    900,
    1000,
    1100,
)
LEGACY_M2N_SIMULATED_IRRADIANCE_GRID_W_M2: Final[tuple[int, ...]] = (
    200,
    300,
    400,
    500,
    600,
    700,
    800,
    900,
    1000,
    1100,
)
LEGACY_K_SWEEP_MIN: Final[float] = 0.0
LEGACY_K_SWEEP_MAX: Final[float] = 0.01
LEGACY_K_SWEEP_STEP: Final[float] = 0.0001
LEGACY_K_CLAMP_MIN: Final[float] = 0.0003
LEGACY_K_CLAMP_MAX: Final[float] = 0.002
LEGACY_EXTRAPOLATION_LOW_POINTS: Final[int] = 95
LEGACY_EXTRAPOLATION_HIGH_POINTS: Final[int] = 4
LEGACY_MINIMOS_SLOPE_THRESHOLD: Final[float] = 0.0001
LEGACY_MINIMOS_VOC_TARGET_V: Final[float] = 37.85
LEGACY_KS_SHAPE_WARNING_THRESHOLD: Final[float] = 0.2

REPRESENTATIVE_CURVE_ENABLED_CODE: Final[int] = 1
REPRESENTATIVE_CURVE_DISABLED_CODE: Final[int] = 2
REPRESENTATIVE_CURVE_MIN_RECOMMENDED: Final[int] = 5
REPRESENTATIVE_CURVE_BETTER_RECOMMENDED: Final[int] = 10
REPRESENTATIVE_CURVE_IDEAL_RECOMMENDED: Final[int] = 30

LEGACY_BOOTSTRAP_SAMPLES: Final[int] = 3000
LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE: Final[int] = 12
LEGACY_BOOTSTRAP_TRIM_PROPORTION: Final[float] = 0.05
LEGACY_BOOTSTRAP_EXTRAPOLATION_LOW_POINTS: Final[int] = 95
LEGACY_BOOTSTRAP_EXTRAPOLATION_HIGH_POINTS: Final[int] = 4
LEGACY_BOOTSTRAP_MIN_CURVE_POINTS: Final[int] = 6
LEGACY_BOOTSTRAP_DEFAULT_SEED: Final[int] = 0
LEGACY_COMPROBACION_N: Final[int] = 30
LEGACY_COMPROBACION_DF: Final[int] = 29
LEGACY_COMPROBACION_TOLERANCE_RATIO: Final[float] = 0.03
LEGACY_COMPROBACION_CONFIDENCE_QUANTILE: Final[float] = 0.975

BOOTSTRAP_IVR_COLUMNS: Final[tuple[str, ...]] = ("V3", "I3", "Vstd", "Istd", "Pstd", "P3")
BOOTSTRAP_IVR_1_COLUMNS: Final[tuple[str, ...]] = ("V3", "I3", "P3")
COMPROBACION_COLUMNS: Final[tuple[str, ...]] = (
    "Parámetro",
    "Medido",
    "STC Centro",
    "STC -3%",
    "STC +3%",
    "¿Dentro del Rango?",
    "IC 95% Min",
    "IC 95% Max",
    "Resultado",
)
COMPROBACION_PARAMETERS: Final[tuple[str, ...]] = ("Voc", "Isc", "Pmax", "Vmax", "Imax")

MEDIDOS_TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "Irradiancia_m",
    "Temperatura_m",
    "VOC",
    "ISC",
    "Potencia",
    "Error % Voc",
    "Error % Isc",
    "Error % Pot",
)
SIMULADOS_TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "Irradiancia_m",
    "Temperatura_m",
    "VOC_s",
    "ISC_s",
    "Potencia_s",
    "Error % Voc_s",
    "Error % Isc_s",
    "Error % Pot_s",
)
SIMU_MED_MEASURED_TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "Irradiancia_m",
    "Temperatura_m",
    "Voc_m",
    "Corriente_m",
    "Potencia_m",
    "Error % Voc vs STC",
    "Error % Isc vs STC",
    "Error % Pot vs STC",
)
SIMU_MED_SIMULATED_TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "Irradiancia_m",
    "Temperatura_m",
    "VOC_s",
    "ISC_s",
    "Potencia_s",
    "Error % Voc_s vs STC",
    "Error % Isc_s vs STC",
    "Error % Pot_s vs STC",
)
SIMU_MED_COMPARISON_TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "Irradiancia_m",
    "Temperatura_m",
    "Voc_m",
    "Corriente_m",
    "Potencia_m",
    "Voc_s",
    "Isc_s",
    "Pot_s",
    "Error%Voc_m vs Voc_s",
    "Error%Isc_m vs Isc_s",
    "Error%Pot_m vs Pot_s ",
)
SUMMARY_AVERAGE_COLUMNS: Final[tuple[str, str]] = ("Parametros", "Valores")
SUMMARY_SINGLE_PARAM_LABELS: Final[tuple[str, ...]] = (
    "VOC",
    "ISC",
    "Potencia",
    "Error %_ Voc",
    "Error % Isc",
    "Error % Pot",
)
SUMMARY_SIMU_MED_PARAM_LABELS: Final[tuple[str, ...]] = (
    "VOC_m",
    "ISC_m",
    "Potencia_m",
    "Voc_s",
    "Isc_s",
    "Pot_s",
    "Error %Voc_m vs Voc_s",
    "Error %Isc_m vs Isc_s",
    "Error %Pot_m vs Pot_s",
)
SUMMARY_SIMU_MED_MEASURED_LABELS: Final[tuple[str, ...]] = (
    "VOC_m",
    "ISC_m",
    "Potencia_m",
    "Error %Voc_m vs STC ",
    "Error %Isc_m vs STC ",
    "Error %Pot_m vs STC",
)
SUMMARY_SIMU_MED_SIMULATED_LABELS: Final[tuple[str, ...]] = (
    "Voc_s",
    "Isc_s",
    "Pot_s",
    "Error %Voc_s vs STC",
    "Error %Isc_s vs STC",
    "Error %Pot_s vs STC",
)


class CorrectionError(ValueError):
    """Base error raised when S7 I-V correction inputs or calculations fail."""


class CorrectionValidationError(CorrectionError):
    """Raised when correction options, curves, or numeric inputs violate contracts."""


class CorrectionCalculationError(CorrectionError):
    """Raised when series resistance, fitting, extrapolation, or M2/M2N math fails."""


class RepresentativeCurveUnavailableError(NotImplementedError):
    """Raised when representative curve execution is requested before F2-024 is wired."""


@dataclass(frozen=True)
class OriginCorrectionSpec:
    """Declarative legacy parameters distinguishing measured vs simulated correction paths."""

    origin: CurveOrigin
    legacy_function: str
    recompute_temp_coeffs: bool
    m2n_irradiance_grid_w_m2: tuple[int, ...]
    k_strategy: KStrategy
    compute_ks_diagnostic: bool


ORIGIN_CORRECTION_SPECS: Final[Mapping[CurveOrigin, OriginCorrectionSpec]] = MappingProxyType(
    {
        "measured": OriginCorrectionSpec(
            origin="measured",
            legacy_function="correction_IV",
            recompute_temp_coeffs=True,
            m2n_irradiance_grid_w_m2=LEGACY_M2N_MEASURED_IRRADIANCE_GRID_W_M2,
            k_strategy="find_k_sweep",
            compute_ks_diagnostic=True,
        ),
        "simulated": OriginCorrectionSpec(
            origin="simulated",
            legacy_function="correction_IV_s",
            recompute_temp_coeffs=False,
            m2n_irradiance_grid_w_m2=LEGACY_M2N_SIMULATED_IRRADIANCE_GRID_W_M2,
            k_strategy="ri_2_div_100",
            compute_ks_diagnostic=False,
        ),
    }
)


@dataclass(frozen=True)
class M2NPlateContext:
    """Precomputed M2N irradiance-polynomial and STC reference context for one origin."""

    origin: CurveOrigin
    alpha_percent_per_c: float
    beta_percent_per_c: float
    gamma_percent_per_c: float
    fit_parameters: Mapping[str, float]
    irradiance_grid_w_m2: tuple[int, ...]
    voc_by_irradiance_v: Mapping[int, float]
    voc_ref_v: float
    b1: float
    b2: float
    stc_voltage_v: tuple[float, ...]
    stc_current_a: tuple[float, ...]


@dataclass(frozen=True)
class ExtrapolatedCurve:
    """Corrected I-V curve extended to Isc and Voc via legacy linear extrapolation (l / ls)."""

    voltage_v: tuple[float, ...]
    current_a: tuple[float, ...]
    power_w: tuple[float, ...]
    voc_extrapolated_v: float
    isc_extrapolated_a: float
    v_mp_v: float
    i_mp_a: float
    p_mp_w: float

    def to_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame with legacy V3, I3, P3 columns."""
        return pd.DataFrame(
            {
                "V3": list(self.voltage_v),
                "I3": list(self.current_a),
                "P3": list(self.power_w),
            }
        )

    def to_legacy_tuple(
        self,
    ) -> tuple[pd.Series, pd.Series, pd.Series]:
        """Return (V3, I3, P3) Series tuple matching legacy Tabla_corregidos/Tabla_simuladas."""
        df = self.to_dataframe()
        return (df["V3"], df["I3"], df["P3"])


@dataclass(frozen=True)
class CorrectedCurveData:
    """Full corrected curve payload and diagnostics for one curve and one origin."""

    curve_key: str
    curve_id: str | None
    method: CorrectionMethod
    origin: CurveOrigin
    irradiance_w_m2: float
    reported_temperature_c: float
    effective_temperature_c: float
    voc_measured_v: float
    raw_voltage_v: tuple[float, ...]
    raw_current_a: tuple[float, ...]
    raw_power_w: tuple[float, ...]
    corrected_voltage_v: tuple[float, ...]
    corrected_current_a: tuple[float, ...]
    corrected_power_w: tuple[float, ...]
    extrapolated: ExtrapolatedCurve
    voc_v: float
    isc_a: float
    pmax_w: float
    v_mp_v: float
    i_mp_a: float
    rs_medido_ohm: float
    rs_stc_ohm: float
    rs_avg_ohm: float
    rs_e_ohm: float
    ri_2_ohm: float
    k_ohm_per_c: float | None
    k_unclamped_ohm_per_c: float | None
    k_clamped: bool
    b1: float | None
    b2: float | None
    voc_ref_v: float | None
    ks_statistic: float | None
    ks_pvalue: float | None
    ks_shape_warning: bool

    def corrected_dataframe(self) -> pd.DataFrame:
        """Return a fresh DataFrame with raw (V3, I3, P3) or (V3_s, I3_s, P3_s) columns."""
        if self.origin == "measured":
            return pd.DataFrame(
                {
                    "V3": list(self.corrected_voltage_v),
                    "I3": list(self.corrected_current_a),
                    "P3": list(self.corrected_power_w),
                }
            )
        return pd.DataFrame(
            {
                "V3_s": list(self.corrected_voltage_v),
                "I3_s": list(self.corrected_current_a),
                "P3_s": list(self.corrected_power_w),
            }
        )


@dataclass(frozen=True)
class BootstrapRNGState:
    """Captured NumPy MT19937 generator state for reproducible legacy bootstrap replay."""

    seed: int | None
    bit_generator: str
    key: tuple[int, ...]
    pos: int
    has_gauss: int
    cached_gaussian: float

    def to_numpy_state(self) -> tuple[str, np.ndarray[Any, np.dtype[np.uint32]], int, int, float]:
        """Return the 5-tuple accepted by numpy.random.RandomState.set_state."""
        return (
            self.bit_generator,
            np.asarray(self.key, dtype=np.uint32),
            self.pos,
            self.has_gauss,
            self.cached_gaussian,
        )


@dataclass(frozen=True)
class BootstrapResult:
    """Output of legacy Bootstrap / Bootstrap2 without Dash or Plotly side effects."""

    enabled: bool
    ivr_df: pd.DataFrame
    ivr_1_df: pd.DataFrame
    initial_rng_state: BootstrapRNGState | None
    ending_rng_state: BootstrapRNGState | None
    sample_count: int
    subsample_size: int
    trim_proportion: float
    curve_count: int
    truncated_length: int
    mpp_measured_v: float | None
    mpp_measured_i: float | None
    mpp_measured_p: float | None
    error_porcentual_ivr: Mapping[str, float]

    def ivr_table(self) -> pd.DataFrame:
        """Return a defensive copy of IVR."""
        return self.ivr_df.copy(deep=True)

    def representative_curve_table(self) -> pd.DataFrame:
        """Return a defensive copy of IVR_1."""
        return self.ivr_1_df.copy(deep=True)


@dataclass(frozen=True)
class RepresentativeBootstrapResult:
    """Combined F2-024 Bootstrap / Bootstrap2 and Comprobacion results for CorrectionResult."""

    enabled: bool
    analysis_action: AnalysisAction
    active_origins: tuple[CurveOrigin, ...]
    measured: BootstrapResult | None
    simulated: BootstrapResult | None
    measured_comprobacion_df: pd.DataFrame
    simulated_comprobacion_df: pd.DataFrame

    def measured_comprobacion_table(self) -> pd.DataFrame:
        """Return a defensive copy of measured Comprobacion results."""
        return self.measured_comprobacion_df.copy(deep=True)

    def simulated_comprobacion_table(self) -> pd.DataFrame:
        """Return a defensive copy of simulated Comprobacion results."""
        return self.simulated_comprobacion_df.copy(deep=True)


@dataclass(frozen=True)
class RepresentativeCurveState:
    """State of the Real_Average switch and F2-024 bootstrap readiness."""

    enabled: bool
    legacy_value: tuple[int, ...]
    label: str
    analysis_action: AnalysisAction
    active_origins: tuple[CurveOrigin, ...]
    available_curve_count: int
    meets_minimum_curves: bool
    meets_preferred_curves: bool
    meets_ideal_curves: bool
    status: RepresentativeCurveStatus
    measured_curves: Mapping[str, ExtrapolatedCurve]
    simulated_curves: Mapping[str, ExtrapolatedCurve]

    def to_legacy_tables(
        self,
    ) -> tuple[
        dict[str, tuple[pd.Series, pd.Series, pd.Series]],
        dict[str, tuple[pd.Series, pd.Series, pd.Series]],
    ]:
        """Return (Tabla_corregidos, Tabla_simuladas) dicts ready for F2-024 Bootstrap."""
        tabla_corregidos = {
            key: curve.to_legacy_tuple() for key, curve in self.measured_curves.items()
        }
        tabla_simuladas = {
            key: curve.to_legacy_tuple() for key, curve in self.simulated_curves.items()
        }
        return tabla_corregidos, tabla_simuladas


@dataclass(frozen=True)
class TableSelectionResult:
    """Resolved secondary table from legacy Table_Selection (Med_i, Sim_u, Med_i/Sim_u)."""

    selection: TableSelection | None
    visible: bool
    analysis_action: AnalysisAction
    measurement_mode: MeasurementMode
    table: pd.DataFrame


@dataclass(frozen=True)
class CorrectionResult:
    """Complete output of S7 M2/M2N correction across a chain or measurement book."""

    placa: Placa
    method: CorrectionMethod
    measurement_mode: MeasurementMode
    analysis_action: AnalysisAction
    items: tuple[CorrectionChainLink, ...]
    measured_results: tuple[CorrectedCurveData, ...]
    simulated_results: tuple[CorrectedCurveData, ...]
    reference_curve: SimulatedIVCurve | None
    tabla_df: pd.DataFrame
    tabla_m_df: pd.DataFrame
    tabla_s_df: pd.DataFrame
    table_selector_visible: bool
    representative_curve: RepresentativeCurveState
    measurement_book_sha256: str | None = None

    def primary_table(self) -> pd.DataFrame:
        """Return a copy of the primary result table (Tabla)."""
        return self.tabla_df.copy(deep=True)

    def measured_table(self) -> pd.DataFrame:
        """Return a copy of the measured summary table (Tabla_m)."""
        return self.tabla_m_df.copy(deep=True)

    def simulated_table(self) -> pd.DataFrame:
        """Return a copy of the simulated summary table (Tabla_s)."""
        return self.tabla_s_df.copy(deep=True)

    def select_table(self, selection: TableSelection | None) -> TableSelectionResult:
        """Select a Table_Selection view matching legacy Tabla_select."""
        return select_correction_table(self, selection)


def _require_finite_float(value: object, *, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        raise CorrectionValidationError(f"{name} must be a real number, got {type(value).__name__}")
    numeric = float(value)
    if not isfinite(numeric):
        raise CorrectionValidationError(f"{name} must be finite, got {value!r}")
    return numeric


def _require_1d_float_array(values: object, *, name: str, min_len: int = 1) -> Float64Array:
    if isinstance(values, (str, bytes)):
        raise CorrectionValidationError(f"{name} must be a numeric sequence, not str/bytes")
    try:
        arr = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as error:
        raise CorrectionValidationError(f"{name} must be numeric: {error}") from error
    if arr.ndim != 1:
        raise CorrectionValidationError(f"{name} must be 1D, got ndim={arr.ndim}")
    if arr.size < min_len:
        raise CorrectionValidationError(
            f"{name} must contain at least {min_len} points, got {arr.size}"
        )
    if not np.all(np.isfinite(arr)):
        raise CorrectionValidationError(f"{name} contains non-finite values")
    return arr.astype(np.float64, copy=True)


def _validate_method(method: object) -> CorrectionMethod:
    if method not in CORRECTION_METHODS:
        raise CorrectionValidationError(
            f"method must be one of {CORRECTION_METHODS}, got {method!r}"
        )
    return method


def _validate_measurement_mode(measurement_mode: object) -> MeasurementMode:
    if measurement_mode not in MEASUREMENT_MODES:
        raise CorrectionValidationError(
            f"measurement_mode must be one of {MEASUREMENT_MODES}, got {measurement_mode!r}"
        )
    return measurement_mode


def _validate_analysis_action(analysis_action: object) -> AnalysisAction:
    if analysis_action not in ANALYSIS_ACTIONS:
        raise CorrectionValidationError(
            f"analysis_action must be one of {ANALYSIS_ACTIONS}, got {analysis_action!r}"
        )
    return analysis_action


def _validate_origin(origin: object) -> CurveOrigin:
    if origin not in CURVE_ORIGINS:
        raise CorrectionValidationError(f"origin must be one of {CURVE_ORIGINS}, got {origin!r}")
    return origin


def _validate_placa(placa: object) -> Placa:
    if not isinstance(placa, Placa):
        raise CorrectionValidationError(
            f"placa must be a validated Placa, got {type(placa).__name__}"
        )
    return placa


def _extract_curve_arrays(
    curve: MeasuredCurve | pd.DataFrame,
    *,
    v_col: str = "Volts",
    i_col: str = "Amps",
    w_col: str | None = "Watts",
    min_len: int = 1,
) -> tuple[Float64Array, Float64Array, Float64Array | None]:
    if isinstance(curve, MeasuredCurve):
        volts = _require_1d_float_array(curve.volts, name="volts", min_len=min_len)
        amps = _require_1d_float_array(curve.amps, name="amps", min_len=min_len)
        watts = (
            _require_1d_float_array(curve.watts, name="watts", min_len=min_len)
            if w_col is not None
            else None
        )
    elif isinstance(curve, pd.DataFrame):
        required = [v_col, i_col] if w_col is None else [v_col, i_col, w_col]
        missing = [col for col in required if col not in curve.columns]
        if missing:
            raise CorrectionValidationError(
                f"Curve DataFrame missing required columns {missing}; found {list(curve.columns)}"
            )
        volts = _require_1d_float_array(curve[v_col].to_numpy(), name=v_col, min_len=min_len)
        amps = _require_1d_float_array(curve[i_col].to_numpy(), name=i_col, min_len=min_len)
        watts = (
            _require_1d_float_array(curve[w_col].to_numpy(), name=w_col, min_len=min_len)
            if w_col is not None
            else None
        )
    else:
        raise CorrectionValidationError(
            f"curve must be a MeasuredCurve or pandas DataFrame, got {type(curve).__name__}"
        )

    if volts.size != amps.size or (watts is not None and watts.size != volts.size):
        raise CorrectionValidationError("Curve voltage, current, and power columns must match size")
    return volts, amps, watts


def linear_fit(
    x: Sequence[float] | np.ndarray[Any, Any] | pd.Series,
    y: Sequence[float] | np.ndarray[Any, Any] | pd.Series,
) -> tuple[float, float, float, Float64Array]:
    """Perform ordinary least-squares line fit matching legacy linear_fit (:7294-7301)."""
    x_arr = _require_1d_float_array(x, name="x", min_len=2)
    y_arr = _require_1d_float_array(y, name="y", min_len=2)
    if x_arr.size != y_arr.size:
        raise CorrectionValidationError(
            f"x and y must have identical lengths, got {x_arr.size} and {y_arr.size}"
        )
    if float(np.ptp(x_arr)) == 0.0:
        raise CorrectionCalculationError("x values must span a non-zero range for linear_fit")
    try:
        adjust = np.polyfit(x_arr, y_arr, deg=1)
    except (np.linalg.LinAlgError, ValueError) as error:
        raise CorrectionCalculationError(f"linear_fit failed: {error}") from error
    slope = float(adjust[0])
    intercept = float(adjust[1])
    y_fit = (slope * x_arr + intercept).astype(np.float64, copy=False)
    ss_res = float(np.sum((y_arr - y_fit) ** 2))
    ss_tot = float(np.sum((y_arr - float(np.mean(y_arr))) ** 2))
    r2 = float("nan") if ss_tot == 0.0 else float(1.0 - (ss_res / ss_tot))
    return slope, intercept, r2, y_fit


def Rs_e(df: pd.DataFrame | MeasuredCurve, rs_SDM: float) -> tuple[float, float]:
    """Estimate experimental Rs_o and average ri matching legacy Rs_e (:7080-7174)."""
    rs_sdm = _require_finite_float(rs_SDM, name="rs_SDM")
    volts, amps, _ = _extract_curve_arrays(df, v_col="Volts", i_col="Amps", w_col=None, min_len=3)

    max_v = float(np.max(volts))
    dif = max_v * 0.03
    volt_voc = max_v - dif
    data_v = volts - volt_voc

    best_pos: int | None = None
    best_abs_diff = float("inf")
    for pos in range(volts.size):
        value = float(data_v[pos])
        if -1.0 < value < 1.0:
            abs_val = abs(value)
            if abs_val < best_abs_diff:
                best_abs_diff = abs_val
                best_pos = pos

    if best_pos is None:
        raise CorrectionCalculationError(
            "Rs_e could not locate any voltage sample within +-1 V of 0.97 * max(Volts)"
        )
    if volts.size - best_pos < 2:
        raise CorrectionCalculationError(
            "Rs_e requires at least two points after the 0.97 * max(Volts) anchor"
        )

    indices: list[int] = []
    for k in range(best_pos, volts.size - 1):
        if (float(volts[k]) - float(volts[k + 1])) < 0.0:
            indices.append(k)

    # Preserve legacy grouping loop (:7133-7154): only consecutive runs of length >= 2
    # contribute indices to listas, leaving the final element of each run as +2 target.
    listas: dict[int, list[int]] = {}
    z = 0
    for idx_pos, ind in enumerate(indices):
        if z not in listas:
            listas[z] = []
        if idx_pos == len(indices) - 1:
            break
        if (indices[idx_pos + 1] - indices[idx_pos]) == 1:
            listas[z].append(ind)
        else:
            z += 1

    if not listas:
        raise CorrectionCalculationError("Rs_e found no ascending voltage run near Voc")

    longest_key = max(listas, key=lambda key: len(listas[key]))
    longest_run = listas[longest_key]
    if not longest_run:
        raise CorrectionCalculationError(
            "Rs_e found no consecutive ascending voltage segment near Voc"
        )

    y1 = longest_run[0]
    y2 = longest_run[-1] + 2
    if y2 >= volts.size:
        raise CorrectionCalculationError(
            f"Rs_e upper endpoint index {y2} exceeds curve length {volts.size}"
        )
    delta_i = float(amps[y2] - amps[y1])
    if delta_i == 0.0:
        raise CorrectionCalculationError(
            "Rs_e encountered zero current difference across endpoints"
        )

    rs_o = abs(float(volts[y2] - volts[y1]) / delta_i) / 2.0
    ri = (rs_sdm + rs_o) / 2.0
    if not isfinite(rs_o) or not isfinite(ri):
        raise CorrectionCalculationError("Rs_e produced non-finite resistance values")
    return float(rs_o), float(ri)


def _find_k_sweep_detailed(
    v: Sequence[float] | np.ndarray[Any, Any] | pd.Series,
    i: Sequence[float] | np.ndarray[Any, Any] | pd.Series,
    G: float,
    T: float,
    alpha_rel: float,
    beta_rel: float,
    rs: float,
    voc_ref: float,
    B1: float,
    B2: float,
    ivcurve_STC: Mapping[str, Sequence[float] | np.ndarray[Any, Any] | pd.Series],
    tol: float = 1e-6,
) -> tuple[float, float, bool]:
    """Sweep IEC 60891 curve-shape factor k and report clamped + unclamped values."""
    _ = _require_finite_float(tol, name="tol")
    v_arr = _require_1d_float_array(v, name="v", min_len=1)
    i_arr = _require_1d_float_array(i, name="i", min_len=1)
    if v_arr.size != i_arr.size:
        raise CorrectionValidationError(
            f"v and i must have identical lengths, got {v_arr.size} and {i_arr.size}"
        )
    g_val = _require_finite_float(G, name="G")
    if g_val <= 0.0:
        raise CorrectionValidationError(f"G must be > 0, got {g_val}")
    t_val = _require_finite_float(T, name="T")
    if t_val <= -KELVIN_OFFSET_C:
        raise CorrectionValidationError(f"T must be > -273.15 degC, got {t_val}")
    alpha_val = _require_finite_float(alpha_rel, name="alpha_rel")
    beta_val = _require_finite_float(beta_rel, name="beta_rel")
    rs_val = _require_finite_float(rs, name="rs")
    voc_ref_val = _require_finite_float(voc_ref, name="voc_ref")
    b1_val = _require_finite_float(B1, name="B1")
    b2_val = _require_finite_float(B2, name="B2")

    if not isinstance(ivcurve_STC, Mapping) or "V" not in ivcurve_STC or "I" not in ivcurve_STC:
        raise CorrectionValidationError("ivcurve_STC must be a mapping with 'V' and 'I' keys")
    stc_v = _require_1d_float_array(ivcurve_STC["V"], name="ivcurve_STC['V']", min_len=1)
    stc_i = _require_1d_float_array(ivcurve_STC["I"], name="ivcurve_STC['I']", min_len=1)
    if stc_v.size != stc_i.size:
        raise CorrectionValidationError("ivcurve_STC['V'] and ivcurve_STC['I'] must match length")

    denom = 1.0 + alpha_val * (t_val - 25.0)
    if denom == 0.0:
        raise CorrectionCalculationError(
            "1 + alpha_rel * (T - 25) evaluated to zero in find_k_sweep"
        )

    pmp_target = stc_v * stc_i
    overlap = min(v_arr.size, pmp_target.size)
    i_corr = i_arr * 1000.0 / g_val / denom
    log_ratio = float(np.log(1000.0 / g_val))
    fg1 = b2_val * (log_ratio**2) + b1_val * log_ratio + 1.0
    if fg1 == 0.0:
        raise CorrectionCalculationError("fG1 evaluated to zero in find_k_sweep")

    k_range = np.arange(
        LEGACY_K_SWEEP_MIN,
        LEGACY_K_SWEEP_MAX,
        LEGACY_K_SWEEP_STEP,
        dtype=np.float64,
    )
    v_const_term = voc_ref_val * (beta_val * (25.0 - t_val) * fg1 + 1.0 - 1.0 / fg1)
    # Positional slice [:overlap] matches legacy pandas RangeIndex subtraction + np.std NaN skip.
    i_corr_ov = i_corr[:overlap]
    i_ov = i_arr[:overlap]
    v_ov = v_arr[:overlap]
    pmp_target_ov = pmp_target[:overlap]

    errors_std = np.empty(k_range.size, dtype=np.float64)
    for idx, k_val in enumerate(k_range):
        rs1 = rs_val + float(k_val) * (t_val - 25.0)
        v_corr = (
            v_ov
            - rs1 * (i_corr_ov - i_ov)
            - float(k_val) * i_corr_ov * (25.0 - t_val)
            + v_const_term
        )
        p_corr = i_corr_ov * v_corr
        errors = np.abs(p_corr - pmp_target_ov)
        errors_std[idx] = float(np.std(errors, ddof=0))

    k_unclamped = float(k_range[int(np.argmin(errors_std))])
    k_best = min(max(k_unclamped, LEGACY_K_CLAMP_MIN), LEGACY_K_CLAMP_MAX)
    was_clamped = k_best != k_unclamped
    return k_best, k_unclamped, was_clamped


def find_k_sweep(
    v: Sequence[float] | np.ndarray[Any, Any] | pd.Series,
    i: Sequence[float] | np.ndarray[Any, Any] | pd.Series,
    G: float,
    T: float,
    alpha_rel: float,
    beta_rel: float,
    rs: float,
    voc_ref: float,
    B1: float,
    B2: float,
    ivcurve_STC: Mapping[str, Sequence[float] | np.ndarray[Any, Any] | pd.Series],
    tol: float = 1e-6,
) -> float:
    """Return clamped IEC 60891 k factor matching legacy find_k_sweep (:7177-7208)."""
    k_best, _, _ = _find_k_sweep_detailed(
        v=v,
        i=i,
        G=G,
        T=T,
        alpha_rel=alpha_rel,
        beta_rel=beta_rel,
        rs=rs,
        voc_ref=voc_ref,
        B1=B1,
        B2=B2,
        ivcurve_STC=ivcurve_STC,
        tol=tol,
    )
    return k_best


def Temperature_coeffs(
    Tipo_celda: str,
    Vm: float,
    Im: float,
    Voc_l: float,
    Isc: float,
    Pm: float,
    alpha_abs: float,
    beta_abs: float,
    gama: float,
    Nc: int | float,
    T: float,
) -> tuple[float, float, float]:
    """Derive simulated temperature coefficients (alpha, beta, gamma) in %/degC (:7214-7292)."""
    vm_val = _require_finite_float(Vm, name="Vm")
    im_val = _require_finite_float(Im, name="Im")
    voc_val = _require_finite_float(Voc_l, name="Voc_l")
    isc_val = _require_finite_float(Isc, name="Isc")
    pm_val = _require_finite_float(Pm, name="Pm")
    alpha_pct = _require_finite_float(alpha_abs, name="alpha_abs")
    beta_pct = _require_finite_float(beta_abs, name="beta_abs")
    gamma_pct = _require_finite_float(gama, name="gama")
    nc_val = _require_finite_float(Nc, name="Nc")
    t_val = _require_finite_float(T, name="T")
    if voc_val <= 0.0 or isc_val <= 0.0 or pm_val <= 0.0 or nc_val <= 0.0:
        raise CorrectionValidationError("Voc_l, Isc, Pm, and Nc must be > 0")

    alpha_sc_abs = (alpha_pct / 100.0) * isc_val
    beta_voc_abs = (beta_pct / 100.0) * voc_val
    try:
        parameters = pvlib.ivtools.sdm.fit_cec_sam(
            Tipo_celda,
            vm_val,
            im_val,
            voc_val,
            isc_val,
            alpha_sc_abs,
            beta_voc_abs,
            gamma_pct,
            nc_val,
            temp_ref=t_val,
        )
    except (ValueError, RuntimeError, OverflowError) as error:
        raise CorrectionCalculationError(
            f"CEC/SAM fit failed in Temperature_coeffs: {error}"
        ) from error

    il_ref = float(parameters[0])
    io_ref = float(parameters[1])
    rs_ref = float(parameters[2])
    rsh_ref = float(parameters[3])
    a_ref = float(parameters[4])
    voc_t: list[float] = []
    isc_t: list[float] = []
    pm_t: list[float] = []

    for tcell in LEGACY_TEMP_COEFF_TEMPERATURES_C:
        try:
            il, i0, rs, rsh, n_ns_vth = pvlib.pvsystem.calcparams_desoto(
                effective_irradiance=LEGACY_REFERENCE_IRRADIANCE_W_M2,
                temp_cell=float(tcell),
                alpha_sc=alpha_sc_abs,
                a_ref=a_ref,
                I_L_ref=il_ref,
                I_o_ref=io_ref,
                R_sh_ref=rsh_ref,
                R_s=rs_ref,
                EgRef=LEGACY_IV_DESOTO_EG_REF_EV,
                dEgdT=LEGACY_IV_DESOTO_DEGDT,
            )
            sde_params = {
                "photocurrent": il,
                "saturation_current": i0,
                "resistance_series": rs,
                "resistance_shunt": rsh,
                "nNsVth": n_ns_vth,
            }
            curve_info = pvlib.pvsystem.singlediode(method=LEGACY_IV_SOLVER_METHOD, **sde_params)
            v_arr = np.linspace(0.0, float(curve_info["v_oc"]), LEGACY_IV_GRID_POINTS)
            i_arr = np.asarray(
                pvlib.pvsystem.i_from_v(
                    voltage=v_arr,
                    method=LEGACY_IV_SOLVER_METHOD,
                    **sde_params,
                ),
                dtype=np.float64,
            )
        except (ValueError, RuntimeError, OverflowError, ZeroDivisionError) as error:
            raise CorrectionCalculationError(
                f"Single-diode sweep failed in Temperature_coeffs at T={tcell}: {error}"
            ) from error

        voc_t.append(float(np.max(v_arr)))
        isc_t.append(float(np.max(i_arr)))
        pm_t.append(float(np.max(v_arr * i_arr)))

    t_grid = np.asarray(LEGACY_TEMP_COEFF_TEMPERATURES_C, dtype=np.float64)
    slope_voc, _, _, _ = linear_fit(t_grid, voc_t)
    slope_isc, _, _, _ = linear_fit(t_grid, isc_t)
    slope_pm, _, _, _ = linear_fit(t_grid, pm_t)

    # Legacy loop (:7267, :7290) overwrites local Isc, so alpha divides by simulated Isc at 70 C.
    beta = (slope_voc / voc_val) * 100.0
    alpha = (slope_isc / isc_t[-1]) * 100.0
    gamma = (slope_pm / pm_val) * 100.0
    return float(alpha), float(beta), float(gamma)


def _extrapolate_minimos_core(
    *,
    volts: Float64Array,
    amps: Float64Array,
    isc_target: float,
    include_voc_suffix: bool,
    use_slope_rule: bool,
) -> tuple[pd.DataFrame, float, pd.DataFrame]:
    d = volts.size
    if d < 4:
        raise CorrectionValidationError(f"minimos requires at least 4 curve points, got {d}")

    minimos_list: list[float] = []
    minimos_v_list: list[float] = []
    indice_list: list[int] = []
    pendiente_list: list[float] = []
    pendiente_v_list: list[float] = []
    indice_v_list: list[int] = []

    for k in range(3, d):
        x = volts[:k]
        y = amps[:k]
        try:
            slope_i, intercept_i = np.polyfit(x, y, deg=1)
        except (np.linalg.LinAlgError, ValueError) as error:
            raise CorrectionCalculationError(f"minimos polyfit failed at k={k}: {error}") from error

        indice_list.append(k)
        minimos_list.append(abs(isc_target - float(intercept_i)))
        pendiente_list.append(abs(float(slope_i)))

        if include_voc_suffix:
            x_v = volts[d - k : d]
            y_v = amps[d - k : d]
            try:
                slope_v, intercept_v = np.polyfit(x_v, y_v, deg=1)
            except (np.linalg.LinAlgError, ValueError) as error:
                raise CorrectionCalculationError(
                    f"minimos Voc-end polyfit failed at k={k}: {error}"
                ) from error
            indice_v_list.append(d - k)
            minimos_v_list.append(abs(LEGACY_MINIMOS_VOC_TARGET_V - float(intercept_v)))
            pendiente_v_list.append(abs(float(slope_v)))

    if include_voc_suffix:
        lista = pd.DataFrame(
            {
                "min": minimos_list,
                "min_v": minimos_v_list,
                "indice": indice_list,
                "indice_v": indice_v_list,
                "Pendiente": pendiente_list,
                "Pendiente V": pendiente_v_list,
            }
        ).set_index("indice")
    else:
        lista = pd.DataFrame(
            {
                "min": minimos_list,
                "indice": indice_list,
                "Pendiente": pendiente_list,
            }
        ).set_index("indice")

    if use_slope_rule:
        i_pend = int(lista["Pendiente"].idxmin())
        min_pendiente = float(lista["Pendiente"].loc[i_pend])
        i_min = int(lista["min"].idxmin())
        best_i = i_pend if min_pendiente <= LEGACY_MINIMOS_SLOPE_THRESHOLD else i_min
    else:
        best_i = int(lista["min"].idxmin())

    x_sel = volts[:best_i]
    y_sel = amps[:best_i]
    try:
        adjust = np.polyfit(x_sel, y_sel, deg=1)
    except (np.linalg.LinAlgError, ValueError) as error:
        raise CorrectionCalculationError(f"minimos final polyfit failed: {error}") from error
    isc_new = float(adjust[1])

    xn = np.linspace(0.0, float(volts[best_i - 1]), best_i, dtype=np.float64)
    yn = (float(adjust[0]) * xn + float(adjust[1])).astype(np.float64, copy=False)
    p = (xn * yn).astype(np.float64, copy=False)

    datos_nuevos = pd.DataFrame(
        {
            "I3": yn.tolist(),
            "V3": xn.tolist(),
            "P": p.tolist(),
            "I3R": y_sel.tolist(),
        }
    )
    cutoff_idx = int(np.argmin((yn - float(y_sel[0])) ** 2))
    datos_nuevos = datos_nuevos.iloc[:cutoff_idx]
    return datos_nuevos, isc_new, lista


def minimos(df: pd.DataFrame, Isco: float) -> tuple[pd.DataFrame, float, pd.DataFrame]:
    """Extrapolate corrected measured Isc matching legacy minimos (:7803-7868)."""
    isc_target = _require_finite_float(Isco, name="Isco")
    volts, amps, _ = _extract_curve_arrays(df, v_col="V3", i_col="I3", w_col=None, min_len=4)
    datos_nuevos, isc_new, lista = _extrapolate_minimos_core(
        volts=volts,
        amps=amps,
        isc_target=isc_target,
        include_voc_suffix=True,
        use_slope_rule=False,
    )
    return datos_nuevos, isc_new, lista


def minimos_s(dt: pd.DataFrame, Isco: float) -> tuple[pd.DataFrame, float]:
    """Extrapolate corrected simulated Isc matching legacy minimos_s (:7974-8052)."""
    isc_target = _require_finite_float(Isco, name="Isco")
    volts, amps, _ = _extract_curve_arrays(dt, v_col="V3_s", i_col="I3_s", w_col=None, min_len=4)
    datos_nuevos, isc_new, _ = _extrapolate_minimos_core(
        volts=volts,
        amps=amps,
        isc_target=isc_target,
        include_voc_suffix=False,
        use_slope_rule=True,
    )
    return datos_nuevos, isc_new


def _extrapolate_corrected_curve(
    v_corr: Float64Array,
    i_corr: Float64Array,
    p_corr: Float64Array,
) -> ExtrapolatedCurve:
    """Single shared l / ls endpoint extrapolation matching IV_CI_cor (:6020-6054, :6143-6177)."""
    d = v_corr.size
    if d < LEGACY_EXTRAPOLATION_HIGH_POINTS:
        raise CorrectionValidationError(
            f"Corrected curve needs at least {LEGACY_EXTRAPOLATION_HIGH_POINTS} points, got {d}"
        )
    try:
        recta = np.polyfit(
            v_corr[d - LEGACY_EXTRAPOLATION_HIGH_POINTS : d],
            i_corr[d - LEGACY_EXTRAPOLATION_HIGH_POINTS : d],
            deg=1,
        )
        rectai = np.polyfit(
            v_corr[:LEGACY_EXTRAPOLATION_LOW_POINTS],
            i_corr[:LEGACY_EXTRAPOLATION_LOW_POINTS],
            deg=1,
        )
    except (np.linalg.LinAlgError, ValueError) as error:
        raise CorrectionCalculationError(f"Curve extrapolation polyfit failed: {error}") from error
    if float(recta[0]) == 0.0 or float(rectai[0]) == 0.0:
        raise CorrectionCalculationError(
            "Zero slope encountered during Voc/Isc curve extrapolation"
        )

    voc_final = float((0.0 - float(recta[1])) / float(recta[0]))
    isc_final = float(rectai[1])

    i_lin = np.linspace(
        isc_final,
        float(i_corr[0]),
        LEGACY_EXTRAPOLATION_LOW_POINTS,
        endpoint=True,
        dtype=np.float64,
    )
    x_fit = np.abs((i_lin - float(rectai[1])) / float(rectai[0])).astype(np.float64, copy=False)
    p_fit = (x_fit * i_lin).astype(np.float64, copy=False)

    v_ext = np.concatenate([x_fit, v_corr[1:], np.array([voc_final], dtype=np.float64)])
    i_ext = np.concatenate([i_lin, i_corr[1:], np.array([0.0], dtype=np.float64)])
    p_ext = np.concatenate([p_fit, p_corr[1:], np.array([0.0], dtype=np.float64)])

    if not (
        np.all(np.isfinite(v_ext)) and np.all(np.isfinite(i_ext)) and np.all(np.isfinite(p_ext))
    ):
        raise CorrectionCalculationError("Non-finite values produced during curve extrapolation")

    idx_max = int(np.argmax(p_ext))
    return ExtrapolatedCurve(
        voltage_v=tuple(float(val) for val in v_ext),
        current_a=tuple(float(val) for val in i_ext),
        power_w=tuple(float(val) for val in p_ext),
        voc_extrapolated_v=voc_final,
        isc_extrapolated_a=isc_final,
        v_mp_v=float(v_ext[idx_max]),
        i_mp_a=float(i_ext[idx_max]),
        p_mp_w=float(p_ext[idx_max]),
    )


def _fit_m2n_plate_context(placa: Placa, origin: CurveOrigin) -> M2NPlateContext:
    spec = ORIGIN_CORRECTION_SPECS[origin]
    if spec.recompute_temp_coeffs:
        alpha_eff, beta_eff, gamma_eff = Temperature_coeffs(
            placa.cell_type,
            placa.v_mp_v,
            placa.i_mp_a,
            placa.v_oc_v,
            placa.i_sc_a,
            placa.p_max_w,
            placa.alpha_sc_percent_per_c,
            placa.beta_voc_percent_per_c,
            placa.gamma_pmp_percent_per_c,
            placa.cells_in_series,
            LEGACY_IV_FIT_TEMP_REF_C,
        )
    else:
        alpha_eff = float(placa.alpha_sc_percent_per_c)
        beta_eff = float(placa.beta_voc_percent_per_c)
        gamma_eff = float(placa.gamma_pmp_percent_per_c)

    alpha_sc_abs = (alpha_eff / 100.0) * placa.i_sc_a
    beta_voc_abs = (beta_eff / 100.0) * placa.v_oc_v
    try:
        raw_fit = pvlib.ivtools.sdm.fit_cec_sam(
            placa.cell_type,
            placa.v_mp_v,
            placa.i_mp_a,
            placa.v_oc_v,
            placa.i_sc_a,
            alpha_sc_abs,
            beta_voc_abs,
            gamma_eff,
            float(placa.cells_in_series),
            temp_ref=LEGACY_IV_FIT_TEMP_REF_C,
        )
    except (ValueError, RuntimeError, OverflowError) as error:
        raise CorrectionCalculationError(f"CEC/SAM fit failed in M2N context: {error}") from error

    fit_params: dict[str, float] = {
        "I_L_ref": float(raw_fit[0]),
        "I_o_ref": float(raw_fit[1]),
        "R_s": float(raw_fit[2]),
        "R_sh_ref": float(raw_fit[3]),
        "a_ref": float(raw_fit[4]),
    }

    voc_by_g: dict[int, float] = {}
    stc_curve: SimulatedIVCurve | None = None
    for g_val in spec.m2n_irradiance_grid_w_m2:
        try:
            curve = _solve_single_diode_curve(
                condition_id=f"m2n_{origin}_{g_val}",
                label=f"M2N {origin} G={g_val}",
                placa=placa,
                fit=fit_params,
                effective_irradiance_w_m2=float(g_val),
                cell_temperature_c=LEGACY_IV_FIT_TEMP_REF_C,
                alpha_sc_desoto=alpha_sc_abs,
                grid_points=LEGACY_IV_GRID_POINTS,
            )
        except IVCalculationError as error:
            raise CorrectionCalculationError(str(error)) from error
        voc_by_g[g_val] = float(max(curve.voltage_v))
        if g_val == int(LEGACY_REFERENCE_IRRADIANCE_W_M2):
            stc_curve = curve

    if stc_curve is None:
        raise CorrectionCalculationError("M2N irradiance grid must include 1000 W/m2")

    voc_ref = voc_by_g[1000]
    g_arr = np.asarray(spec.m2n_irradiance_grid_w_m2, dtype=np.float64)
    voc_arr = np.asarray([voc_by_g[g] for g in spec.m2n_irradiance_grid_w_m2], dtype=np.float64)
    x = np.log(LEGACY_REFERENCE_IRRADIANCE_W_M2 / g_arr)
    y = voc_ref / voc_arr
    para = np.polyfit(x, y, 2)
    b2 = float(para[0])
    b1 = float(para[1])

    return M2NPlateContext(
        origin=origin,
        alpha_percent_per_c=alpha_eff,
        beta_percent_per_c=beta_eff,
        gamma_percent_per_c=gamma_eff,
        fit_parameters=MappingProxyType(fit_params),
        irradiance_grid_w_m2=spec.m2n_irradiance_grid_w_m2,
        voc_by_irradiance_v=MappingProxyType(voc_by_g),
        voc_ref_v=voc_ref,
        b1=b1,
        b2=b2,
        stc_voltage_v=stc_curve.voltage_v,
        stc_current_a=stc_curve.current_a,
    )


def _compute_reference_curve(
    placa: Placa,
    *,
    irradiance_w_m2: float,
    temperature_c: float,
) -> SimulatedIVCurve:
    """Compute the 250-point reference curve shown in IV_CI_cor (:5830-5891)."""
    geff = _require_finite_float(irradiance_w_m2, name="reference_irradiance_w_m2")
    tcell = _require_finite_float(temperature_c, name="reference_temperature_c")
    if geff <= 0.0:
        raise CorrectionValidationError(f"reference_irradiance_w_m2 must be > 0, got {geff}")
    if tcell <= -KELVIN_OFFSET_C:
        raise CorrectionValidationError(
            f"reference_temperature_c must be > -273.15 degC, got {tcell}"
        )
    try:
        _, fit_params = _fit_plate(placa, temp_ref_c=LEGACY_IV_FIT_TEMP_REF_C)
        return _solve_single_diode_curve(
            condition_id="IV_CI_cor_ref",
            label=f"Temp:{tcell:.2f}, Irr: {geff:.2f}",
            placa=placa,
            fit=fit_params,
            effective_irradiance_w_m2=geff,
            cell_temperature_c=tcell,
            alpha_sc_desoto=placa.alpha_sc_percent_per_c,
            grid_points=LEGACY_REFERENCE_CURVE_POINTS,
        )
    except IVCalculationError as error:
        raise CorrectionCalculationError(str(error)) from error


def _correct_curve_with_context(
    placa: Placa,
    *,
    volts: Float64Array,
    amps: Float64Array,
    watts: Float64Array,
    irradiance_w_m2: float,
    effective_temperature_c: float,
    reported_temperature_c: float,
    voc_measured_v: float,
    method: CorrectionMethod,
    origin: CurveOrigin,
    curve_key: str,
    curve_id: str | None,
    m2n_context: M2NPlateContext | None,
) -> CorrectedCurveData:
    spec = ORIGIN_CORRECTION_SPECS[origin]
    alpha_placa = float(placa.alpha_sc_percent_per_c)
    beta_placa = float(placa.beta_voc_percent_per_c)
    gamma_placa = float(placa.gamma_pmp_percent_per_c)
    nc = float(placa.cells_in_series)

    idx_mpp_raw = int(np.argmax(watts))
    v_mp_raw = float(volts[idx_mpp_raw])
    i_mp_raw = float(amps[idx_mpp_raw])
    max_v_raw = float(np.max(volts))
    max_i_raw = float(np.max(amps))

    alpha_sc_abs = (alpha_placa / 100.0) * placa.i_sc_a
    beta_voc_abs = (beta_placa / 100.0) * placa.v_oc_v

    try:
        rs_medido = pvlib.ivtools.sdm.fit_cec_sam(
            placa.cell_type,
            v_mp_raw,
            i_mp_raw,
            max_v_raw,
            max_i_raw,
            alpha_sc_abs,
            beta_voc_abs,
            gamma_placa,
            nc,
            temp_ref=effective_temperature_c,
        )
        rs_stc = pvlib.ivtools.sdm.fit_cec_sam(
            placa.cell_type,
            placa.v_mp_v,
            placa.i_mp_a,
            placa.v_oc_v,
            placa.i_sc_a,
            alpha_sc_abs,
            beta_voc_abs,
            gamma_placa,
            nc,
            temp_ref=LEGACY_IV_FIT_TEMP_REF_C,
        )
    except (ValueError, RuntimeError, OverflowError) as error:
        raise CorrectionCalculationError(f"CEC/SAM fit failed in correction: {error}") from error

    rs_med_ohm = float(rs_medido[2])
    rs_stc_ohm = float(rs_stc[2])
    a_med = float(rs_medido[4])
    a_stc = float(rs_stc[4])
    rs_avg = (rs_med_ohm + rs_stc_ohm) / 2.0

    input_df = pd.DataFrame({"Volts": volts, "Amps": amps})
    rs_e_ohm, _ = Rs_e(input_df, rs_avg)
    ri_2_ohm = (rs_med_ohm + rs_stc_ohm + rs_e_ohm) / 3.0

    k_val: float | None = None
    k_unclamped: float | None = None
    k_clamped = False
    b1_val: float | None = None
    b2_val: float | None = None
    voc_ref_val: float | None = None
    ks_stat: float | None = None
    ks_pval: float | None = None
    ks_warning = False

    if method == "M2":
        alpha_rel = alpha_placa / 100.0
        beta_rel = beta_placa / 100.0
        a_avg = (a_stc + a_med) / 2.0
        r = rs_e_ohm

        i_corr = (
            amps
            * (1.0 + alpha_rel * (25.0 - effective_temperature_c))
            * (LEGACY_REFERENCE_IRRADIANCE_W_M2 / irradiance_w_m2)
        ).astype(np.float64, copy=False)
        thermal_voltage_term = a_avg * (
            1.0
            / (
                placa.elementary_charge_c
                / ((effective_temperature_c + LEGACY_M2_KELVIN_OFFSET_C) * placa.boltzmann_j_per_k)
            )
        )
        v_corr = (
            volts
            + (
                voc_measured_v * (beta_rel * (25.0 - effective_temperature_c))
                + thermal_voltage_term * np.log(LEGACY_REFERENCE_IRRADIANCE_W_M2 / irradiance_w_m2)
            )
            - (r * (i_corr - amps))
            - ((r / 100.0) * i_corr * (25.0 - effective_temperature_c))
        ).astype(np.float64, copy=False)
        p_corr = (v_corr * i_corr).astype(np.float64, copy=False)
    else:
        ctx = m2n_context if m2n_context is not None else _fit_m2n_plate_context(placa, origin)
        alpha_rel = ctx.alpha_percent_per_c / 100.0
        beta_rel = ctx.beta_percent_per_c / 100.0
        b1_val = ctx.b1
        b2_val = ctx.b2
        voc_ref_val = ctx.voc_ref_v

        if spec.k_strategy == "find_k_sweep":
            k_val, k_unclamped, k_clamped = _find_k_sweep_detailed(
                v=volts,
                i=amps,
                G=irradiance_w_m2,
                T=effective_temperature_c,
                alpha_rel=alpha_rel,
                beta_rel=beta_rel,
                rs=rs_avg,
                voc_ref=ctx.voc_ref_v,
                B1=ctx.b1,
                B2=ctx.b2,
                ivcurve_STC={"V": ctx.stc_voltage_v, "I": ctx.stc_current_a},
            )
        else:
            k_val = ri_2_ohm / 100.0
            k_unclamped = k_val

        denom = 1.0 + alpha_rel * (effective_temperature_c - 25.0)
        if denom == 0.0:
            raise CorrectionCalculationError("1 + alpha_rel * (T - 25) evaluated to zero in M2N")
        i_corr = (amps * LEGACY_REFERENCE_IRRADIANCE_W_M2 / irradiance_w_m2 / denom).astype(
            np.float64, copy=False
        )
        rs1 = ri_2_ohm + k_val * (effective_temperature_c - 25.0)
        log_g = float(np.log(LEGACY_REFERENCE_IRRADIANCE_W_M2 / irradiance_w_m2))
        fg1 = ctx.b2 * (log_g**2) + ctx.b1 * log_g + 1.0
        if fg1 == 0.0:
            raise CorrectionCalculationError("fG1 evaluated to zero in M2N")
        v_corr = (
            volts
            - rs1 * (i_corr - amps)
            - k_val * i_corr * (25.0 - effective_temperature_c)
            + ctx.voc_ref_v * (beta_rel * (25.0 - effective_temperature_c) * fg1 + 1.0 - 1.0 / fg1)
        ).astype(np.float64, copy=False)
        p_corr = (i_corr * v_corr).astype(np.float64, copy=False)

        if spec.compute_ks_diagnostic:
            max_raw_v = float(np.max(volts))
            max_corr_v = float(np.max(v_corr))
            if max_raw_v != 0.0 and max_corr_v != 0.0:
                ks_res = ks_2samp(volts / max_raw_v, v_corr / max_corr_v)
                ks_stat = float(ks_res.statistic)
                ks_pval = float(ks_res.pvalue)
                ks_warning = ks_stat > LEGACY_KS_SHAPE_WARNING_THRESHOLD

    if origin == "measured":
        corr_df = pd.DataFrame({"V3": v_corr, "I3": i_corr})
        _, isc_extrapolated, _ = minimos(corr_df, placa.i_sc_a)
    else:
        corr_df = pd.DataFrame({"V3_s": v_corr, "I3_s": i_corr})
        _, isc_extrapolated = minimos_s(corr_df, placa.i_sc_a)

    extrapolated = _extrapolate_corrected_curve(v_corr, i_corr, p_corr)
    voc_max = float(np.max(v_corr))
    pmax_max = float(np.max(p_corr))
    if origin == "measured":
        # Legacy Medidos (:6056-6063) and Simu_Med (:6380-6391) prepend (0, Isc_minimos, 0).
        v_with_zero = np.concatenate([np.array([0.0], dtype=np.float64), v_corr])
        i_with_isc = np.concatenate([np.array([isc_extrapolated], dtype=np.float64), i_corr])
        p_with_zero = np.concatenate([np.array([0.0], dtype=np.float64), p_corr])
        idx_mpp = int(np.argmax(p_with_zero))
        v_mp_v = float(v_with_zero[idx_mpp])
        i_mp_a = float(i_with_isc[idx_mpp])
    else:
        v_mp_v = extrapolated.v_mp_v
        i_mp_a = extrapolated.i_mp_a

    return CorrectedCurveData(
        curve_key=curve_key,
        curve_id=curve_id,
        method=method,
        origin=origin,
        irradiance_w_m2=irradiance_w_m2,
        reported_temperature_c=reported_temperature_c,
        effective_temperature_c=effective_temperature_c,
        voc_measured_v=voc_measured_v,
        raw_voltage_v=tuple(float(val) for val in volts),
        raw_current_a=tuple(float(val) for val in amps),
        raw_power_w=tuple(float(val) for val in watts),
        corrected_voltage_v=tuple(float(val) for val in v_corr),
        corrected_current_a=tuple(float(val) for val in i_corr),
        corrected_power_w=tuple(float(val) for val in p_corr),
        extrapolated=extrapolated,
        voc_v=voc_max,
        isc_a=float(isc_extrapolated),
        pmax_w=pmax_max,
        v_mp_v=v_mp_v,
        i_mp_a=i_mp_a,
        rs_medido_ohm=rs_med_ohm,
        rs_stc_ohm=rs_stc_ohm,
        rs_avg_ohm=rs_avg,
        rs_e_ohm=rs_e_ohm,
        ri_2_ohm=ri_2_ohm,
        k_ohm_per_c=k_val,
        k_unclamped_ohm_per_c=k_unclamped,
        k_clamped=k_clamped,
        b1=b1_val,
        b2=b2_val,
        voc_ref_v=voc_ref_val,
        ks_statistic=ks_stat,
        ks_pvalue=ks_pval,
        ks_shape_warning=ks_warning,
    )


def correct_curve(
    placa: Placa,
    *,
    curve: MeasuredCurve | pd.DataFrame,
    irradiance_w_m2: float,
    effective_temperature_c: float,
    voc_measured_v: float,
    method: CorrectionMethod,
    origin: CurveOrigin,
    reported_temperature_c: float | None = None,
    curve_key: str = "Df1",
    curve_id: str | None = None,
) -> CorrectedCurveData:
    """Apply legacy M2 or M2N correction to a single measured or simulated I-V curve."""
    checked_placa = _validate_placa(placa)
    checked_method = _validate_method(method)
    checked_origin = _validate_origin(origin)
    geff = _require_finite_float(irradiance_w_m2, name="irradiance_w_m2")
    if geff <= 0.0:
        raise CorrectionValidationError(f"irradiance_w_m2 must be > 0, got {geff}")
    t_eff = _require_finite_float(effective_temperature_c, name="effective_temperature_c")
    if t_eff <= -KELVIN_OFFSET_C:
        raise CorrectionValidationError(
            f"effective_temperature_c must be > -273.15 degC, got {t_eff}"
        )
    t_rep = (
        t_eff
        if reported_temperature_c is None
        else _require_finite_float(reported_temperature_c, name="reported_temperature_c")
    )
    if t_rep <= -KELVIN_OFFSET_C:
        raise CorrectionValidationError(
            f"reported_temperature_c must be > -273.15 degC, got {t_rep}"
        )
    voc_med = _require_finite_float(voc_measured_v, name="voc_measured_v")
    if voc_med <= 0.0:
        raise CorrectionValidationError(f"voc_measured_v must be > 0, got {voc_med}")
    if not isinstance(curve_key, str) or not curve_key.strip():
        raise CorrectionValidationError("curve_key must be a non-empty string")

    volts, amps, watts = _extract_curve_arrays(
        curve,
        v_col="Volts",
        i_col="Amps",
        w_col="Watts",
        min_len=4,
    )
    assert watts is not None
    resolved_id = (
        curve.curve_id if (curve_id is None and isinstance(curve, MeasuredCurve)) else curve_id
    )
    m2n_ctx = (
        _fit_m2n_plate_context(checked_placa, checked_origin) if checked_method == "M2N" else None
    )
    return _correct_curve_with_context(
        checked_placa,
        volts=volts,
        amps=amps,
        watts=watts,
        irradiance_w_m2=geff,
        effective_temperature_c=t_eff,
        reported_temperature_c=t_rep,
        voc_measured_v=voc_med,
        method=checked_method,
        origin=checked_origin,
        curve_key=curve_key.strip(),
        curve_id=resolved_id,
        m2n_context=m2n_ctx,
    )


def _stc_error_percent(stc_value: float, corrected_value: float) -> float:
    return abs((stc_value - corrected_value) / stc_value * 100.0)


def _build_single_origin_tables(
    *,
    placa: Placa,
    results: Sequence[CorrectedCurveData],
    action: Literal["Medidos", "Simulados"],
    measurement_mode: MeasurementMode,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    irrad = [item.irradiance_w_m2 for item in results]
    temp = [item.reported_temperature_c for item in results]
    voc = [item.voc_v for item in results]
    isc = [item.isc_a for item in results]
    pmax = [item.pmax_w for item in results]
    err_voc = [_stc_error_percent(placa.v_oc_v, val) for val in voc]
    err_isc = [_stc_error_percent(placa.i_sc_a, val) for val in isc]
    err_pot = [_stc_error_percent(placa.p_max_w, val) for val in pmax]

    cols = MEDIDOS_TABLE_COLUMNS if action == "Medidos" else SIMULADOS_TABLE_COLUMNS
    full_table = pd.DataFrame(
        dict(
            zip(
                cols,
                (irrad, temp, voc, isc, pmax, err_voc, err_isc, err_pot),
                strict=True,
            )
        )
    )
    if measurement_mode == "Completos":
        return full_table, pd.DataFrame(), pd.DataFrame()

    means = [float(full_table.iloc[:, col_idx].mean()) for col_idx in range(2, 8)]
    avg_table = pd.DataFrame(
        {
            SUMMARY_AVERAGE_COLUMNS[0]: list(SUMMARY_SINGLE_PARAM_LABELS),
            SUMMARY_AVERAGE_COLUMNS[1]: means,
        }
    )
    return avg_table, pd.DataFrame(), pd.DataFrame()


def _build_simu_med_tables(
    *,
    placa: Placa,
    measured_results: Sequence[CorrectedCurveData],
    simulated_results: Sequence[CorrectedCurveData],
    measurement_mode: MeasurementMode,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    irrad = [item.irradiance_w_m2 for item in measured_results]
    temp = [item.reported_temperature_c for item in measured_results]
    voc_m = [item.voc_v for item in measured_results]
    isc_m = [item.isc_a for item in measured_results]
    pot_m = [item.pmax_w for item in measured_results]
    err_voc_m = [_stc_error_percent(placa.v_oc_v, val) for val in voc_m]
    err_isc_m = [_stc_error_percent(placa.i_sc_a, val) for val in isc_m]
    err_pot_m = [_stc_error_percent(placa.p_max_w, val) for val in pot_m]

    irrad_s = [item.irradiance_w_m2 for item in simulated_results]
    temp_s = [item.reported_temperature_c for item in simulated_results]
    voc_s = [item.voc_v for item in simulated_results]
    isc_s = [item.isc_a for item in simulated_results]
    pot_s = [item.pmax_w for item in simulated_results]
    err_voc_s = [_stc_error_percent(placa.v_oc_v, val) for val in voc_s]
    err_isc_s = [_stc_error_percent(placa.i_sc_a, val) for val in isc_s]
    err_pot_s = [_stc_error_percent(placa.p_max_w, val) for val in pot_s]

    if any(val == 0.0 for val in voc_m + isc_m + pot_m):
        raise CorrectionCalculationError(
            "Zero measured corrected Voc/Isc/Pmax prevents Simu_Med relative error division"
        )

    err_voc_ms = [abs(m - s) / m * 100.0 for m, s in zip(voc_m, voc_s, strict=True)]
    err_isc_ms = [abs(m - s) / m * 100.0 for m, s in zip(isc_m, isc_s, strict=True)]
    err_pot_ms = [abs(m - s) / m * 100.0 for m, s in zip(pot_m, pot_s, strict=True)]

    tabla_m = pd.DataFrame(
        dict(
            zip(
                SIMU_MED_MEASURED_TABLE_COLUMNS,
                (irrad, temp, voc_m, isc_m, pot_m, err_voc_m, err_isc_m, err_pot_m),
                strict=True,
            )
        )
    )
    tabla_s = pd.DataFrame(
        dict(
            zip(
                SIMU_MED_SIMULATED_TABLE_COLUMNS,
                (irrad_s, temp_s, voc_s, isc_s, pot_s, err_voc_s, err_isc_s, err_pot_s),
                strict=True,
            )
        )
    )
    tabla = pd.DataFrame(
        dict(
            zip(
                SIMU_MED_COMPARISON_TABLE_COLUMNS,
                (
                    irrad,
                    temp,
                    voc_m,
                    isc_m,
                    pot_m,
                    voc_s,
                    isc_s,
                    pot_s,
                    err_voc_ms,
                    err_isc_ms,
                    err_pot_ms,
                ),
                strict=True,
            )
        )
    )

    if measurement_mode == "Completos":
        return tabla, tabla_m, tabla_s

    avg_tabla = pd.DataFrame(
        {
            SUMMARY_AVERAGE_COLUMNS[0]: list(SUMMARY_SIMU_MED_PARAM_LABELS),
            SUMMARY_AVERAGE_COLUMNS[1]: [
                float(tabla.iloc[:, col_idx].mean()) for col_idx in range(2, 11)
            ],
        }
    )
    avg_tabla_m = pd.DataFrame(
        {
            SUMMARY_AVERAGE_COLUMNS[0]: list(SUMMARY_SIMU_MED_MEASURED_LABELS),
            SUMMARY_AVERAGE_COLUMNS[1]: [
                float(tabla_m.iloc[:, 2].mean()),
                float(tabla_m.iloc[:, 3].mean()),
                float(tabla_m.iloc[:, 4].mean()),
                float(np.asarray(err_voc_m, dtype=np.float64).mean()),
                float(np.asarray(err_isc_m, dtype=np.float64).mean()),
                float(np.asarray(err_pot_m, dtype=np.float64).mean()),
            ],
        }
    )
    avg_tabla_s = pd.DataFrame(
        {
            SUMMARY_AVERAGE_COLUMNS[0]: list(SUMMARY_SIMU_MED_SIMULATED_LABELS),
            SUMMARY_AVERAGE_COLUMNS[1]: [
                float(tabla_s.iloc[:, 2].mean()),
                float(tabla_s.iloc[:, 3].mean()),
                float(tabla_s.iloc[:, 4].mean()),
                float(np.asarray(err_voc_s, dtype=np.float64).mean()),
                float(np.asarray(err_isc_s, dtype=np.float64).mean()),
                float(np.asarray(err_pot_s, dtype=np.float64).mean()),
            ],
        }
    )
    return avg_tabla, avg_tabla_m, avg_tabla_s


def select_correction_table(
    result: CorrectionResult,
    selection: TableSelection | None,
) -> TableSelectionResult:
    """Resolve legacy Table_Selection ('Med_i', 'Sim_u', 'Med_i/Sim_u') (:3981-4001)."""
    if not isinstance(result, CorrectionResult):
        raise CorrectionValidationError(
            f"result must be a CorrectionResult, got {type(result).__name__}"
        )
    if selection is not None and selection not in TABLE_SELECTIONS:
        raise CorrectionValidationError(
            f"selection must be None or one of {TABLE_SELECTIONS}, got {selection!r}"
        )
    if result.analysis_action != "Simu_Med" or selection is None:
        return TableSelectionResult(
            selection=selection,
            visible=False,
            analysis_action=result.analysis_action,
            measurement_mode=result.measurement_mode,
            table=pd.DataFrame(),
        )
    if selection == "Med_i":
        selected_df = result.measured_table()
    elif selection == "Sim_u":
        selected_df = result.simulated_table()
    else:
        selected_df = result.primary_table()
    return TableSelectionResult(
        selection=selection,
        visible=True,
        analysis_action=result.analysis_action,
        measurement_mode=result.measurement_mode,
        table=selected_df,
    )


def resolve_representative_curve_switch(
    switch: RepresentativeCurveSwitchInput = REPRESENTATIVE_CURVE_DISABLED_CODE,
) -> tuple[bool, tuple[int, ...], str]:
    """Normalize legacy Real_Average switch (1=enabled, 2=disabled, 2 precedes 1)."""
    if isinstance(switch, bool):
        if switch:
            return True, (REPRESENTATIVE_CURVE_ENABLED_CODE,), "Curva representativa"
        return False, (REPRESENTATIVE_CURVE_DISABLED_CODE,), "Sin curva representativa"
    if isinstance(switch, int):
        if switch == REPRESENTATIVE_CURVE_ENABLED_CODE:
            return True, (REPRESENTATIVE_CURVE_ENABLED_CODE,), "Curva representativa"
        if switch == REPRESENTATIVE_CURVE_DISABLED_CODE:
            return False, (REPRESENTATIVE_CURVE_DISABLED_CODE,), "Sin curva representativa"
        raise CorrectionValidationError(
            f"Integer representative-curve code must be 1 or 2, got {switch!r}"
        )
    if isinstance(switch, str):
        stripped = switch.strip()
        if stripped == "Curva representativa":
            return True, (REPRESENTATIVE_CURVE_ENABLED_CODE,), "Curva representativa"
        if stripped == "Sin curva representativa":
            return False, (REPRESENTATIVE_CURVE_DISABLED_CODE,), "Sin curva representativa"
        raise CorrectionValidationError(
            "String representative-curve switch must be 'Curva representativa' or "
            f"'Sin curva representativa', got {switch!r}"
        )
    if isinstance(switch, Sequence):
        codes: list[int] = []
        for item in switch:
            if isinstance(item, bool) or not isinstance(item, int):
                raise CorrectionValidationError(
                    f"Checklist items must be integers 1 or 2, got {item!r}"
                )
            if item not in (REPRESENTATIVE_CURVE_ENABLED_CODE, REPRESENTATIVE_CURVE_DISABLED_CODE):
                raise CorrectionValidationError(f"Checklist items must be 1 or 2, got {item!r}")
            codes.append(item)
        # Legacy Tabla_R_Boots (:4053) checks `if 2 in Rl:` before `if 1 in Rl:`.
        if REPRESENTATIVE_CURVE_DISABLED_CODE in codes or not codes:
            resolved_tuple = tuple(codes) if codes else (REPRESENTATIVE_CURVE_DISABLED_CODE,)
            return False, resolved_tuple, "Sin curva representativa"
        return True, (REPRESENTATIVE_CURVE_ENABLED_CODE,), "Curva representativa"

    raise CorrectionValidationError(
        f"Unsupported representative-curve switch type: {type(switch).__name__}"
    )


def _build_representative_state(
    *,
    enabled: bool,
    legacy_value: tuple[int, ...],
    label: str,
    analysis_action: AnalysisAction,
    measured_results: Sequence[CorrectedCurveData],
    simulated_results: Sequence[CorrectedCurveData],
) -> RepresentativeCurveState:
    active_origins: tuple[CurveOrigin, ...]
    if not enabled:
        active_origins = ()
    elif analysis_action == "Medidos":
        active_origins = ("measured",)
    elif analysis_action == "Simulados":
        active_origins = ("simulated",)
    else:
        active_origins = ("measured", "simulated")

    count = max(len(measured_results), len(simulated_results))
    measured_map = MappingProxyType(
        {item.curve_key: item.extrapolated for item in measured_results}
    )
    simulated_map = MappingProxyType(
        {item.curve_key: item.extrapolated for item in simulated_results}
    )
    status: RepresentativeCurveStatus = "pending_f2_024_bootstrap" if enabled else "disabled"
    return RepresentativeCurveState(
        enabled=enabled,
        legacy_value=legacy_value,
        label=label,
        analysis_action=analysis_action,
        active_origins=active_origins,
        available_curve_count=count,
        meets_minimum_curves=count >= REPRESENTATIVE_CURVE_MIN_RECOMMENDED,
        meets_preferred_curves=count >= REPRESENTATIVE_CURVE_BETTER_RECOMMENDED,
        meets_ideal_curves=count >= REPRESENTATIVE_CURVE_IDEAL_RECOMMENDED,
        status=status,
        measured_curves=measured_map,
        simulated_curves=simulated_map,
    )


def compute_representative_curve(
    result: CorrectionResult,
    *,
    switch: RepresentativeCurveSwitchInput | None = None,
) -> RepresentativeCurveState:
    """Resolve representative-curve switch and guard Bootstrap/Comprobacion for F2-024."""
    if not isinstance(result, CorrectionResult):
        raise CorrectionValidationError(
            f"result must be a CorrectionResult, got {type(result).__name__}"
        )
    if switch is None:
        state = result.representative_curve
    else:
        enabled, legacy_value, label = resolve_representative_curve_switch(switch)
        state = _build_representative_state(
            enabled=enabled,
            legacy_value=legacy_value,
            label=label,
            analysis_action=result.analysis_action,
            measured_results=result.measured_results,
            simulated_results=result.simulated_results,
        )
    if not state.enabled:
        return state
    raise RepresentativeCurveUnavailableError(
        "Representative curve (Bootstrap / Bootstrap2 / Comprobacion) belongs to F2-024 "
        "and is not executed by F2-023."
    )


def _extract_plate_stc_targets(
    placa: Placa | Mapping[str, Any],
) -> tuple[float, float, float, float, float]:
    """Return (Voc, Isc, Pmax, Vmax60, Imax) from a Placa contract or legacy mapping."""
    if isinstance(placa, Placa):
        vals = (
            float(placa.v_oc_v),
            float(placa.i_sc_a),
            float(placa.p_max_w),
            float(placa.v_mp_v),
            float(placa.i_mp_a),
        )
        names = ("v_oc_v", "i_sc_a", "p_max_w", "v_mp_v", "i_mp_a")
    elif isinstance(placa, Mapping):
        names = ("Voc", "Isc", "Pmax", "Vmax60", "Imax")
        missing = [key for key in names if key not in placa]
        if missing:
            raise CorrectionValidationError(
                f"Placa mapping missing required keys {missing} for Bootstrap/Comprobacion"
            )
        vals = (
            _require_finite_float(placa["Voc"], name="Placa['Voc']"),
            _require_finite_float(placa["Isc"], name="Placa['Isc']"),
            _require_finite_float(placa["Pmax"], name="Placa['Pmax']"),
            _require_finite_float(placa["Vmax60"], name="Placa['Vmax60']"),
            _require_finite_float(placa["Imax"], name="Placa['Imax']"),
        )
    else:
        raise CorrectionValidationError(
            f"placa must be a Placa or legacy Placa mapping, got {type(placa).__name__}"
        )

    for name, value in zip(names, vals, strict=True):
        if value <= 0.0:
            raise CorrectionValidationError(f"{name} must be > 0, got {value}")
    return vals


def _capture_rng_state(
    rng: np.random.RandomState,
    *,
    seed: int | None,
) -> BootstrapRNGState:
    raw_state = rng.get_state()
    if not isinstance(raw_state, tuple) or len(raw_state) != 5:
        raise CorrectionValidationError("Unexpected NumPy RandomState state tuple")
    key_arr = np.asarray(raw_state[1], dtype=np.uint32)
    return BootstrapRNGState(
        seed=seed,
        bit_generator=str(raw_state[0]),
        key=tuple(int(x) for x in key_arr.tolist()),
        pos=int(raw_state[2]),
        has_gauss=int(raw_state[3]),
        cached_gaussian=float(raw_state[4]),
    )


def _resolve_bootstrap_rng(
    *,
    seed: int | None,
    rng_state: BootstrapRNGState | tuple[Any, ...] | None,
) -> tuple[np.random.RandomState, BootstrapRNGState]:
    if rng_state is not None:
        rng = np.random.RandomState()
        if isinstance(rng_state, BootstrapRNGState):
            if rng_state.bit_generator != "MT19937" or len(rng_state.key) != 624:
                raise CorrectionValidationError(
                    "BootstrapRNGState must use bit_generator='MT19937' with a 624-word key"
                )
            try:
                rng.set_state(rng_state.to_numpy_state())
            except (TypeError, ValueError, IndexError) as error:
                raise CorrectionValidationError(f"Invalid BootstrapRNGState: {error}") from error
            return rng, _capture_rng_state(rng, seed=rng_state.seed)
        if not isinstance(rng_state, tuple) or len(rng_state) != 5:
            raise CorrectionValidationError(
                "rng_state must be a BootstrapRNGState or 5-element NumPy MT19937 state tuple"
            )
        try:
            bit_gen = str(rng_state[0])
            key_arr = np.asarray(rng_state[1], dtype=np.uint32)
            if bit_gen != "MT19937" or key_arr.ndim != 1 or key_arr.size != 624:
                raise CorrectionValidationError(
                    "rng_state must use 'MT19937' and a 1D 624-element uint32 key"
                )
            normalized = (
                bit_gen,
                key_arr,
                int(rng_state[2]),
                int(rng_state[3]),
                float(rng_state[4]),
            )
            rng.set_state(normalized)
        except (TypeError, ValueError, IndexError) as error:
            raise CorrectionValidationError(f"Invalid NumPy rng_state tuple: {error}") from error
        return rng, _capture_rng_state(rng, seed=None)

    if seed is None:
        # Preserve caller's current global MT19937 state without mutating global np.random.
        rng = np.random.RandomState()
        rng.set_state(np.random.get_state())
        return rng, _capture_rng_state(rng, seed=None)

    if isinstance(seed, bool) or not isinstance(seed, int):
        raise CorrectionValidationError(f"seed must be an int or None, got {type(seed).__name__}")
    if seed < 0 or seed > (2**32 - 1):
        raise CorrectionValidationError(f"seed must be in [0, 2**32 - 1], got {seed}")
    rng = np.random.RandomState(seed)
    return rng, _capture_rng_state(rng, seed=seed)


def _normalize_bootstrap_table(
    tabla: Mapping[str, Any],
) -> tuple[Float64Array, Float64Array, Float64Array, int, int]:
    """Unwrap legacy Tabla['Df1'..'DfN'] without mutating input and truncate to min length."""
    if not isinstance(tabla, Mapping):
        raise CorrectionValidationError(
            f"Tabla must be a mapping of Df1..DfN curves, got {type(tabla).__name__}"
        )
    df_keys = [key for key in tabla if isinstance(key, str) and key.startswith("Df")]
    num_dfs = len(df_keys)
    if num_dfs == 0:
        raise CorrectionValidationError("Tabla must contain at least one 'Df*' curve entry")

    unwrapped: list[tuple[Float64Array, Float64Array, Float64Array]] = []
    min_size: int | None = None
    for idx in range(1, num_dfs + 1):
        key = f"Df{idx}"
        if key not in tabla:
            raise CorrectionValidationError(
                f"Tabla is missing contiguous curve key {key!r} among {sorted(df_keys)}"
            )
        entry: Any = tabla[key]
        while isinstance(entry, list) and len(entry) == 1:
            entry = entry[0]
        if isinstance(entry, pd.DataFrame):
            volts, amps, watts = _extract_curve_arrays(
                entry, v_col="V3", i_col="I3", w_col="P3", min_len=LEGACY_BOOTSTRAP_MIN_CURVE_POINTS
            )
            assert watts is not None
        elif (
            isinstance(entry, Sequence) and not isinstance(entry, (str, bytes)) and len(entry) == 3
        ):
            volts = _require_1d_float_array(
                entry[0], name=f"{key}[0]", min_len=LEGACY_BOOTSTRAP_MIN_CURVE_POINTS
            )
            amps = _require_1d_float_array(
                entry[1], name=f"{key}[1]", min_len=LEGACY_BOOTSTRAP_MIN_CURVE_POINTS
            )
            watts = _require_1d_float_array(
                entry[2], name=f"{key}[2]", min_len=LEGACY_BOOTSTRAP_MIN_CURVE_POINTS
            )
            if not (volts.size == amps.size == watts.size):
                raise CorrectionValidationError(
                    f"{key} voltage, current, and power vectors must match length"
                )
        else:
            raise CorrectionValidationError(
                f"{key} must be a 3-tuple/sequence (V3, I3, P3) or DataFrame, "
                f"got {type(entry).__name__}"
            )
        min_size = volts.size if min_size is None else min(min_size, volts.size)
        unwrapped.append((volts, amps, watts))

    assert min_size is not None
    if min_size < LEGACY_BOOTSTRAP_MIN_CURVE_POINTS:
        raise CorrectionValidationError(
            f"Bootstrap requires truncated length >= {LEGACY_BOOTSTRAP_MIN_CURVE_POINTS}, "
            f"got {min_size}"
        )

    numv = np.zeros((min_size, num_dfs), dtype=np.float64)
    numi = np.zeros((min_size, num_dfs), dtype=np.float64)
    nump = np.zeros((min_size, num_dfs), dtype=np.float64)
    for col_idx, (volts, amps, watts) in enumerate(unwrapped):
        numv[:, col_idx] = volts[:min_size]
        numi[:, col_idx] = amps[:min_size]
        nump[:, col_idx] = watts[:min_size]

    return numv, numi, nump, min_size, num_dfs


def _run_bootstrap_core(
    *,
    tabla: Mapping[str, Any],
    placa: Placa | Mapping[str, Any],
    seed: int | None,
    rng_state: BootstrapRNGState | tuple[Any, ...] | None,
) -> BootstrapResult:
    voc_ficha, isc_ficha, pmax_ficha, _, _ = _extract_plate_stc_targets(placa)
    numv, numi, nump, size, num_dfs = _normalize_bootstrap_table(tabla)
    rng, initial_state = _resolve_bootstrap_rng(seed=seed, rng_state=rng_state)

    vpr: list[float] = []
    ipr: list[float] = []
    vs: list[float] = []
    is_list: list[float] = []
    ps: list[float] = []

    for i in range(size):
        muestras_v = rng.choice(
            numv[i, :],
            size=(LEGACY_BOOTSTRAP_SAMPLES, LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE),
            replace=True,
        )
        muestras_i = rng.choice(
            numi[i, :],
            size=(LEGACY_BOOTSTRAP_SAMPLES, LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE),
            replace=True,
        )
        muestras_p = rng.choice(
            nump[i, :],
            size=(LEGACY_BOOTSTRAP_SAMPLES, LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE),
            replace=True,
        )

        vpr.append(float(muestras_v.mean(axis=1).mean()))
        ipr.append(float(muestras_i.mean(axis=1).mean()))
        # Legacy (:8392, :8597) draws and averages muestras_p before overwriting P3 = V3 * I3;
        # consuming the power draw keeps the exact MT19937 stream position for subsequent steps.
        _ = muestras_p.mean(axis=1).mean()

        vs.append(
            float(trim_mean(muestras_v.std(axis=1, ddof=1), LEGACY_BOOTSTRAP_TRIM_PROPORTION))
        )
        is_list.append(
            float(trim_mean(muestras_i.std(axis=1, ddof=1), LEGACY_BOOTSTRAP_TRIM_PROPORTION))
        )
        ps.append(
            float(trim_mean(muestras_p.std(axis=1, ddof=1), LEGACY_BOOTSTRAP_TRIM_PROPORTION))
        )

    ending_state = _capture_rng_state(rng, seed=initial_state.seed)

    ivr_df = pd.DataFrame({"V3": vpr, "I3": ipr, "Vstd": vs, "Istd": is_list, "Pstd": ps})
    ivr_df["P3"] = ivr_df["V3"] * ivr_df["I3"]

    low_count = len(ivr_df) // 3
    if low_count < 2:
        raise CorrectionValidationError(
            f"Bootstrap IVR length {len(ivr_df)} too short for lower-third linear fit"
        )
    v_high = ivr_df["V3"].iloc[-LEGACY_BOOTSTRAP_EXTRAPOLATION_HIGH_POINTS:]
    i_high = ivr_df["I3"].iloc[-LEGACY_BOOTSTRAP_EXTRAPOLATION_HIGH_POINTS:]
    v_low = ivr_df["V3"].iloc[:low_count]
    i_low = ivr_df["I3"].iloc[:low_count]
    if float(np.ptp(v_high.to_numpy(dtype=np.float64))) == 0.0 or (
        float(np.ptp(v_low.to_numpy(dtype=np.float64))) == 0.0
    ):
        raise CorrectionCalculationError(
            "Zero voltage span encountered during Bootstrap endpoint fit"
        )
    try:
        recta = np.polyfit(v_high, i_high, deg=1)
        rectai = np.polyfit(v_low, i_low, deg=1)
    except (np.linalg.LinAlgError, ValueError) as error:
        raise CorrectionCalculationError(f"Bootstrap endpoint polyfit failed: {error}") from error

    if float(recta[0]) == 0.0 or float(rectai[0]) == 0.0:
        raise CorrectionCalculationError("Zero slope encountered during Bootstrap endpoint fit")

    voc_final = float(-recta[1] / recta[0])
    isc_final = float(rectai[1])

    i_lin = np.linspace(
        isc_final,
        float(ivr_df["I3"].iloc[0]),
        LEGACY_BOOTSTRAP_EXTRAPOLATION_LOW_POINTS,
        dtype=np.float64,
    )
    x_fit = np.abs((i_lin - float(rectai[1])) / float(rectai[0])).astype(np.float64, copy=False)
    p_fit = (x_fit * i_lin).astype(np.float64, copy=False)

    ivr_1_df = pd.DataFrame(
        {
            "V3": np.concatenate(
                [x_fit, ivr_df["V3"].iloc[1:].to_numpy(dtype=np.float64), np.array([voc_final])]
            ),
            "I3": np.concatenate(
                [i_lin, ivr_df["I3"].iloc[1:].to_numpy(dtype=np.float64), np.array([0.0])]
            ),
            "P3": np.concatenate(
                [p_fit, ivr_df["P3"].iloc[1:].to_numpy(dtype=np.float64), np.array([0.0])]
            ),
        }
    )

    id_max = int(ivr_1_df["P3"].idxmax())
    v_mpm = float(ivr_1_df["V3"].loc[id_max])
    i_mpm = float(ivr_1_df["I3"].loc[id_max])
    p_mpm = float(ivr_1_df["P3"].loc[id_max])

    evr = float(abs(float(ivr_1_df["V3"].max()) - voc_ficha) / voc_ficha * 100.0)
    eir = float(abs(float(ivr_1_df["I3"].max()) - isc_ficha) / isc_ficha * 100.0)
    epr = float(abs(float(ivr_1_df["P3"].max()) - pmax_ficha) / pmax_ficha * 100.0)

    return BootstrapResult(
        enabled=True,
        ivr_df=ivr_df,
        ivr_1_df=ivr_1_df,
        initial_rng_state=initial_state,
        ending_rng_state=ending_state,
        sample_count=LEGACY_BOOTSTRAP_SAMPLES,
        subsample_size=LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE,
        trim_proportion=LEGACY_BOOTSTRAP_TRIM_PROPORTION,
        curve_count=num_dfs,
        truncated_length=size,
        mpp_measured_v=v_mpm,
        mpp_measured_i=i_mpm,
        mpp_measured_p=p_mpm,
        error_porcentual_ivr=MappingProxyType({"Voc": evr, "Isc": eir, "Pmax": epr}),
    )


def _disabled_bootstrap_result() -> BootstrapResult:
    return BootstrapResult(
        enabled=False,
        ivr_df=pd.DataFrame(),
        ivr_1_df=pd.DataFrame(),
        initial_rng_state=None,
        ending_rng_state=None,
        sample_count=LEGACY_BOOTSTRAP_SAMPLES,
        subsample_size=LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE,
        trim_proportion=LEGACY_BOOTSTRAP_TRIM_PROPORTION,
        curve_count=0,
        truncated_length=0,
        mpp_measured_v=None,
        mpp_measured_i=None,
        mpp_measured_p=None,
        error_porcentual_ivr=MappingProxyType({}),
    )


def Bootstrap(
    Tabla: Mapping[str, Any],
    Placa_in: Placa | Mapping[str, Any],
    rs: RepresentativeCurveSwitchInput = REPRESENTATIVE_CURVE_ENABLED_CODE,
    *,
    seed: int | None = LEGACY_BOOTSTRAP_DEFAULT_SEED,
    rng_state: BootstrapRNGState | tuple[Any, ...] | None = None,
) -> BootstrapResult:
    """Compute legacy 3,000 x 12 trimmed-mean bootstrap matching Bootstrap (:8358-8563)."""
    enabled, _, _ = resolve_representative_curve_switch(rs)
    if not enabled:
        return _disabled_bootstrap_result()
    return _run_bootstrap_core(tabla=Tabla, placa=Placa_in, seed=seed, rng_state=rng_state)


def Bootstrap2(
    Tabla: Mapping[str, Any],
    Placa_in: Placa | Mapping[str, Any],
    *,
    seed: int | None = LEGACY_BOOTSTRAP_DEFAULT_SEED,
    rng_state: BootstrapRNGState | tuple[Any, ...] | None = None,
) -> BootstrapResult:
    """Compute legacy 3,000 x 12 trimmed-mean bootstrap matching Bootstrap2 (:8565-8761)."""
    return _run_bootstrap_core(tabla=Tabla, placa=Placa_in, seed=seed, rng_state=rng_state)


def Comprobacion(
    IVR: pd.DataFrame | BootstrapResult,
    Placa_in: Placa | Mapping[str, Any],
) -> pd.DataFrame:
    """Evaluate legacy +-3% tolerance band and fixed n=30, df=29 interval (:8764-8850)."""
    ivr_df = IVR.ivr_df if isinstance(IVR, BootstrapResult) else IVR
    if not isinstance(ivr_df, pd.DataFrame):
        raise CorrectionValidationError(
            f"IVR must be a pandas DataFrame or BootstrapResult, got {type(IVR).__name__}"
        )
    missing_cols = [col for col in BOOTSTRAP_IVR_COLUMNS if col not in ivr_df.columns]
    if missing_cols:
        raise CorrectionValidationError(
            f"IVR DataFrame missing required columns {missing_cols}; found {list(ivr_df.columns)}"
        )
    if ivr_df.empty:
        raise CorrectionValidationError("IVR DataFrame cannot be empty for Comprobacion")
    for col in BOOTSTRAP_IVR_COLUMNS:
        _ = _require_1d_float_array(ivr_df[col].to_numpy(), name=f"IVR[{col!r}]", min_len=1)

    voc_ficha, isc_ficha, pmax_ficha, vmax_ficha, imax_ficha = _extract_plate_stc_targets(Placa_in)

    iv = ivr_df["V3"].idxmax()
    ii = ivr_df["I3"].idxmax()
    ip = ivr_df["P3"].idxmax()

    prv_std = float(ivr_df["Vstd"].loc[iv])
    pri_std = float(ivr_df["Istd"].loc[ii])
    prp_std = float(ivr_df["Pstd"].loc[ip])
    prvmax = float(ivr_df["Vstd"].loc[ip])
    primax = float(ivr_df["Istd"].loc[ip])

    tol = LEGACY_COMPROBACION_TOLERANCE_RATIO
    parametros: dict[str, tuple[float, float, float, float, float]] = {
        "Voc": (
            float(ivr_df["V3"].max()),
            voc_ficha,
            voc_ficha - (voc_ficha * tol),
            voc_ficha + (voc_ficha * tol),
            prv_std,
        ),
        "Isc": (
            float(ivr_df["I3"].max()),
            isc_ficha,
            isc_ficha - (isc_ficha * tol),
            isc_ficha + (isc_ficha * tol),
            pri_std,
        ),
        "Pmax": (
            float(ivr_df["P3"].max()),
            pmax_ficha,
            pmax_ficha - (pmax_ficha * tol),
            pmax_ficha + (pmax_ficha * tol),
            prp_std,
        ),
        "Vmax": (
            float(ivr_df["V3"].loc[ip]),
            vmax_ficha,
            vmax_ficha - (vmax_ficha * tol),
            vmax_ficha + (vmax_ficha * tol),
            prvmax,
        ),
        "Imax": (
            float(ivr_df["I3"].loc[ip]),
            imax_ficha,
            imax_ficha - (imax_ficha * tol),
            imax_ficha + (imax_ficha * tol),
            primax,
        ),
    }

    t_crit = float(stats.t.ppf(LEGACY_COMPROBACION_CONFIDENCE_QUANTILE, LEGACY_COMPROBACION_DF))
    sqrt_n = float(np.sqrt(LEGACY_COMPROBACION_N))

    param_list: list[str] = []
    mediciones_list: list[float] = []
    ficha_list: list[float] = []
    ficha_min_list: list[float] = []
    ficha_max_list: list[float] = []
    dentro_rango_list: list[str] = []
    ic_min_list: list[float] = []
    ic_max_list: list[float] = []

    for param, (mediciones, ficha, ficha_min, ficha_max, desv_std) in parametros.items():
        dentro_del_rango = ficha_min <= mediciones <= ficha_max
        ic_min = mediciones - t_crit * (desv_std / sqrt_n)
        ic_max = mediciones + t_crit * (desv_std / sqrt_n)

        param_list.append(param)
        mediciones_list.append(mediciones)
        ficha_list.append(ficha)
        ficha_min_list.append(ficha_min)
        ficha_max_list.append(ficha_max)
        dentro_rango_list.append("Sí" if dentro_del_rango else "No")
        ic_min_list.append(ic_min)
        ic_max_list.append(ic_max)

    df_resultados = pd.DataFrame(
        {
            "Parámetro": param_list,
            "Medido": mediciones_list,
            "STC Centro": ficha_list,
            "STC -3%": ficha_min_list,
            "STC +3%": ficha_max_list,
            "¿Dentro del Rango?": dentro_rango_list,
            "IC 95% Min": ic_min_list,
            "IC 95% Max": ic_max_list,
        }
    )
    df_resultados["Resultado"] = df_resultados.apply(
        lambda row: f"{row['Medido']:.3f} ± {(row['IC 95% Max'] - row['Medido']):.3f}",
        axis=1,
    )
    return df_resultados


def run_bootstrap(
    result: CorrectionResult,
    *,
    switch: RepresentativeCurveSwitchInput | None = None,
    seed: int | None = LEGACY_BOOTSTRAP_DEFAULT_SEED,
    measured_rng_state: BootstrapRNGState | tuple[Any, ...] | None = None,
    simulated_rng_state: BootstrapRNGState | tuple[Any, ...] | None = None,
) -> RepresentativeBootstrapResult:
    """Execute F2-024 Bootstrap / Bootstrap2 and Comprobacion from a CorrectionResult."""
    if not isinstance(result, CorrectionResult):
        raise CorrectionValidationError(
            f"result must be a CorrectionResult, got {type(result).__name__}"
        )
    if switch is None:
        state = result.representative_curve
    else:
        enabled, legacy_value, label = resolve_representative_curve_switch(switch)
        state = _build_representative_state(
            enabled=enabled,
            legacy_value=legacy_value,
            label=label,
            analysis_action=result.analysis_action,
            measured_results=result.measured_results,
            simulated_results=result.simulated_results,
        )

    if not state.enabled:
        return RepresentativeBootstrapResult(
            enabled=False,
            analysis_action=state.analysis_action,
            active_origins=state.active_origins,
            measured=None,
            simulated=None,
            measured_comprobacion_df=pd.DataFrame(),
            simulated_comprobacion_df=pd.DataFrame(),
        )

    tabla_corregidos, tabla_simuladas = state.to_legacy_tables()
    measured_res: BootstrapResult | None = None
    simulated_res: BootstrapResult | None = None
    measured_comp = pd.DataFrame()
    simulated_comp = pd.DataFrame()

    if "measured" in state.active_origins:
        measured_res = Bootstrap(
            tabla_corregidos,
            result.placa,
            REPRESENTATIVE_CURVE_ENABLED_CODE,
            seed=seed,
            rng_state=measured_rng_state,
        )
        measured_comp = Comprobacion(measured_res.ivr_df, result.placa)

    if "simulated" in state.active_origins:
        # Legacy Simu_Med (GIU_Final_Presetacion.py:4104-4105) continues MT19937 into Bootstrap2.
        effective_simulated_rng_state = (
            simulated_rng_state
            if simulated_rng_state is not None
            else (measured_res.ending_rng_state if measured_res is not None else None)
        )
        simulated_res = Bootstrap2(
            tabla_simuladas,
            result.placa,
            seed=seed,
            rng_state=effective_simulated_rng_state,
        )
        simulated_comp = Comprobacion(simulated_res.ivr_df, result.placa)

    return RepresentativeBootstrapResult(
        enabled=True,
        analysis_action=state.analysis_action,
        active_origins=state.active_origins,
        measured=measured_res,
        simulated=simulated_res,
        measured_comprobacion_df=measured_comp,
        simulated_comprobacion_df=simulated_comp,
    )


def run_correction(
    *,
    chain: CorrectionChainResult | None = None,
    placa: Placa | None = None,
    measurement_book: LoadedMeasurementBook | None = None,
    method: CorrectionMethod = "M2",
    measurement_mode: MeasurementMode = "Completos",
    analysis_action: AnalysisAction = "Medidos",
    representative_curve: RepresentativeCurveSwitchInput = REPRESENTATIVE_CURVE_DISABLED_CODE,
    validate_identity: bool = True,
    plate_identity: str | None = None,
    require_explicit_identity: bool = False,
    user_confirmation: str | None = None,
    reference_irradiance_w_m2: float | None = None,
    reference_temperature_c: float | None = None,
) -> CorrectionResult:
    """Execute S7 M2/M2N correction across a CorrectionChainResult or LoadedMeasurementBook."""
    checked_method = _validate_method(method)
    checked_mode = _validate_measurement_mode(measurement_mode)
    checked_action = _validate_analysis_action(analysis_action)
    rep_enabled, rep_codes, rep_label = resolve_representative_curve_switch(representative_curve)

    if chain is not None:
        if not isinstance(chain, CorrectionChainResult):
            raise CorrectionValidationError(
                f"chain must be a CorrectionChainResult, got {type(chain).__name__}"
            )
        resolved_chain = chain
    else:
        if placa is None or measurement_book is None:
            raise CorrectionValidationError(
                "Provide either chain or both placa and measurement_book"
            )
        checked_placa = _validate_placa(placa)
        try:
            resolved_chain = prepare_correction_chain(
                checked_placa,
                measurement_book=measurement_book,
                validate_identity=validate_identity,
                plate_identity=plate_identity,
                require_explicit_identity=require_explicit_identity,
                user_confirmation=user_confirmation,
            )
        except IVValidationError as error:
            raise CorrectionValidationError(str(error)) from error
        except IVCalculationError as error:
            raise CorrectionCalculationError(str(error)) from error

    if not resolved_chain.items:
        raise CorrectionValidationError("CorrectionChainResult must contain at least one item")

    active_placa = resolved_chain.placa
    if (reference_irradiance_w_m2 is None) != (reference_temperature_c is None):
        raise CorrectionValidationError(
            "reference_irradiance_w_m2 and reference_temperature_c must be provided together"
        )
    reference_curve: SimulatedIVCurve | None = None
    if reference_irradiance_w_m2 is not None and reference_temperature_c is not None:
        reference_curve = _compute_reference_curve(
            active_placa,
            irradiance_w_m2=reference_irradiance_w_m2,
            temperature_c=reference_temperature_c,
        )

    need_measured = checked_action in ("Medidos", "Simu_Med")
    need_simulated = checked_action in ("Simulados", "Simu_Med")

    m2n_measured_ctx = (
        _fit_m2n_plate_context(active_placa, "measured")
        if (checked_method == "M2N" and need_measured)
        else None
    )
    m2n_simulated_ctx = (
        _fit_m2n_plate_context(active_placa, "simulated")
        if (checked_method == "M2N" and need_simulated)
        else None
    )

    measured_results: list[CorrectedCurveData] = []
    simulated_results: list[CorrectedCurveData] = []

    for idx, link in enumerate(resolved_chain.items):
        curve_key = f"Df{idx + 1}"
        if need_measured:
            m_volts, m_amps, m_watts = _extract_curve_arrays(
                link.measured_curve,
                v_col="Volts",
                i_col="Amps",
                w_col="Watts",
                min_len=4,
            )
            assert m_watts is not None
            measured_results.append(
                _correct_curve_with_context(
                    active_placa,
                    volts=m_volts,
                    amps=m_amps,
                    watts=m_watts,
                    irradiance_w_m2=link.irradiance_w_m2,
                    effective_temperature_c=link.effective_correction_temperature_c,
                    reported_temperature_c=link.reported_temperature_c,
                    voc_measured_v=link.voc_measured_v,
                    method=checked_method,
                    origin="measured",
                    curve_key=curve_key,
                    curve_id=link.measured_curve.curve_id,
                    m2n_context=m2n_measured_ctx,
                )
            )
        if need_simulated:
            s_volts = _require_1d_float_array(
                link.simulated_curve.voltage_v, name="simulated_voltage", min_len=4
            )
            s_amps = _require_1d_float_array(
                link.simulated_curve.current_a, name="simulated_current", min_len=4
            )
            s_watts = _require_1d_float_array(
                link.simulated_curve.power_w, name="simulated_power", min_len=4
            )
            simulated_results.append(
                _correct_curve_with_context(
                    active_placa,
                    volts=s_volts,
                    amps=s_amps,
                    watts=s_watts,
                    irradiance_w_m2=link.irradiance_w_m2,
                    effective_temperature_c=link.effective_correction_temperature_c,
                    reported_temperature_c=link.reported_temperature_c,
                    voc_measured_v=link.voc_measured_v,
                    method=checked_method,
                    origin="simulated",
                    curve_key=curve_key,
                    curve_id=link.measured_curve.curve_id,
                    m2n_context=m2n_simulated_ctx,
                )
            )

    if checked_action == "Medidos":
        tabla_df, tabla_m_df, tabla_s_df = _build_single_origin_tables(
            placa=active_placa,
            results=measured_results,
            action="Medidos",
            measurement_mode=checked_mode,
        )
        selector_visible = False
    elif checked_action == "Simulados":
        tabla_df, tabla_m_df, tabla_s_df = _build_single_origin_tables(
            placa=active_placa,
            results=simulated_results,
            action="Simulados",
            measurement_mode=checked_mode,
        )
        selector_visible = False
    else:
        tabla_df, tabla_m_df, tabla_s_df = _build_simu_med_tables(
            placa=active_placa,
            measured_results=measured_results,
            simulated_results=simulated_results,
            measurement_mode=checked_mode,
        )
        selector_visible = True

    rep_state = _build_representative_state(
        enabled=rep_enabled,
        legacy_value=rep_codes,
        label=rep_label,
        analysis_action=checked_action,
        measured_results=measured_results,
        simulated_results=simulated_results,
    )

    return CorrectionResult(
        placa=active_placa,
        method=checked_method,
        measurement_mode=checked_mode,
        analysis_action=checked_action,
        items=resolved_chain.items,
        measured_results=tuple(measured_results),
        simulated_results=tuple(simulated_results),
        reference_curve=reference_curve,
        tabla_df=tabla_df,
        tabla_m_df=tabla_m_df,
        tabla_s_df=tabla_s_df,
        table_selector_visible=selector_visible,
        representative_curve=rep_state,
        measurement_book_sha256=resolved_chain.measurement_book_sha256,
    )


__all__ = [
    "ANALYSIS_ACTIONS",
    "BOOTSTRAP_IVR_1_COLUMNS",
    "BOOTSTRAP_IVR_COLUMNS",
    "COMPROBACION_COLUMNS",
    "COMPROBACION_PARAMETERS",
    "CORRECTION_METHODS",
    "CURVE_ORIGINS",
    "AnalysisAction",
    "Bootstrap",
    "Bootstrap2",
    "BootstrapRNGState",
    "BootstrapResult",
    "Comprobacion",
    "CorrectedCurveData",
    "CorrectionCalculationError",
    "CorrectionError",
    "CorrectionMethod",
    "CorrectionResult",
    "CorrectionValidationError",
    "CurveOrigin",
    "ExtrapolatedCurve",
    "Float64Array",
    "KStrategy",
    "LEGACY_BOOTSTRAP_DEFAULT_SEED",
    "LEGACY_BOOTSTRAP_EXTRAPOLATION_HIGH_POINTS",
    "LEGACY_BOOTSTRAP_EXTRAPOLATION_LOW_POINTS",
    "LEGACY_BOOTSTRAP_MIN_CURVE_POINTS",
    "LEGACY_BOOTSTRAP_SAMPLES",
    "LEGACY_BOOTSTRAP_SUBSAMPLE_SIZE",
    "LEGACY_BOOTSTRAP_TRIM_PROPORTION",
    "LEGACY_COMPROBACION_CONFIDENCE_QUANTILE",
    "LEGACY_COMPROBACION_DF",
    "LEGACY_COMPROBACION_N",
    "LEGACY_COMPROBACION_TOLERANCE_RATIO",
    "LEGACY_EXTRAPOLATION_HIGH_POINTS",
    "LEGACY_EXTRAPOLATION_LOW_POINTS",
    "LEGACY_KS_SHAPE_WARNING_THRESHOLD",
    "LEGACY_K_CLAMP_MAX",
    "LEGACY_K_CLAMP_MIN",
    "LEGACY_K_SWEEP_MAX",
    "LEGACY_K_SWEEP_MIN",
    "LEGACY_K_SWEEP_STEP",
    "LEGACY_M2N_MEASURED_IRRADIANCE_GRID_W_M2",
    "LEGACY_M2N_SIMULATED_IRRADIANCE_GRID_W_M2",
    "LEGACY_M2_KELVIN_OFFSET_C",
    "LEGACY_MINIMOS_SLOPE_THRESHOLD",
    "LEGACY_MINIMOS_VOC_TARGET_V",
    "LEGACY_REFERENCE_CURVE_POINTS",
    "LEGACY_TEMP_COEFF_TEMPERATURES_C",
    "M2NPlateContext",
    "MEASUREMENT_MODES",
    "MEDIDOS_TABLE_COLUMNS",
    "MeasurementMode",
    "ORIGIN_CORRECTION_SPECS",
    "OriginCorrectionSpec",
    "REPRESENTATIVE_CURVE_BETTER_RECOMMENDED",
    "REPRESENTATIVE_CURVE_DISABLED_CODE",
    "REPRESENTATIVE_CURVE_ENABLED_CODE",
    "REPRESENTATIVE_CURVE_IDEAL_RECOMMENDED",
    "REPRESENTATIVE_CURVE_MIN_RECOMMENDED",
    "RepresentativeBootstrapResult",
    "RepresentativeCurveState",
    "RepresentativeCurveStatus",
    "RepresentativeCurveSwitchInput",
    "RepresentativeCurveUnavailableError",
    "Rs_e",
    "SIMULADOS_TABLE_COLUMNS",
    "SIMU_MED_COMPARISON_TABLE_COLUMNS",
    "SIMU_MED_MEASURED_TABLE_COLUMNS",
    "SIMU_MED_SIMULATED_TABLE_COLUMNS",
    "SUMMARY_AVERAGE_COLUMNS",
    "SUMMARY_SIMU_MED_MEASURED_LABELS",
    "SUMMARY_SIMU_MED_PARAM_LABELS",
    "SUMMARY_SIMU_MED_SIMULATED_LABELS",
    "SUMMARY_SINGLE_PARAM_LABELS",
    "TABLE_SELECTIONS",
    "TableSelection",
    "TableSelectionResult",
    "Temperature_coeffs",
    "compute_representative_curve",
    "correct_curve",
    "find_k_sweep",
    "linear_fit",
    "minimos",
    "minimos_s",
    "resolve_representative_curve_switch",
    "run_bootstrap",
    "run_correction",
    "select_correction_table",
]
