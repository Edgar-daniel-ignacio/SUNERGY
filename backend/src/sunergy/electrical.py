"""S4 annual electrical parameter series for the seven thermal-model combinations.

Anchored read-only to legacy/Input_File_DIV_Mac_Informe.py:1291-2761
(Factor_Idealidad, PE, PE_NOCT, PE_t, PE_t_S, PE_t_S1, PE_1, PE_t1) and
legacy/GIU_Final_Presetacion.py:1148-1435.

Builds each requested combination through a single calculation and assembly path,
supports 1 or 2 modules per run, rejects S4 feedback into inputs, and allows
filtering an assembled multi-model series down to any covered subset without
re-running CEC/SAM fitting or De Soto translation.

No Dash, Plotly, HTTP, FastAPI, or legacy module imports.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Any, Final, Literal

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pvlib

from sunergy.contracts import ANNUAL_CAPTURE_COLUMNS, AnnualRecord, AnnualSeries, Placa
from sunergy.thermal import (
    LEGACY_THERMAL_CHECKLIST_CODES,
    ThermalModelKey,
    ThermalOutputColumn,
    ThermalProfileId,
    ThermalValidationError,
    resolve_thermal_model,
)

type Float64Array = np.ndarray[Any, np.dtype[np.float64]]
type Int64Array = np.ndarray[Any, np.dtype[np.int64]]
type ElectricalCombinationKey = Literal["F", "S", "N", "F+S", "F+N", "S+N", "F+S+N"]
type ElectricalModelShortCode = Literal["F", "S", "N"]
type ElectricalModelSelectorItem = (
    ThermalModelKey | ThermalProfileId | ElectricalModelShortCode | int
)
type CombinationSelector = (
    ElectricalCombinationKey | ElectricalCombinationSpec | Sequence[ElectricalModelSelectorItem]
)

ELECTRICAL_BASE_COLUMNS: Final[tuple[str, ...]] = ("Poa_global", "Year", "Month")

# Every legacy PE* branch writes model blocks as a filtered subsequence of this order:
# F -> (faiman); S -> (sandia); N -> (noct); F+S -> (faiman, sandia);
# F+N -> (noct, faiman); S+N -> (noct, sandia); F+S+N -> (noct, faiman, sandia).
CANONICAL_MODEL_ORDER: Final[tuple[ThermalModelKey, ...]] = ("noct", "faiman", "sandia")

LEGACY_REFERENCE_IRRADIANCE_W_M2: Final[float] = 1000.0
LEGACY_REFERENCE_TEMPERATURE_C: Final[float] = 25.0
LEGACY_DESOTO_EG_REF_EV: Final[float] = 1.121
LEGACY_DESOTO_DEGDT: Final[float] = -0.0002677
LEGACY_FIT_CELLTYPE: Final[str] = "monoSi"


class ElectricalValidationError(ValueError):
    """Raised when S4 electrical inputs, combinations, modules, or frames are invalid."""


class ElectricalCalculationError(ValueError):
    """Raised when CEC/SAM fitting, De Soto translation, or S4 arithmetic fails."""


@dataclass(frozen=True)
class ElectricalModelSpec:
    """Declarative mapping between an S3 thermal model and its 8 S4 electrical columns."""

    model_key: ThermalModelKey
    short_code: ElectricalModelShortCode
    checklist_code: Literal[1, 2, 3]
    input_temperature_column: ThermalOutputColumn
    gamma_column: str
    isc_column: str
    voc_column: str
    imax_column: str
    vmax_column: str
    pmax_column: str
    temperature_column: str
    ideality_column: str

    @property
    def output_columns(self) -> tuple[str, ...]:
        """Exact legacy 8-column order for this thermal model block."""
        return (
            self.gamma_column,
            self.isc_column,
            self.voc_column,
            self.imax_column,
            self.vmax_column,
            self.pmax_column,
            self.temperature_column,
            self.ideality_column,
        )


ELECTRICAL_MODELS: Final[Mapping[ThermalModelKey, ElectricalModelSpec]] = MappingProxyType(
    {
        "faiman": ElectricalModelSpec(
            model_key="faiman",
            short_code="F",
            checklist_code=1,
            input_temperature_column="TFeinman",
            gamma_column="Gamma_F",
            isc_column="Isc0_F",
            voc_column="Voc_F",
            imax_column="Imax_F",
            vmax_column="Vmax_F",
            pmax_column="Pmax_F",
            temperature_column="T_Feinman",
            ideality_column="AF",
        ),
        "sandia": ElectricalModelSpec(
            model_key="sandia",
            short_code="S",
            checklist_code=2,
            input_temperature_column="Tsandia",
            gamma_column="Gamma_S",
            isc_column="Isc0_S",
            voc_column="Voc_S",
            imax_column="Imax_S",
            vmax_column="Vmax_S",
            pmax_column="Pmax_S",
            temperature_column="T_Sandia",
            ideality_column="AS",
        ),
        "noct": ElectricalModelSpec(
            model_key="noct",
            short_code="N",
            checklist_code=3,
            input_temperature_column="NOCT",
            gamma_column="Gamma_NOCT",
            isc_column="Isc0_NOCT",
            voc_column="Voc_NOCT",
            imax_column="Imax_NOCT",
            vmax_column="Vmax_NOCT",
            pmax_column="Pmax_NOCT",
            temperature_column="T_NOCT",
            ideality_column="ANOCT",
        ),
    }
)

ALL_ELECTRICAL_OUTPUT_COLUMNS: Final[frozenset[str]] = frozenset(
    col for spec in ELECTRICAL_MODELS.values() for col in spec.output_columns
)

_SHORT_CODE_TO_MODEL: Final[Mapping[str, ThermalModelKey]] = MappingProxyType(
    {spec.short_code: spec.model_key for spec in ELECTRICAL_MODELS.values()}
)


@dataclass(frozen=True)
class ElectricalCombinationSpec:
    """Contract for one of the seven S4 annual electrical combinations."""

    key: ElectricalCombinationKey
    models: tuple[ThermalModelKey, ...]
    checklist_codes: tuple[int, ...]
    required_thermal_columns: tuple[ThermalOutputColumn, ...]
    output_columns: tuple[str, ...]
    legacy_functions: tuple[str, ...]


def _build_combination_spec(
    key: ElectricalCombinationKey,
    model_set: frozenset[ThermalModelKey],
    legacy_functions: tuple[str, ...],
) -> ElectricalCombinationSpec:
    ordered_models = tuple(model for model in CANONICAL_MODEL_ORDER if model in model_set)
    checklist_codes = tuple(
        sorted(ELECTRICAL_MODELS[model].checklist_code for model in ordered_models)
    )
    required_thermal_columns = tuple(
        ELECTRICAL_MODELS[model].input_temperature_column for model in ordered_models
    )
    model_columns = tuple(
        col for model in ordered_models for col in ELECTRICAL_MODELS[model].output_columns
    )
    return ElectricalCombinationSpec(
        key=key,
        models=ordered_models,
        checklist_codes=checklist_codes,
        required_thermal_columns=required_thermal_columns,
        output_columns=ELECTRICAL_BASE_COLUMNS + model_columns,
        legacy_functions=legacy_functions,
    )


ELECTRICAL_COMBINATIONS: Final[Mapping[ElectricalCombinationKey, ElectricalCombinationSpec]] = (
    MappingProxyType(
        {
            "F": _build_combination_spec("F", frozenset({"faiman"}), ("PE", "PE_1")),
            "S": _build_combination_spec("S", frozenset({"sandia"}), ("PE_t_S", "PE_t_S1")),
            "N": _build_combination_spec("N", frozenset({"noct"}), ("PE_NOCT",)),
            "F+S": _build_combination_spec(
                "F+S", frozenset({"faiman", "sandia"}), ("PE_t", "PE_t1")
            ),
            "F+N": _build_combination_spec("F+N", frozenset({"faiman", "noct"}), ("PE_NOCT",)),
            "S+N": _build_combination_spec("S+N", frozenset({"sandia", "noct"}), ("PE_NOCT",)),
            "F+S+N": _build_combination_spec(
                "F+S+N", frozenset({"faiman", "sandia", "noct"}), ("PE_NOCT",)
            ),
        }
    )
)

ELECTRICAL_COMBINATIONS_BY_CHECKLIST: Final[Mapping[tuple[int, ...], ElectricalCombinationSpec]] = (
    MappingProxyType({spec.checklist_codes: spec for spec in ELECTRICAL_COMBINATIONS.values()})
)

ELECTRICAL_COMBINATIONS_BY_MODELS: Final[
    Mapping[frozenset[ThermalModelKey], ElectricalCombinationSpec]
] = MappingProxyType({frozenset(spec.models): spec for spec in ELECTRICAL_COMBINATIONS.values()})

assert len(ELECTRICAL_COMBINATIONS) == 7
assert ("Time",) + ELECTRICAL_COMBINATIONS["F"].output_columns == ANNUAL_CAPTURE_COLUMNS


@dataclass(frozen=True)
class ElectricalFitParameters:
    """Six CEC/SAM single-diode reference parameters returned by fit_cec_sam."""

    i_l_ref_a: float
    i_o_ref_a: float
    r_s_ohm: float
    r_sh_ref_ohm: float
    a_ref_v: float
    adjust_percent: float

    def as_dict(self) -> dict[str, float]:
        """Return parameters keyed by pvlib fit_cec_sam output names."""
        return {
            "I_L_ref": self.i_l_ref_a,
            "I_o_ref": self.i_o_ref_a,
            "R_s": self.r_s_ohm,
            "R_sh_ref": self.r_sh_ref_ohm,
            "a_ref": self.a_ref_v,
            "Adjust": self.adjust_percent,
        }


@dataclass(frozen=True)
class ModuleAnnualElectricalSeries:
    """Assembled S4 annual series for one module slot (1 -> PE, 2 -> PE2)."""

    module_slot: Literal[1, 2]
    combination: ElectricalCombinationSpec
    placa: Placa
    fit_parameters: ElectricalFitParameters
    frame: pd.DataFrame

    @property
    def legacy_prefix(self) -> Literal["PE", "PE2"]:
        """Legacy output file family prefix for this module slot."""
        return "PE" if self.module_slot == 1 else "PE2"

    def filter(self, combination: CombinationSelector) -> "ModuleAnnualElectricalSeries":
        """Project this module series down to a covered combination without recomputing."""
        return filter_module_electrical_series(self, combination)


@dataclass(frozen=True)
class AnnualElectricalResult:
    """Assembled S4 annual result covering 1 or 2 modules under one combination contract."""

    combination: ElectricalCombinationSpec
    modules: tuple[ModuleAnnualElectricalSeries, ...]

    @property
    def primary(self) -> ModuleAnnualElectricalSeries:
        """Primary module series (slot 1 / legacy PE)."""
        return self.modules[0]

    @property
    def secondary(self) -> ModuleAnnualElectricalSeries | None:
        """Optional secondary module series (slot 2 / legacy PE2)."""
        return self.modules[1] if len(self.modules) == 2 else None

    @property
    def module_count(self) -> Literal[1, 2]:
        """Number of simulated modules in this run (1 or 2)."""
        return 1 if len(self.modules) == 1 else 2

    def filter(self, combination: CombinationSelector) -> "AnnualElectricalResult":
        """Project every module in this result down to a covered subset combination."""
        return filter_electrical_series(self, combination)


@dataclass(frozen=True)
class _ValidatedElectricalInput:
    time_index: pd.DatetimeIndex
    poa_global: Float64Array
    year: Int64Array
    month: Int64Array
    temperatures: dict[ThermalModelKey, Float64Array]


def resolve_combination(selector: CombinationSelector) -> ElectricalCombinationSpec:
    """Resolve one of the seven combination contracts from key, spec, or model sequence."""
    if isinstance(selector, ElectricalCombinationSpec):
        expected = ELECTRICAL_COMBINATIONS.get(selector.key)
        if expected is not None and expected == selector:
            return expected
        raise ElectricalValidationError(f"Unknown electrical combination spec: {selector!r}")

    if isinstance(selector, str):
        spec = ELECTRICAL_COMBINATIONS.get(selector)
        if spec is None:
            raise ElectricalValidationError(
                f"Unknown electrical combination selector: {selector!r}"
            )
        return spec

    if isinstance(selector, Sequence) and not isinstance(selector, (bytes, bytearray)):
        if not selector:
            raise ElectricalValidationError("At least one thermal model must be selected")
        seen_models: set[ThermalModelKey] = set()
        for item in selector:
            if isinstance(item, bool):
                raise ElectricalValidationError(f"Unknown thermal model selector: {item!r}")
            if isinstance(item, int):
                model_key = LEGACY_THERMAL_CHECKLIST_CODES.get(item)
                if model_key is None:
                    raise ElectricalValidationError(
                        f"Unknown legacy thermal checklist code: {item!r}"
                    )
            elif isinstance(item, str) and item in _SHORT_CODE_TO_MODEL:
                model_key = _SHORT_CODE_TO_MODEL[item]
            else:
                try:
                    model_key = resolve_thermal_model(item).model_key  # type: ignore[arg-type]
                except ThermalValidationError as exc:
                    raise ElectricalValidationError(str(exc)) from exc
            if model_key in seen_models:
                raise ElectricalValidationError(
                    f"Duplicate thermal model selection for {model_key!r}"
                )
            seen_models.add(model_key)
        return ELECTRICAL_COMBINATIONS_BY_MODELS[frozenset(seen_models)]

    raise ElectricalValidationError(f"Unsupported combination selector: {selector!r}")


def detect_available_combination(weather_thermal: pd.DataFrame) -> ElectricalCombinationSpec:
    """Infer the combination contract from present S3 thermal columns in a DataFrame."""
    if not isinstance(weather_thermal, pd.DataFrame):
        raise ElectricalValidationError(
            f"Electrical input must be a pandas DataFrame, got {type(weather_thermal).__name__}"
        )
    available = frozenset(
        model
        for model in CANONICAL_MODEL_ORDER
        if ELECTRICAL_MODELS[model].input_temperature_column in weather_thermal.columns
    )
    if not available:
        raise ElectricalValidationError(
            "No S3 thermal temperature columns (TFeinman, Tsandia, NOCT) found in input DataFrame"
        )
    return ELECTRICAL_COMBINATIONS_BY_MODELS[available]


def _validate_plates(plates: Placa | Sequence[Placa]) -> tuple[Placa, ...]:
    if isinstance(plates, Placa):
        return (plates,)
    if isinstance(plates, Sequence) and not isinstance(plates, (str, bytes, bytearray)):
        if len(plates) not in (1, 2):
            raise ElectricalValidationError("S4 annual electrical series supports 1 or 2 modules")
        for idx, plate in enumerate(plates):
            if not isinstance(plate, Placa):
                raise ElectricalValidationError(
                    f"Module at index {idx} must be a Placa instance, got {type(plate).__name__}"
                )
        return tuple(plates)
    raise ElectricalValidationError(
        f"plates must be a Placa or sequence of 1-2 Placa instances, got {type(plates).__name__}"
    )


def _validate_time_frame_structure(frame: pd.DataFrame, *, role: str) -> None:
    if not isinstance(frame, pd.DataFrame):
        raise ElectricalValidationError(
            f"{role} must be a pandas DataFrame, got {type(frame).__name__}"
        )
    if frame.empty:
        raise ElectricalValidationError(f"{role} DataFrame cannot be empty")
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.name != "Time":
        raise ElectricalValidationError(f"{role} DataFrame must have a DatetimeIndex named 'Time'")
    if frame.index.tz is None:
        raise ElectricalValidationError(f"{role} DataFrame 'Time' index must be timezone-aware")
    if frame.index.hasnans:
        raise ElectricalValidationError(
            f"{role} DataFrame 'Time' index cannot contain missing timestamps"
        )
    if not frame.index.is_unique:
        raise ElectricalValidationError(f"{role} DataFrame 'Time' index timestamps must be unique")
    if frame.columns.has_duplicates:
        duplicates = sorted({str(col) for col in frame.columns[frame.columns.duplicated()]})
        raise ElectricalValidationError(
            f"Duplicate {role.lower()} columns: " + ", ".join(duplicates)
        )


def _to_float64_array(series: pd.Series, *, name: str) -> Float64Array:
    if pd.api.types.is_bool_dtype(series.dtype):
        raise ElectricalValidationError(f"Column {name!r} must be numeric, not boolean")
    if series.dtype == object and any(isinstance(item, bool) for item in series):
        raise ElectricalValidationError(f"Column {name!r} must be numeric, not boolean")
    try:
        values = pd.to_numeric(series, errors="raise").to_numpy(dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ElectricalValidationError(f"Column {name!r} contains non-numeric values") from exc
    if not np.isfinite(values).all():
        bad_idx = int(np.flatnonzero(~np.isfinite(values))[0])
        raise ElectricalValidationError(
            f"Non-finite value in {name!r} at row {bad_idx}: {values[bad_idx]!r}"
        )
    return np.asarray(values, dtype=np.float64)


def _to_int64_calendar_array(
    series: pd.Series,
    *,
    name: str,
    expected: Int64Array,
    time_index: pd.DatetimeIndex,
) -> Int64Array:
    if series.isna().any():
        bad_idx = int(np.flatnonzero(series.isna().to_numpy())[0])
        raise ElectricalValidationError(f"Missing integer value in {name!r} at row {bad_idx}")
    if pd.api.types.is_bool_dtype(series.dtype) or not pd.api.types.is_integer_dtype(series.dtype):
        raise ElectricalValidationError(
            f"Column {name!r} must have integer dtype, got {series.dtype}"
        )
    values = series.to_numpy(dtype=np.int64)
    if name == "Month":
        out_of_range = np.flatnonzero((values < 1) | (values > 12))
        if len(out_of_range) > 0:
            bad_idx = int(out_of_range[0])
            raise ElectricalValidationError(
                f"Column 'Month' out of range [1, 12] at row {bad_idx}: {int(values[bad_idx])}"
            )
    mismatches = np.flatnonzero(values != expected)
    if len(mismatches) > 0:
        bad_idx = int(mismatches[0])
        raise ElectricalValidationError(
            f"Time at row {bad_idx} ({time_index[bad_idx].isoformat()}) does not match "
            f"column {name!r} ({int(values[bad_idx])})"
        )
    return np.asarray(values, dtype=np.int64)


def _validate_electrical_input_frame(
    frame: pd.DataFrame,
    target_spec: ElectricalCombinationSpec,
) -> _ValidatedElectricalInput:
    _validate_time_frame_structure(frame, role="Electrical input")

    # Guard against feeding S4 output columns back into S4 ("la tabla se filtra, no se realimenta").
    feedback_cols = sorted(
        ALL_ELECTRICAL_OUTPUT_COLUMNS.intersection(str(col) for col in frame.columns)
    )
    if feedback_cols:
        raise ElectricalValidationError(
            "Input DataFrame already contains S4 electrical columns (feedback prohibited): "
            + ", ".join(feedback_cols)
        )

    missing_base = [col for col in ELECTRICAL_BASE_COLUMNS if col not in frame.columns]
    if missing_base:
        raise ElectricalValidationError(
            "Missing required S4 base columns: " + ", ".join(missing_base)
        )

    missing_thermal = [
        col for col in target_spec.required_thermal_columns if col not in frame.columns
    ]
    if missing_thermal:
        raise ElectricalValidationError(
            f"Combination {target_spec.key!r} requires missing thermal columns: "
            + ", ".join(missing_thermal)
        )

    assert isinstance(frame.index, pd.DatetimeIndex)
    time_index = frame.index.copy(deep=True)
    year = _to_int64_calendar_array(
        frame["Year"],
        name="Year",
        expected=np.asarray(time_index.year, dtype=np.int64),
        time_index=time_index,
    )
    month = _to_int64_calendar_array(
        frame["Month"],
        name="Month",
        expected=np.asarray(time_index.month, dtype=np.int64),
        time_index=time_index,
    )

    poa_global = _to_float64_array(frame["Poa_global"], name="Poa_global")
    if (poa_global < 0.0).any():
        bad_idx = int(np.flatnonzero(poa_global < 0.0)[0])
        raise ElectricalValidationError(
            f"Column 'Poa_global' must be >= 0.0 at row {bad_idx}: {poa_global[bad_idx]}"
        )

    temperatures: dict[ThermalModelKey, Float64Array] = {}
    for model_key in target_spec.models:
        temp_col = ELECTRICAL_MODELS[model_key].input_temperature_column
        temp_values = _to_float64_array(frame[temp_col], name=temp_col)
        if (temp_values <= -273.15).any():
            bad_idx = int(np.flatnonzero(temp_values <= -273.15)[0])
            raise ElectricalValidationError(
                f"Column {temp_col!r} must be > -273.15 at row {bad_idx}: {temp_values[bad_idx]}"
            )
        temperatures[model_key] = temp_values

    return _ValidatedElectricalInput(
        time_index=time_index,
        poa_global=poa_global,
        year=year,
        month=month,
        temperatures=temperatures,
    )


def validate_electrical_frame(
    frame: pd.DataFrame,
    combination: CombinationSelector,
) -> ElectricalCombinationSpec:
    """Validate that an S4 DataFrame matches the exact schema and domains for a combination."""
    spec = resolve_combination(combination)
    _validate_time_frame_structure(frame, role="Electrical output")

    actual_columns = tuple(str(col) for col in frame.columns)
    if actual_columns != spec.output_columns:
        raise ElectricalValidationError(
            f"Electrical frame columns for {spec.key!r} must equal {spec.output_columns}, "
            f"got {actual_columns}"
        )

    assert isinstance(frame.index, pd.DatetimeIndex)
    _to_int64_calendar_array(
        frame["Year"],
        name="Year",
        expected=np.asarray(frame.index.year, dtype=np.int64),
        time_index=frame.index,
    )
    _to_int64_calendar_array(
        frame["Month"],
        name="Month",
        expected=np.asarray(frame.index.month, dtype=np.int64),
        time_index=frame.index,
    )
    poa = _to_float64_array(frame["Poa_global"], name="Poa_global")
    if (poa < 0.0).any():
        bad_idx = int(np.flatnonzero(poa < 0.0)[0])
        raise ElectricalValidationError(
            f"Column 'Poa_global' must be >= 0.0 at row {bad_idx}: {poa[bad_idx]}"
        )

    for model_key in spec.models:
        model_spec = ELECTRICAL_MODELS[model_key]
        gamma = _to_float64_array(frame[model_spec.gamma_column], name=model_spec.gamma_column)
        if (gamma <= 0.0).any():
            raise ElectricalValidationError(f"Column {model_spec.gamma_column!r} must be > 0.0")
        ideality = _to_float64_array(
            frame[model_spec.ideality_column], name=model_spec.ideality_column
        )
        if (ideality <= 0.0).any():
            raise ElectricalValidationError(f"Column {model_spec.ideality_column!r} must be > 0.0")
        temperature = _to_float64_array(
            frame[model_spec.temperature_column], name=model_spec.temperature_column
        )
        if (temperature <= -273.15).any():
            raise ElectricalValidationError(
                f"Column {model_spec.temperature_column!r} must be > -273.15"
            )
        for col in (
            model_spec.isc_column,
            model_spec.voc_column,
            model_spec.imax_column,
            model_spec.vmax_column,
            model_spec.pmax_column,
        ):
            _to_float64_array(frame[col], name=col)

    return spec


def fit_annual_cec_sam(placa: Placa) -> ElectricalFitParameters:
    """Fit CEC/SAM parameters using the legacy annual PE inputs (including Placa.temp_ref_c)."""
    try:
        raw_fit = pvlib.ivtools.sdm.fit_cec_sam(
            celltype=LEGACY_FIT_CELLTYPE,
            v_mp=placa.v_mp_v,
            i_mp=placa.i_mp_a,
            v_oc=placa.v_oc_v,
            i_sc=placa.i_sc_a,
            alpha_sc=float(placa.alpha_sc_percent_per_c / 100.0) * placa.i_sc_a,
            beta_voc=float(placa.beta_voc_percent_per_c / 100.0) * placa.v_oc_v,
            gamma_pmp=float(placa.gamma_pmp_percent_per_c),
            cells_in_series=float(placa.cells_in_series),
            temp_ref=float(placa.temp_ref_c),
        )
    except (ValueError, RuntimeError, OverflowError) as exc:
        raise ElectricalCalculationError("Legacy annual CEC/SAM fit failed") from exc

    values = tuple(float(value) for value in raw_fit)
    if len(values) != 6 or not all(isfinite(value) for value in values):
        raise ElectricalCalculationError("Legacy annual CEC/SAM fit returned non-finite outputs")

    i_l_ref, i_o_ref, r_s, r_sh_ref, a_ref, adjust = values
    if i_l_ref <= 0.0 or i_o_ref <= 0.0 or r_s < 0.0 or r_sh_ref <= 0.0 or a_ref <= 0.0:
        raise ElectricalCalculationError(
            "Legacy annual CEC/SAM fit returned unsupported diode parameters"
        )
    return ElectricalFitParameters(
        i_l_ref_a=i_l_ref,
        i_o_ref_a=i_o_ref,
        r_s_ohm=r_s,
        r_sh_ref_ohm=r_sh_ref,
        a_ref_v=a_ref,
        adjust_percent=adjust,
    )


def _evaluate_model_block(
    model_spec: ElectricalModelSpec,
    placa: Placa,
    fit: ElectricalFitParameters,
    poa_global: Float64Array,
    temp_cell: Float64Array,
) -> dict[str, Float64Array]:
    # Single evaluation kernel shared by all 7 combinations and both module slots.
    # Preserves legacy De Soto alpha_sc (%/degC), Gamma_* (V^2), and log(0)/nan->0 semantics
    # (docs/assumptions.md AN-01).
    try:
        with np.errstate(divide="ignore", invalid="ignore"):
            _, _, _, _, raw_n_ns_vth = pvlib.pvsystem.calcparams_desoto(
                effective_irradiance=poa_global,
                temp_cell=temp_cell,
                alpha_sc=placa.alpha_sc_percent_per_c,
                a_ref=fit.a_ref_v,
                I_L_ref=fit.i_l_ref_a,
                I_o_ref=fit.i_o_ref_a,
                R_sh_ref=fit.r_sh_ref_ohm,
                R_s=fit.r_s_ohm,
                EgRef=LEGACY_DESOTO_EG_REF_EV,
                dEgdT=LEGACY_DESOTO_DEGDT,
            )
    except (ValueError, RuntimeError, OverflowError) as exc:
        raise ElectricalCalculationError(
            f"De Soto translation failed for model {model_spec.model_key!r}"
        ) from exc

    n_ns_vth = np.asarray(raw_n_ns_vth, dtype=np.float64)
    alpha = placa.alpha_sc_percent_per_c / 100.0
    beta = placa.beta_voc_percent_per_c / 100.0
    deltha = placa.gamma_pmp_percent_per_c / 100.0
    delta_t = temp_cell - LEGACY_REFERENCE_TEMPERATURE_C
    irrad_ratio = poa_global / LEGACY_REFERENCE_IRRADIANCE_W_M2

    with np.errstate(divide="ignore", invalid="ignore"):
        gamma = (n_ns_vth * placa.boltzmann_j_per_k * (temp_cell + 273.15)) / (
            placa.elementary_charge_c
        )
        isc0 = placa.i_sc_a * (1.0 + (alpha * delta_t)) * irrad_ratio
        log_irrad = np.log(irrad_ratio)
        voc_raw = placa.v_oc_v * (1.0 + (beta * delta_t)) * (1.0 + (gamma * log_irrad))
        voc = np.where(np.isinf(voc_raw), 0.0, voc_raw)
        imax = placa.i_mp_a * (1.0 + (alpha * delta_t)) * irrad_ratio
        vmax_raw = placa.v_mp_v * (1.0 + (deltha * delta_t)) * (1.0 + (gamma * log_irrad))
        vmax = np.where(np.isinf(vmax_raw), 0.0, vmax_raw)
        pmax_raw = imax * vmax
        pmax = np.where(np.isnan(pmax_raw), 0.0, pmax_raw)

    block: dict[str, Float64Array] = {
        model_spec.gamma_column: np.asarray(gamma, dtype=np.float64),
        model_spec.isc_column: np.asarray(isc0, dtype=np.float64),
        model_spec.voc_column: np.asarray(voc, dtype=np.float64),
        model_spec.imax_column: np.asarray(imax, dtype=np.float64),
        model_spec.vmax_column: np.asarray(vmax, dtype=np.float64),
        model_spec.pmax_column: np.asarray(pmax, dtype=np.float64),
        model_spec.temperature_column: np.array(temp_cell, dtype=np.float64, copy=True),
        model_spec.ideality_column: n_ns_vth,
    }
    for col_name, arr in block.items():
        if not np.isfinite(arr).all():
            raise ElectricalCalculationError(
                f"Non-finite output computed in electrical column {col_name!r}"
            )
    if (block[model_spec.gamma_column] <= 0.0).any() or (n_ns_vth <= 0.0).any():
        raise ElectricalCalculationError(
            f"Non-positive Gamma or ideality factor computed for model {model_spec.model_key!r}"
        )
    return block


def _assemble_module_electrical(
    module_slot: Literal[1, 2],
    validated: _ValidatedElectricalInput,
    placa: Placa,
    target_spec: ElectricalCombinationSpec,
) -> ModuleAnnualElectricalSeries:
    # Single assembly point for all 7 combinations and both module slots.
    fit = fit_annual_cec_sam(placa)
    columns: dict[str, Any] = {
        "Poa_global": np.array(validated.poa_global, dtype=np.float64, copy=True),
        "Year": np.array(validated.year, dtype=np.int64, copy=True),
        "Month": np.array(validated.month, dtype=np.int64, copy=True),
    }
    for model_key in target_spec.models:
        model_spec = ELECTRICAL_MODELS[model_key]
        columns.update(
            _evaluate_model_block(
                model_spec=model_spec,
                placa=placa,
                fit=fit,
                poa_global=validated.poa_global,
                temp_cell=validated.temperatures[model_key],
            )
        )

    frame = pd.DataFrame(columns, index=validated.time_index.copy(deep=True))
    assert tuple(frame.columns) == target_spec.output_columns
    return ModuleAnnualElectricalSeries(
        module_slot=module_slot,
        combination=target_spec,
        placa=placa,
        fit_parameters=fit,
        frame=frame,
    )


def calculate_electrical_series(
    weather_thermal: pd.DataFrame,
    plates: Placa | Sequence[Placa],
    *,
    combination: CombinationSelector | None = None,
) -> AnnualElectricalResult:
    """Compute the S4 annual electrical series for 1 or 2 modules without mutating inputs."""
    resolved_plates = _validate_plates(plates)
    target_spec = (
        resolve_combination(combination)
        if combination is not None
        else detect_available_combination(weather_thermal)
    )
    validated = _validate_electrical_input_frame(weather_thermal, target_spec)

    slot_ids: tuple[Literal[1, 2], ...] = (1,) if len(resolved_plates) == 1 else (1, 2)
    modules = tuple(
        _assemble_module_electrical(slot, validated, placa, target_spec)
        for slot, placa in zip(slot_ids, resolved_plates, strict=True)
    )
    return AnnualElectricalResult(combination=target_spec, modules=modules)


def filter_module_electrical_series(
    series: ModuleAnnualElectricalSeries,
    combination: CombinationSelector,
) -> ModuleAnnualElectricalSeries:
    """Filter an assembled module S4 series to any covered combination without recomputation."""
    target_spec = resolve_combination(combination)
    missing_models = [
        model for model in target_spec.models if model not in series.combination.models
    ]
    if missing_models:
        raise ElectricalValidationError(
            f"Cannot filter {series.combination.key!r} to {target_spec.key!r}; "
            f"missing assembled models: {', '.join(missing_models)}"
        )

    validate_electrical_frame(series.frame, series.combination)
    filtered_frame = series.frame.loc[:, list(target_spec.output_columns)].copy(deep=True)
    filtered_frame.index = series.frame.index.copy(deep=True)
    return ModuleAnnualElectricalSeries(
        module_slot=series.module_slot,
        combination=target_spec,
        placa=series.placa,
        fit_parameters=series.fit_parameters,
        frame=filtered_frame,
    )


def filter_electrical_series(
    result: AnnualElectricalResult,
    combination: CombinationSelector,
) -> AnnualElectricalResult:
    """Filter an assembled 1- or 2-module S4 result to a covered subset combination."""
    target_spec = resolve_combination(combination)
    filtered_modules = tuple(
        filter_module_electrical_series(module, target_spec) for module in result.modules
    )
    return AnnualElectricalResult(combination=target_spec, modules=filtered_modules)


def dataframe_to_annual_series(frame: pd.DataFrame) -> AnnualSeries:
    """Convert an S4 Faiman ('F') DataFrame into a validated AnnualSeries contract."""
    validate_electrical_frame(frame, "F")
    times = frame.index.to_pydatetime()
    value_columns = ANNUAL_CAPTURE_COLUMNS[1:]
    column_lists: dict[str, list[Any]] = {col: frame[col].tolist() for col in value_columns}
    records = [
        AnnualRecord.model_validate(
            {
                "Time": times[idx],
                **{col: column_lists[col][idx] for col in value_columns},
            }
        )
        for idx in range(len(frame))
    ]
    return AnnualSeries(records=tuple(records))
