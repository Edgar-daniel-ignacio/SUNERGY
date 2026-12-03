"""S3 legacy thermal kernels and table-driven model dispatch.

Anchored to legacy/Input_File_DIV_Mac_Informe.py:723-825 (Feinman_options, NOCT_In,
Sandia_options, Temperature_sandia, Temperature_feinman, Temperature_NOCT).
No acquisition, Pydantic, HTTP, Dash, or Plotly dependencies. Returns immutable
point results or a new DataFrame without mutating caller inputs.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import exp, isfinite
from types import MappingProxyType
from typing import Any, ClassVar, Final, Literal

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib

type ThermalModelKey = Literal["faiman", "sandia", "noct"]
type ThermalProfileId = Literal["legacy-faiman-v1", "legacy-sandia-v1", "legacy-noct-v1"]
type ThermalOutputColumn = Literal["TFeinman", "Tsandia", "NOCT"]

THERMAL_REQUIRED_COLUMNS: Final[tuple[str, ...]] = ("Poa_global", "temp_air", "wind_speed")
THERMAL_OUTPUT_COLUMNS: Final[tuple[ThermalOutputColumn, ...]] = ("TFeinman", "Tsandia", "NOCT")

NOCT_REFERENCE_AMBIENT_C: Final[float] = 20.0
NOCT_REFERENCE_IRRADIANCE_W_M2: Final[float] = 800.0
SANDIA_REFERENCE_IRRADIANCE_W_M2: Final[float] = 1000.0

LEGACY_THERMAL_CHECKLIST_CODES: Final[Mapping[int, ThermalModelKey]] = MappingProxyType(
    {
        1: "faiman",
        2: "sandia",
        3: "noct",
    }
)


class ThermalValidationError(ValueError):
    """Raised when thermal inputs, selectors, parameters, or outputs are invalid."""


def _require_finite_real(value: object, *, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ThermalValidationError(f"{name} must be a real number, got {type(value).__name__}")
    numeric = float(value)
    if not isfinite(numeric):
        raise ThermalValidationError(f"{name} must be finite, got {value!r}")
    return numeric


@dataclass(frozen=True)
class SandiaMountingSpec:
    """Legacy Sandia UI mounting entry (Input_File_DIV_Mac_Informe.py:762-800)."""

    selector: Literal[1, 2, 3, 4]
    label: str
    a: float
    b: float
    delta_t_c: float


# Only selectors 1..4 are exposed by Sandia_options (:769-775) and carry deltaT entries (:787).
# Legacy a/b arrays hold 6 entries; selectors 5/6 lack deltaT and fail explicitly here.
SANDIA_MOUNTING_TABLE: Final[Mapping[int, SandiaMountingSpec]] = MappingProxyType(
    {
        1: SandiaMountingSpec(1, "glass/glass open-rack", -3.47, -0.0594, 3.0),
        2: SandiaMountingSpec(2, "glass/glass close-roof", -2.98, -0.0471, 1.0),
        3: SandiaMountingSpec(3, "glass/polymer open/rack", -3.56, -0.0750, 3.0),
        4: SandiaMountingSpec(4, "glass/polymer insulated back", -2.81, -0.0455, 0.0),
    }
)


@dataclass(frozen=True)
class ThermalPoint:
    record_id: str
    poa_global_w_m2: float
    ambient_temperature_c: float
    wind_speed_m_s: float

    def __post_init__(self) -> None:
        if not isinstance(self.record_id, str) or not self.record_id.strip():
            raise ThermalValidationError("Thermal record identity is required")
        poa = _require_finite_real(self.poa_global_w_m2, name="poa_global_w_m2")
        ambient = _require_finite_real(self.ambient_temperature_c, name="ambient_temperature_c")
        wind = _require_finite_real(self.wind_speed_m_s, name="wind_speed_m_s")
        if poa < 0 or wind < 0 or ambient <= -273.15:
            raise ThermalValidationError(
                "Nonnegative irradiance/wind and physical ambient temperature required"
            )


@dataclass(frozen=True)
class FaimanParameters:
    profile_id: ClassVar[Literal["legacy-faiman-v1"]] = "legacy-faiman-v1"
    model_key: ClassVar[Literal["faiman"]] = "faiman"
    u0_w_m2_k: float
    u1_w_m2_k_per_m_s: float

    def __post_init__(self) -> None:
        u0 = _require_finite_real(self.u0_w_m2_k, name="u0_w_m2_k")
        u1 = _require_finite_real(self.u1_w_m2_k_per_m_s, name="u1_w_m2_k_per_m_s")
        if u0 <= 0 or u1 <= 0:
            raise ThermalValidationError(
                "Positive finite heat-loss coefficients required by supported profile"
            )


@dataclass(frozen=True)
class SandiaParameters:
    profile_id: ClassVar[Literal["legacy-sandia-v1"]] = "legacy-sandia-v1"
    model_key: ClassVar[Literal["sandia"]] = "sandia"
    mounting_selector: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.mounting_selector, bool)
            or not isinstance(self.mounting_selector, int)
            or self.mounting_selector not in SANDIA_MOUNTING_TABLE
        ):
            raise ThermalValidationError(
                "Sandia mounting_selector must be an integer in {1, 2, 3, 4}"
            )

    @property
    def mounting_spec(self) -> SandiaMountingSpec:
        return SANDIA_MOUNTING_TABLE[self.mounting_selector]


@dataclass(frozen=True)
class NoctParameters:
    profile_id: ClassVar[Literal["legacy-noct-v1"]] = "legacy-noct-v1"
    model_key: ClassVar[Literal["noct"]] = "noct"
    nominal_operating_temperature_c: float

    def __post_init__(self) -> None:
        tnmot = _require_finite_real(
            self.nominal_operating_temperature_c,
            name="nominal_operating_temperature_c",
        )
        if tnmot <= NOCT_REFERENCE_AMBIENT_C:
            raise ThermalValidationError(
                "Supported NOCT profile requires nominal temperature above 20 degC"
            )


type ThermalParameters = FaimanParameters | SandiaParameters | NoctParameters
type Float64Array = np.ndarray[Any, np.dtype[np.float64]]


@dataclass(frozen=True)
class ThermalResult:
    profile_id: ThermalProfileId
    legacy_output_column: ThermalOutputColumn
    identifiers: tuple[str, ...]
    temperature_c: tuple[float, ...]


@dataclass(frozen=True)
class ThermalModelSpec[ParamT: ThermalParameters]:
    """Table entry binding a thermal model key, profile, output column, and kernels."""

    model_key: ThermalModelKey
    profile_id: ThermalProfileId
    output_column: ThermalOutputColumn
    parameter_type: type[ParamT]
    evaluate_points: Callable[[tuple[ThermalPoint, ...], ParamT], tuple[float, ...]]
    evaluate_series: Callable[
        [Float64Array, Float64Array, Float64Array, ParamT],
        Float64Array,
    ]


def _evaluate_faiman_points(
    points: tuple[ThermalPoint, ...],
    parameters: FaimanParameters,
) -> tuple[float, ...]:
    values: list[float] = []
    for point in points:
        loss_factor = parameters.u0_w_m2_k + parameters.u1_w_m2_k_per_m_s * point.wind_speed_m_s
        if not isfinite(loss_factor) or loss_factor <= 0:
            raise ThermalValidationError("Positive finite combined heat-loss factor required")
        values.append(point.ambient_temperature_c + point.poa_global_w_m2 / loss_factor)
    return tuple(values)


def _evaluate_faiman_series(
    poa_global: Float64Array,
    temp_air: Float64Array,
    wind_speed: Float64Array,
    parameters: FaimanParameters,
) -> Float64Array:
    with np.errstate(over="ignore", invalid="ignore"):
        loss_factor = parameters.u0_w_m2_k + parameters.u1_w_m2_k_per_m_s * wind_speed
    if not np.isfinite(loss_factor).all() or (loss_factor <= 0.0).any():
        raise ThermalValidationError("Positive finite combined heat-loss factor required")
    result = pvlib.temperature.faiman(
        poa_global=poa_global,
        temp_air=temp_air,
        wind_speed=wind_speed,
        u0=parameters.u0_w_m2_k,
        u1=parameters.u1_w_m2_k_per_m_s,
    )
    return np.asarray(result, dtype=np.float64)


def _evaluate_sandia_points(
    points: tuple[ThermalPoint, ...],
    parameters: SandiaParameters,
) -> tuple[float, ...]:
    spec = parameters.mounting_spec
    values: list[float] = []
    for point in points:
        module_temp = (
            point.poa_global_w_m2 * exp(spec.a + spec.b * point.wind_speed_m_s)
            + point.ambient_temperature_c
        )
        cell_temp = float(
            pvlib.temperature.sapm_cell_from_module(
                module_temp,
                point.poa_global_w_m2,
                spec.delta_t_c,
                irrad_ref=SANDIA_REFERENCE_IRRADIANCE_W_M2,
            )
        )
        values.append(cell_temp)
    return tuple(values)


def _evaluate_sandia_series(
    poa_global: Float64Array,
    temp_air: Float64Array,
    wind_speed: Float64Array,
    parameters: SandiaParameters,
) -> Float64Array:
    spec = parameters.mounting_spec
    with np.errstate(over="ignore", invalid="ignore"):
        module_temp = poa_global * np.exp(spec.a + spec.b * wind_speed) + temp_air
        cell_temp = pvlib.temperature.sapm_cell_from_module(
            module_temp,
            poa_global,
            spec.delta_t_c,
            irrad_ref=SANDIA_REFERENCE_IRRADIANCE_W_M2,
        )
    return np.asarray(cell_temp, dtype=np.float64)


def _evaluate_noct_points(
    points: tuple[ThermalPoint, ...],
    parameters: NoctParameters,
) -> tuple[float, ...]:
    scale = (
        parameters.nominal_operating_temperature_c - NOCT_REFERENCE_AMBIENT_C
    ) / NOCT_REFERENCE_IRRADIANCE_W_M2
    return tuple(point.ambient_temperature_c + scale * point.poa_global_w_m2 for point in points)


def _evaluate_noct_series(
    poa_global: Float64Array,
    temp_air: Float64Array,
    wind_speed: Float64Array,
    parameters: NoctParameters,
) -> Float64Array:
    del wind_speed  # Required at input boundary to match legacy, unused by NOCT equation.
    scale = (
        parameters.nominal_operating_temperature_c - NOCT_REFERENCE_AMBIENT_C
    ) / NOCT_REFERENCE_IRRADIANCE_W_M2
    with np.errstate(over="ignore", invalid="ignore"):
        result = temp_air + scale * poa_global
    return np.asarray(result, dtype=np.float64)


THERMAL_MODELS: Final[Mapping[ThermalModelKey, ThermalModelSpec[Any]]] = MappingProxyType(
    {
        "faiman": ThermalModelSpec(
            model_key="faiman",
            profile_id="legacy-faiman-v1",
            output_column="TFeinman",
            parameter_type=FaimanParameters,
            evaluate_points=_evaluate_faiman_points,
            evaluate_series=_evaluate_faiman_series,
        ),
        "sandia": ThermalModelSpec(
            model_key="sandia",
            profile_id="legacy-sandia-v1",
            output_column="Tsandia",
            parameter_type=SandiaParameters,
            evaluate_points=_evaluate_sandia_points,
            evaluate_series=_evaluate_sandia_series,
        ),
        "noct": ThermalModelSpec(
            model_key="noct",
            profile_id="legacy-noct-v1",
            output_column="NOCT",
            parameter_type=NoctParameters,
            evaluate_points=_evaluate_noct_points,
            evaluate_series=_evaluate_noct_series,
        ),
    }
)

THERMAL_MODELS_BY_PROFILE: Final[Mapping[ThermalProfileId, ThermalModelSpec[Any]]] = (
    MappingProxyType({spec.profile_id: spec for spec in THERMAL_MODELS.values()})
)

THERMAL_MODELS_BY_PARAMETER_TYPE: Final[Mapping[type[ThermalParameters], ThermalModelSpec[Any]]] = (
    MappingProxyType({spec.parameter_type: spec for spec in THERMAL_MODELS.values()})
)


def resolve_thermal_model(
    selector: ThermalModelKey | ThermalProfileId | int,
) -> ThermalModelSpec[Any]:
    """Look up a thermal model spec by key, profile_id, or legacy checklist code (1..3)."""
    if isinstance(selector, bool):
        raise ThermalValidationError(f"Unknown thermal model selector: {selector!r}")
    if isinstance(selector, int):
        model_key = LEGACY_THERMAL_CHECKLIST_CODES.get(selector)
        if model_key is None:
            raise ThermalValidationError(f"Unknown legacy thermal checklist code: {selector!r}")
        return THERMAL_MODELS[model_key]
    if isinstance(selector, str):
        if selector in THERMAL_MODELS:
            return THERMAL_MODELS[selector]  # type: ignore[index]
        if selector in THERMAL_MODELS_BY_PROFILE:
            return THERMAL_MODELS_BY_PROFILE[selector]  # type: ignore[index]
    raise ThermalValidationError(f"Unknown thermal model selector: {selector!r}")


def _validate_physical_temperatures(values: tuple[float, ...] | Float64Array) -> None:
    if isinstance(values, np.ndarray):
        if not np.isfinite(values).all() or (values <= -273.15).any():
            raise ThermalValidationError(
                "Thermal result is outside finite physical temperature domain"
            )
        return
    for temperature in values:
        if not isfinite(temperature) or temperature <= -273.15:
            raise ThermalValidationError(
                "Thermal result is outside finite physical temperature domain"
            )


def calculate_thermal(
    points: tuple[ThermalPoint, ...],
    parameters: ThermalParameters,
) -> ThermalResult:
    """Evaluate every point in caller order using the table-selected thermal equation.

    `legacy-faiman-v1` (`TFeinman`): T = Ta + E / (U0 + U1 * wind).
    `legacy-sandia-v1` (`Tsandia`): Tm = E * exp(a + b * wind) + Ta; Tc = Tm + (E / 1000) * dT.
    `legacy-noct-v1` (`NOCT`): T = Ta + ((TNMOT - 20) / 800) * E (wind validated, unused).
    """
    if not points or len({point.record_id for point in points}) != len(points):
        raise ThermalValidationError("Nonempty thermal points with unique identifiers required")
    spec = THERMAL_MODELS_BY_PARAMETER_TYPE.get(type(parameters))
    if spec is None:
        raise ThermalValidationError("Unknown thermal compatibility profile")
    temperatures = spec.evaluate_points(points, parameters)
    _validate_physical_temperatures(temperatures)
    return ThermalResult(
        spec.profile_id,
        spec.output_column,
        tuple(point.record_id for point in points),
        temperatures,
    )


def _validate_thermal_frame(
    frame: pd.DataFrame,
) -> dict[str, Float64Array]:
    if not isinstance(frame, pd.DataFrame):
        raise ThermalValidationError(
            f"Thermal input must be a pandas DataFrame, got {type(frame).__name__}"
        )
    if frame.empty:
        raise ThermalValidationError("Thermal input DataFrame cannot be empty")
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.name != "Time":
        raise ThermalValidationError(
            "Thermal input DataFrame must have a DatetimeIndex named 'Time'"
        )
    if frame.index.tz is None:
        raise ThermalValidationError("Thermal input DataFrame 'Time' index must be timezone-aware")
    if frame.index.hasnans:
        raise ThermalValidationError(
            "Thermal input DataFrame 'Time' index cannot contain missing timestamps"
        )
    if not frame.index.is_unique:
        raise ThermalValidationError(
            "Thermal input DataFrame 'Time' index timestamps must be unique"
        )
    if frame.columns.has_duplicates:
        duplicates = sorted({str(col) for col in frame.columns[frame.columns.duplicated()]})
        raise ThermalValidationError("Duplicate thermal input columns: " + ", ".join(duplicates))

    missing = [col for col in THERMAL_REQUIRED_COLUMNS if col not in frame.columns]
    if missing:
        raise ThermalValidationError("Missing required thermal columns: " + ", ".join(missing))

    validated: dict[str, Float64Array] = {}
    for col in THERMAL_REQUIRED_COLUMNS:
        series = frame[col]
        if pd.api.types.is_bool_dtype(series.dtype):
            raise ThermalValidationError(f"Column {col!r} must be numeric, not boolean")
        if series.dtype == object and any(isinstance(item, bool) for item in series):
            raise ThermalValidationError(f"Column {col!r} must be numeric, not boolean")
        try:
            values = pd.to_numeric(series, errors="raise").to_numpy(dtype=np.float64)
        except (TypeError, ValueError) as exc:
            raise ThermalValidationError(f"Column {col!r} contains non-numeric values") from exc
        if not np.isfinite(values).all():
            bad_idx = int(np.flatnonzero(~np.isfinite(values))[0])
            raise ThermalValidationError(
                f"Non-finite value in {col!r} at row {bad_idx}: {values[bad_idx]!r}"
            )
        if col in ("Poa_global", "wind_speed") and (values < 0.0).any():
            bad_idx = int(np.flatnonzero(values < 0.0)[0])
            raise ThermalValidationError(
                f"Column {col!r} must be >= 0.0 at row {bad_idx}: {values[bad_idx]}"
            )
        if col == "temp_air" and (values <= -273.15).any():
            bad_idx = int(np.flatnonzero(values <= -273.15)[0])
            raise ThermalValidationError(
                f"Column 'temp_air' must be > -273.15 at row {bad_idx}: {values[bad_idx]}"
            )
        validated[col] = values

    return validated


def _resolve_selected_parameters(
    parameters: ThermalParameters | Sequence[ThermalParameters],
) -> tuple[tuple[ThermalModelSpec[Any], ThermalParameters], ...]:
    if isinstance(parameters, (FaimanParameters, SandiaParameters, NoctParameters)):
        selected: tuple[ThermalParameters, ...] = (parameters,)
    elif isinstance(parameters, Sequence) and not isinstance(parameters, (str, bytes)):
        selected = tuple(parameters)
    else:
        raise ThermalValidationError(
            "Thermal parameters must be a model parameter object or sequence of parameters"
        )
    if not selected:
        raise ThermalValidationError("At least one thermal model must be selected")

    resolved: list[tuple[ThermalModelSpec[Any], ThermalParameters]] = []
    seen_models: set[ThermalModelKey] = set()
    for item in selected:
        spec = THERMAL_MODELS_BY_PARAMETER_TYPE.get(type(item))
        if spec is None:
            raise ThermalValidationError("Unknown thermal compatibility profile")
        if spec.model_key in seen_models:
            raise ThermalValidationError(
                f"Duplicate thermal model selection for {spec.model_key!r}"
            )
        seen_models.add(spec.model_key)
        resolved.append((spec, item))
    return tuple(resolved)


def calculate_thermal_series(
    weather_poa: pd.DataFrame,
    parameters: ThermalParameters | Sequence[ThermalParameters],
) -> pd.DataFrame:
    """Compute selected S3 cell-temperature columns into a new DataFrame without mutation."""
    resolved = _resolve_selected_parameters(parameters)
    validated = _validate_thermal_frame(weather_poa)

    result = weather_poa.copy(deep=True)
    result.index = weather_poa.index.copy(deep=True)

    poa_global = validated["Poa_global"]
    temp_air = validated["temp_air"]
    wind_speed = validated["wind_speed"]

    for spec, param in resolved:
        values = spec.evaluate_series(poa_global, temp_air, wind_speed, param)
        _validate_physical_temperatures(values)
        result[spec.output_column] = values

    return result
