"""S5 annual extrema summary and I-V curve condition extraction.

Anchored read-only to legacy/Input_File_DIV_Mac_Informe.py:3100-4149 (resume_df),
:4675-5603 (resume_IV), and legacy/GIU_Final_Presetacion.py:4249-4390, 5434-5925
(1- and 2-module lt filtering, d/d2, and resume/resume2).

Builds the per-model summary tables ONCE from S4 annual electrical results (1 or 2
modules) via a single parameterized kernel, rejects S5 feedback into inputs, and
projects active-model subsets without recomputing extrema or mutating caller inputs.

No Dash, Plotly, HTTP, FastAPI, or legacy module imports.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Literal

import numpy as np
import pandas as pd  # type: ignore[import-untyped]

from sunergy.contracts import Placa
from sunergy.electrical import (
    ELECTRICAL_COMBINATIONS_BY_MODELS,
    ELECTRICAL_MODELS,
    AnnualElectricalResult,
    CombinationSelector,
    ElectricalCombinationKey,
    ElectricalCombinationSpec,
    ElectricalValidationError,
    ModuleAnnualElectricalSeries,
    resolve_combination,
    validate_electrical_frame,
)
from sunergy.thermal import ThermalModelKey

type Float64Array = np.ndarray[Any, np.dtype[np.float64]]
type ExtremaMetricKey = Literal[
    "pmax_max",
    "pmax_min",
    "imax_max",
    "imax_min",
    "vmax_max",
    "vmax_min",
    "isc_max",
    "isc_min",
    "voc_max",
    "voc_min",
]
type CurveConditionKind = Literal["pmax", "vmax", "imax", "tmax", "poa_max"]
type SummarySource = (
    AnnualElectricalResult
    | ModuleAnnualElectricalSeries
    | pd.DataFrame
    | Sequence[ModuleAnnualElectricalSeries]
    | Sequence[pd.DataFrame]
)

EXTREMA_MODEL_ORDER: Final[tuple[ThermalModelKey, ...]] = ("faiman", "sandia", "noct")

# Legacy resume_IV orders multi-model blocks differently from resume_df and S4 PE*:
# F+S -> (faiman, sandia); F+N -> (noct, faiman); S+N -> (noct, sandia);
# F+S+N -> (noct, sandia, faiman).
LEGACY_CURVE_MODEL_ORDER: Final[Mapping[ElectricalCombinationKey, tuple[ThermalModelKey, ...]]] = (
    MappingProxyType(
        {
            "F": ("faiman",),
            "S": ("sandia",),
            "N": ("noct",),
            "F+S": ("faiman", "sandia"),
            "F+N": ("noct", "faiman"),
            "S+N": ("noct", "sandia"),
            "F+S+N": ("noct", "sandia", "faiman"),
        }
    )
)

EXTREMA_COLUMNS: Final[tuple[str, ...]] = (
    "Parametros Electricos",
    "Valores",
    "Valores_operacionales",
    "Temperaturas[C°]",
    "Irradiancia_Efectiva",
    "Fechas",
)

EXTREMA_SINGLE_FAIMAN_COLUMNS: Final[tuple[str, ...]] = (
    "Parametros Electricos",
    "Valores",
    "Valor_Operacional",
    "Temperaturas[C°]",
    "Irradiancia_Efectiva",
    "Fechas",
)

CURVE_CONDITION_COLUMNS: Final[tuple[str, ...]] = (
    "Condiciones",
    "Geff",
    "Tcell",
    "Voc",
    "Isc",
    "Potencia",
    "Vm",
    "Im",
)

ALL_SUMMARY_OUTPUT_COLUMNS: Final[frozenset[str]] = frozenset(
    EXTREMA_COLUMNS + EXTREMA_SINGLE_FAIMAN_COLUMNS + CURVE_CONDITION_COLUMNS
)

SINGLE_CURVE_CONDITION_KINDS: Final[tuple[CurveConditionKind, ...]] = (
    "pmax",
    "vmax",
    "imax",
    "tmax",
    "poa_max",
)
MULTI_CURVE_CONDITION_KINDS: Final[tuple[CurveConditionKind, ...]] = ("pmax", "vmax", "tmax")


class SummaryValidationError(ValueError):
    """Raised when S5 summary inputs, filters, modules, or combinations are invalid."""


@dataclass(frozen=True)
class SummaryModelSpec:
    """Declarative legacy S5 metadata and labels for one thermal model."""

    model_key: ThermalModelKey
    voc_value_column: str
    extrema_labels: tuple[str, ...]
    single_curve_labels: tuple[str, ...]
    multi_curve_labels: tuple[str, ...]


SUMMARY_MODELS: Final[Mapping[ThermalModelKey, SummaryModelSpec]] = MappingProxyType(
    {
        "faiman": SummaryModelSpec(
            model_key="faiman",
            # Legacy B-04: Faiman Voc extrema rows read Vmax_F at Voc extrema timestamps
            # (Input_File_DIV_Mac_Informe.py:3128-3129).
            voc_value_column=ELECTRICAL_MODELS["faiman"].vmax_column,
            extrema_labels=(
                "Potencia _maxima F",
                "Potencia_minima F",
                "Corriente Maxima F",
                "Corriente Minima F",
                "Voltaje Maximo F",
                "Voltaje Minimo F",
                "Corriente maxima de Corto Circuito F",
                "Corriente minima de Corto Circuito F",
                "Voltaje maximo de Corto Circuito F",
                "Voltaje minimo de Corto Circuito F",
            ),
            single_curve_labels=(
                "Potencia Maxima",
                "Temperatura Minima",
                "Corriente maxima",
                "Temperatura maxima",
                "Irradiancia maxima",
            ),
            multi_curve_labels=(
                "Potencia Maxima Feinman",
                "Temperatura minima Feinman",
                "Temperatura maxima Feinman",
            ),
        ),
        "sandia": SummaryModelSpec(
            model_key="sandia",
            voc_value_column=ELECTRICAL_MODELS["sandia"].voc_column,
            extrema_labels=(
                "Potencia _maximaS",
                "Potencia_minima S",
                "Corriente Maxima S",
                "Corriente Minima S",
                "Voltaje Maximo S",
                "Voltaje Minimo S",
                "Corriente maxima de Corto Circuito S",
                "Corriente minima de Corto Circuito S",
                "Voltaje maximo de Corto Circuito S",
                "Voltaje minimo de Corto Circuito S",
            ),
            single_curve_labels=(
                "Potencia Maxima",
                "Temperatura Minima",
                "Corriente maxima",
                "Temperatura maxima",
                "Irradiancia maxima",
            ),
            multi_curve_labels=(
                "Potencia Maxima Sandia",
                "Temperatura minima Sandia",
                "Temperatura maxima Sandia",
            ),
        ),
        "noct": SummaryModelSpec(
            model_key="noct",
            voc_value_column=ELECTRICAL_MODELS["noct"].voc_column,
            extrema_labels=(
                "Potencia _maximaNOCT",
                "Potencia_minima NOCT",
                "Corriente Maxima NOCT",
                "Corriente Minima NOCT",
                "Voltaje Maximo NOCT",
                "Voltaje Minimo NOCT",
                "Corriente maxima de Corto Circuito NOCT",
                "Corriente minima de Corto Circuito NOCT",
                "Voltaje maximo de Corto Circuito NOCT",
                "Voltaje minimo de Corto Circuito NOCT",
            ),
            single_curve_labels=(
                "Potencia Maxima",
                "Temperatura minima",
                "Corriente maxima",
                "Temperatura maxima",
                "Irradiancia maxima",
            ),
            multi_curve_labels=(
                "Potencia Maxima NOCT",
                "Temperatura minima NOCT",
                "Temperatura maxima NOCT",
            ),
        ),
    }
)

# Legacy [1, 2] branch appends a trailing space to "Temperatura minima Sandia " (:4991),
# whereas [2, 3] (:5595) and [1, 2, 3] (:5447) omit it.
_SANDIA_FS_MULTI_CURVE_LABELS: Final[tuple[str, ...]] = (
    "Potencia Maxima Sandia",
    "Temperatura minima Sandia ",
    "Temperatura maxima Sandia",
)


@dataclass(frozen=True)
class ExtremaRow:
    """Single precomputed S5 extrema row for one model and metric."""

    model_key: ThermalModelKey
    metric_key: ExtremaMetricKey
    parameter_label: str
    value: float
    operational_value: str
    temperature_c: float
    irradiance_w_m2: float
    timestamp: pd.Timestamp


@dataclass(frozen=True)
class CurveConditionRow:
    """Single precomputed S5 curve condition row for downstream S6 I-V plotting."""

    model_key: ThermalModelKey
    condition_kind: CurveConditionKind
    geff_w_m2: float
    tcell_c: float
    voc_v: float
    isc_a: float
    power_w: float
    vm_v: float
    im_a: float
    timestamp: pd.Timestamp


@dataclass(frozen=True)
class _PreparedModuleInput:
    module_slot: Literal[1, 2]
    combination: ElectricalCombinationSpec
    placa: Placa | None
    frame: pd.DataFrame


def _resolve_summary_combination(selector: CombinationSelector) -> ElectricalCombinationSpec:
    try:
        return resolve_combination(selector)
    except ElectricalValidationError as exc:
        raise SummaryValidationError(str(exc)) from exc


def _validate_months(months: Sequence[int] | None) -> tuple[int, ...] | None:
    if months is None:
        return None
    if isinstance(months, (str, bytes, bytearray)) or not isinstance(months, Sequence):
        raise SummaryValidationError("months must be a non-empty sequence of integers in [1, 12]")
    if not months:
        raise SummaryValidationError("months cannot be empty")
    normalized: list[int] = []
    seen: set[int] = set()
    for month in months:
        if isinstance(month, bool) or not isinstance(month, int):
            raise SummaryValidationError(f"Month selector must be int, got {type(month).__name__}")
        if month < 1 or month > 12:
            raise SummaryValidationError(f"Month selector out of range [1, 12]: {month}")
        if month not in seen:
            seen.add(month)
            normalized.append(month)
    return tuple(normalized)


def _reject_feedback_columns(frame: pd.DataFrame) -> None:
    feedback_cols = sorted(
        ALL_SUMMARY_OUTPUT_COLUMNS.intersection(str(col) for col in frame.columns)
    )
    if feedback_cols:
        raise SummaryValidationError(
            "Input DataFrame already contains S5 summary columns (feedback prohibited): "
            + ", ".join(feedback_cols)
        )


def _detect_s4_combination(frame: pd.DataFrame) -> ElectricalCombinationSpec:
    if not isinstance(frame, pd.DataFrame):
        raise SummaryValidationError(
            f"Summary input must be a pandas DataFrame, got {type(frame).__name__}"
        )
    _reject_feedback_columns(frame)

    columns = {str(col) for col in frame.columns}
    present_models = frozenset(
        model_key
        for model_key, model_spec in ELECTRICAL_MODELS.items()
        if set(model_spec.output_columns).issubset(columns)
    )
    if not present_models:
        raise SummaryValidationError(
            "Input DataFrame lacks complete S4 electrical model columns for summary extraction"
        )
    return ELECTRICAL_COMBINATIONS_BY_MODELS[present_models]


def _validate_and_filter_module_frame(
    frame: pd.DataFrame,
    *,
    module_slot: Literal[1, 2],
    expected_combination: ElectricalCombinationSpec | None,
    months: tuple[int, ...] | None,
    drop_zeros: bool,
) -> tuple[ElectricalCombinationSpec, pd.DataFrame]:
    detected = _detect_s4_combination(frame)
    try:
        validate_electrical_frame(frame, detected)
    except ElectricalValidationError as exc:
        raise SummaryValidationError(str(exc)) from exc

    if expected_combination is not None and detected != expected_combination:
        raise SummaryValidationError(
            f"Module slot {module_slot} has S4 combination {detected.key!r}, "
            f"expected {expected_combination.key!r}"
        )

    mask = np.ones(len(frame), dtype=bool)
    if months is not None:
        mask &= frame["Month"].isin(months).to_numpy(dtype=bool)
    if drop_zeros:
        mask &= ~(frame == 0).any(axis=1).to_numpy(dtype=bool)
        mask &= ~frame.isna().any(axis=1).to_numpy(dtype=bool)

    filtered = frame.loc[mask].copy(deep=True)
    if filtered.empty:
        raise SummaryValidationError(
            f"No valid non-zero rows remain for module slot {module_slot} after filtering"
        )
    return detected, filtered


type RawModuleEntry = tuple[Literal[1, 2], ElectricalCombinationSpec, Placa | None, pd.DataFrame]


def _prepare_module_inputs(
    source: SummarySource,
    *,
    months: tuple[int, ...] | None,
    drop_zeros: bool,
) -> list[_PreparedModuleInput]:
    if isinstance(source, AnnualElectricalResult):
        raw_modules: list[RawModuleEntry] = [
            (mod.module_slot, mod.combination, mod.placa, mod.frame) for mod in source.modules
        ]
    elif isinstance(source, ModuleAnnualElectricalSeries):
        raw_modules = [(source.module_slot, source.combination, source.placa, source.frame)]
    elif isinstance(source, pd.DataFrame):
        raw_modules = [(1, _detect_s4_combination(source), None, source)]
    elif isinstance(source, Sequence) and not isinstance(source, (str, bytes, bytearray)):
        if len(source) not in (1, 2):
            raise SummaryValidationError("S5 summary supports 1 or 2 modules")
        if all(isinstance(item, ModuleAnnualElectricalSeries) for item in source):
            series_seq = [item for item in source if isinstance(item, ModuleAnnualElectricalSeries)]
            expected_combo = series_seq[0].combination
            slots: tuple[Literal[1, 2], ...] = (1,) if len(series_seq) == 1 else (1, 2)
            raw_modules = [
                (slot, item.combination, item.placa, item.frame)
                for slot, item in zip(slots, series_seq, strict=True)
            ]
            if any(item.combination != expected_combo for item in series_seq):
                raise SummaryValidationError(
                    "All modules in a 2-module summary must share the same S4 combination"
                )
        elif all(isinstance(item, pd.DataFrame) for item in source):
            frame_seq = [item for item in source if isinstance(item, pd.DataFrame)]
            frame_slots: tuple[Literal[1, 2], ...] = (1,) if len(frame_seq) == 1 else (1, 2)
            raw_modules = [
                (slot, _detect_s4_combination(df), None, df)
                for slot, df in zip(frame_slots, frame_seq, strict=True)
            ]
        else:
            raise SummaryValidationError(
                "Module sequence must contain only ModuleAnnualElectricalSeries or only DataFrames"
            )
    else:
        raise SummaryValidationError(f"Unsupported S5 summary source type: {type(source).__name__}")

    expected_spec: ElectricalCombinationSpec | None = None
    prepared: list[_PreparedModuleInput] = []
    for slot, declared_spec, placa, frame in raw_modules:
        if expected_spec is None:
            expected_spec = declared_spec
        elif declared_spec != expected_spec:
            raise SummaryValidationError(
                f"Module slot {slot} combination {declared_spec.key!r} does not match "
                f"primary module combination {expected_spec.key!r}"
            )
        checked_spec, filtered_frame = _validate_and_filter_module_frame(
            frame,
            module_slot=slot,
            expected_combination=expected_spec,
            months=months,
            drop_zeros=drop_zeros,
        )
        prepared.append(
            _PreparedModuleInput(
                module_slot=slot,
                combination=checked_spec,
                placa=placa,
                frame=filtered_frame,
            )
        )
    return prepared


_EXTREMA_SPEC_ROWS: Final[tuple[tuple[ExtremaMetricKey, str, bool], ...]] = (
    ("pmax_max", "pmax", True),
    ("pmax_min", "pmax", False),
    ("imax_max", "imax", True),
    ("imax_min", "imax", False),
    ("vmax_max", "vmax", True),
    ("vmax_min", "vmax", False),
    ("isc_max", "isc", True),
    ("isc_min", "isc", False),
    ("voc_max", "voc", True),
    ("voc_min", "voc", False),
)


def _format_operational_value(
    metric_key: ExtremaMetricKey,
    *,
    imax: float,
    vmax: float,
    pmax: float,
    isc: float,
    voc: float,
) -> str:
    if metric_key in ("pmax_max", "pmax_min"):
        return f"I={imax:.2f},V={vmax:.2f}"
    if metric_key in ("imax_max", "imax_min"):
        return f"V={vmax:.2f},P={pmax:.2f}"
    if metric_key in ("vmax_max", "vmax_min"):
        return f"I={imax:.2f},P={pmax:.2f}"
    if metric_key in ("isc_max", "isc_min"):
        return f"Voc={voc:.2f}"
    return f"Isc={isc:.2f}"


def _build_model_extrema(
    model_key: ThermalModelKey,
    frame: pd.DataFrame,
    poa: Float64Array,
) -> tuple[ExtremaRow, ...]:
    elec = ELECTRICAL_MODELS[model_key]
    summary_spec = SUMMARY_MODELS[model_key]
    assert isinstance(frame.index, pd.DatetimeIndex)

    arrays: dict[str, Float64Array] = {
        "pmax": frame[elec.pmax_column].to_numpy(dtype=np.float64),
        "imax": frame[elec.imax_column].to_numpy(dtype=np.float64),
        "vmax": frame[elec.vmax_column].to_numpy(dtype=np.float64),
        "isc": frame[elec.isc_column].to_numpy(dtype=np.float64),
        "voc": frame[elec.voc_column].to_numpy(dtype=np.float64),
        "temp": frame[elec.temperature_column].to_numpy(dtype=np.float64),
        "voc_value": frame[summary_spec.voc_value_column].to_numpy(dtype=np.float64),
    }

    rows: list[ExtremaRow] = []
    for label, (metric_key, col_key, is_max) in zip(
        summary_spec.extrema_labels, _EXTREMA_SPEC_ROWS, strict=True
    ):
        target_arr = arrays[col_key]
        pos = int(np.argmax(target_arr) if is_max else np.argmin(target_arr))
        value_arr = arrays["voc_value"] if col_key == "voc" else target_arr
        rows.append(
            ExtremaRow(
                model_key=model_key,
                metric_key=metric_key,
                parameter_label=label,
                value=float(value_arr[pos]),
                operational_value=_format_operational_value(
                    metric_key,
                    imax=float(arrays["imax"][pos]),
                    vmax=float(arrays["vmax"][pos]),
                    pmax=float(arrays["pmax"][pos]),
                    isc=float(arrays["isc"][pos]),
                    voc=float(arrays["voc"][pos]),
                ),
                temperature_c=float(arrays["temp"][pos]),
                irradiance_w_m2=float(poa[pos]),
                timestamp=pd.Timestamp(frame.index[pos]),
            )
        )
    return tuple(rows)


def _build_model_curve_conditions(
    model_key: ThermalModelKey,
    frame: pd.DataFrame,
    poa: Float64Array,
) -> tuple[CurveConditionRow, ...]:
    elec = ELECTRICAL_MODELS[model_key]
    assert isinstance(frame.index, pd.DatetimeIndex)

    pmax = frame[elec.pmax_column].to_numpy(dtype=np.float64)
    vmax = frame[elec.vmax_column].to_numpy(dtype=np.float64)
    imax = frame[elec.imax_column].to_numpy(dtype=np.float64)
    temp = frame[elec.temperature_column].to_numpy(dtype=np.float64)
    voc = frame[elec.voc_column].to_numpy(dtype=np.float64)
    isc = frame[elec.isc_column].to_numpy(dtype=np.float64)

    target_by_kind: dict[CurveConditionKind, Float64Array] = {
        "pmax": pmax,
        "vmax": vmax,
        "imax": imax,
        "tmax": temp,
        "poa_max": poa,
    }

    rows: list[CurveConditionRow] = []
    for kind in SINGLE_CURVE_CONDITION_KINDS:
        pos = int(np.argmax(target_by_kind[kind]))
        rows.append(
            CurveConditionRow(
                model_key=model_key,
                condition_kind=kind,
                geff_w_m2=float(poa[pos]),
                tcell_c=float(temp[pos]),
                voc_v=float(voc[pos]),
                isc_a=float(isc[pos]),
                power_w=float(pmax[pos]),
                vm_v=float(vmax[pos]),
                im_a=float(imax[pos]),
                timestamp=pd.Timestamp(frame.index[pos]),
            )
        )
    return tuple(rows)


def _assemble_master_extrema_frame(
    assembled_models: tuple[ThermalModelKey, ...],
    extrema_by_model: Mapping[ThermalModelKey, tuple[ExtremaRow, ...]],
) -> pd.DataFrame:
    ordered_rows: list[ExtremaRow] = []
    for model_key in EXTREMA_MODEL_ORDER:
        if model_key in assembled_models:
            ordered_rows.extend(extrema_by_model[model_key])

    frame = pd.DataFrame(
        {
            "Parametros Electricos": [row.parameter_label for row in ordered_rows],
            "Valores": [row.value for row in ordered_rows],
            "Valores_operacionales": [row.operational_value for row in ordered_rows],
            "Temperaturas[C°]": [row.temperature_c for row in ordered_rows],
            "Irradiancia_Efectiva": [row.irradiance_w_m2 for row in ordered_rows],
            "Fechas": pd.Series([row.timestamp for row in ordered_rows]),
            "_model_key": [row.model_key for row in ordered_rows],
        }
    )
    return frame.round(2)


def _curve_labels_for(
    combination: ElectricalCombinationSpec,
    model_key: ThermalModelKey,
) -> tuple[str, ...]:
    if len(combination.models) == 1:
        return SUMMARY_MODELS[model_key].single_curve_labels
    if combination.key == "F+S" and model_key == "sandia":
        return _SANDIA_FS_MULTI_CURVE_LABELS
    return SUMMARY_MODELS[model_key].multi_curve_labels


@dataclass(frozen=True)
class ModuleSummary:
    """Precomputed S5 extrema and curve-condition summary for one module slot (1 or 2)."""

    module_slot: Literal[1, 2]
    assembled_combination: ElectricalCombinationSpec
    active_combination: ElectricalCombinationSpec
    placa: Placa | None
    months: tuple[int, ...] | None
    drop_zeros: bool
    row_count_used: int
    _extrema_by_model: Mapping[ThermalModelKey, tuple[ExtremaRow, ...]]
    _curve_conditions_by_model: Mapping[ThermalModelKey, tuple[CurveConditionRow, ...]]
    _master_extrema_frame: pd.DataFrame

    @property
    def legacy_prefix(self) -> Literal["PE", "PE2"]:
        """Legacy S4/S5 source family prefix for this module slot."""
        return "PE" if self.module_slot == 1 else "PE2"

    @property
    def extrema_rows(self) -> tuple[ExtremaRow, ...]:
        """Precomputed extrema rows for the active combination in legacy order."""
        rows: list[ExtremaRow] = []
        for model_key in EXTREMA_MODEL_ORDER:
            if model_key in self.active_combination.models:
                rows.extend(self._extrema_by_model[model_key])
        return tuple(rows)

    @property
    def curve_condition_rows(self) -> tuple[CurveConditionRow, ...]:
        """Precomputed curve condition rows for the active combination in legacy order."""
        selected_kinds = (
            SINGLE_CURVE_CONDITION_KINDS
            if len(self.active_combination.models) == 1
            else MULTI_CURVE_CONDITION_KINDS
        )
        rows: list[CurveConditionRow] = []
        for model_key in LEGACY_CURVE_MODEL_ORDER[self.active_combination.key]:
            by_kind = {
                row.condition_kind: row for row in self._curve_conditions_by_model[model_key]
            }
            rows.extend(by_kind[kind] for kind in selected_kinds)
        return tuple(rows)

    @property
    def extrema_frame(self) -> pd.DataFrame:
        """Legacy `resume_df` DataFrame filtered from the once-built master extrema table."""
        active_set = set(self.active_combination.models)
        filtered = (
            self._master_extrema_frame.loc[
                self._master_extrema_frame["_model_key"].isin(active_set),
                list(EXTREMA_COLUMNS),
            ]
            .reset_index(drop=True)
            .copy(deep=True)
        )
        if self.active_combination.key == "F":
            filtered.columns = list(EXTREMA_SINGLE_FAIMAN_COLUMNS)
        return filtered

    @property
    def curve_conditions_frame(self) -> pd.DataFrame:
        """Legacy `resume_IV` DataFrame filtered from the precomputed curve conditions."""
        rows = self.curve_condition_rows
        labels: list[str] = []
        for model_key in LEGACY_CURVE_MODEL_ORDER[self.active_combination.key]:
            labels.extend(_curve_labels_for(self.active_combination, model_key))

        return pd.DataFrame(
            {
                "Condiciones": labels,
                "Geff": [row.geff_w_m2 for row in rows],
                "Tcell": [row.tcell_c for row in rows],
                "Voc": [row.voc_v for row in rows],
                "Isc": [row.isc_a for row in rows],
                "Potencia": [row.power_w for row in rows],
                "Vm": [row.vm_v for row in rows],
                "Im": [row.im_a for row in rows],
            }
        )

    @property
    def curve_conditions_frame_v2(self) -> pd.DataFrame:
        """B-05 opt-in. Label the maximum operating voltage without reselecting rows."""
        frame = self.curve_conditions_frame
        models = {"faiman": "Faiman", "sandia": "Sandia", "noct": "NOCT"}
        for index, row in enumerate(self.curve_condition_rows):
            if row.condition_kind == "vmax":
                label = "Voltaje máximo de operación"
                if len(self.active_combination.models) > 1:
                    label += f" {models[row.model_key]}"
                frame.at[index, "Condiciones"] = label
        return frame

    @property
    def resume(self) -> pd.DataFrame:
        """Alias for `curve_conditions_frame` matching legacy panel variable `resume`/`resume2`."""
        return self.curve_conditions_frame

    def filter(self, combination: CombinationSelector) -> "ModuleSummary":
        """Filter this precomputed summary to an active subset without recomputation."""
        return filter_module_summary(self, combination)


@dataclass(frozen=True)
class AnnualSummaryResult:
    """Assembled S5 summary covering 1 or 2 modules (`resume` and optional `resume2`)."""

    assembled_combination: ElectricalCombinationSpec
    active_combination: ElectricalCombinationSpec
    modules: tuple[ModuleSummary, ...]

    @property
    def primary(self) -> ModuleSummary:
        """Primary module summary (module 1: legacy `d` and `resume`)."""
        return self.modules[0]

    @property
    def secondary(self) -> ModuleSummary | None:
        """Optional secondary module summary (module 2: legacy `d2` and `resume2`)."""
        return self.modules[1] if len(self.modules) == 2 else None

    @property
    def module_count(self) -> Literal[1, 2]:
        """Number of summarized modules (1 or 2)."""
        return 1 if len(self.modules) == 1 else 2

    @property
    def extrema_primary(self) -> pd.DataFrame:
        """Primary module `resume_df` table (`d`)."""
        return self.primary.extrema_frame

    @property
    def extrema_secondary(self) -> pd.DataFrame | None:
        """Secondary module `resume_df` table (`d2`), if present."""
        return self.secondary.extrema_frame if self.secondary is not None else None

    @property
    def resume(self) -> pd.DataFrame:
        """Primary module `resume_IV` curve conditions (`resume`)."""
        return self.primary.curve_conditions_frame

    @property
    def resume2(self) -> pd.DataFrame | None:
        """Secondary module `resume_IV` curve conditions (`resume2`), if present."""
        return self.secondary.curve_conditions_frame if self.secondary is not None else None

    def filter(self, combination: CombinationSelector) -> "AnnualSummaryResult":
        """Filter every module summary to an active subset without recomputing extrema."""
        return filter_summary(self, combination)


def _build_module_summary(
    prepared: _PreparedModuleInput,
    *,
    months: tuple[int, ...] | None,
    drop_zeros: bool,
) -> ModuleSummary:
    poa = prepared.frame["Poa_global"].to_numpy(dtype=np.float64)
    extrema_by_model: dict[ThermalModelKey, tuple[ExtremaRow, ...]] = {}
    curve_by_model: dict[ThermalModelKey, tuple[CurveConditionRow, ...]] = {}

    for model_key in prepared.combination.models:
        extrema_by_model[model_key] = _build_model_extrema(model_key, prepared.frame, poa)
        curve_by_model[model_key] = _build_model_curve_conditions(model_key, prepared.frame, poa)

    frozen_extrema = MappingProxyType(extrema_by_model)
    frozen_curves = MappingProxyType(curve_by_model)
    master_frame = _assemble_master_extrema_frame(prepared.combination.models, frozen_extrema)

    return ModuleSummary(
        module_slot=prepared.module_slot,
        assembled_combination=prepared.combination,
        active_combination=prepared.combination,
        placa=prepared.placa,
        months=months,
        drop_zeros=drop_zeros,
        row_count_used=len(prepared.frame),
        _extrema_by_model=frozen_extrema,
        _curve_conditions_by_model=frozen_curves,
        _master_extrema_frame=master_frame,
    )


def build_summary(
    source: SummarySource,
    *,
    combination: CombinationSelector | None = None,
    months: Sequence[int] | None = None,
    drop_zeros: bool = True,
) -> AnnualSummaryResult:
    """Build S5 extrema and curve-condition tables ONCE for 1 or 2 modules.

    When `combination` is provided, the master summary is still built once from all
    assembled models in `source` and then filtered to `combination` without feedback.
    """
    validated_months = _validate_months(months)
    if not isinstance(drop_zeros, bool):
        raise SummaryValidationError(f"drop_zeros must be bool, got {type(drop_zeros).__name__}")

    target_spec = _resolve_summary_combination(combination) if combination is not None else None
    prepared_modules = _prepare_module_inputs(
        source,
        months=validated_months,
        drop_zeros=drop_zeros,
    )

    built_modules = tuple(
        _build_module_summary(prepared, months=validated_months, drop_zeros=drop_zeros)
        for prepared in prepared_modules
    )
    assembled_spec = built_modules[0].assembled_combination
    result = AnnualSummaryResult(
        assembled_combination=assembled_spec,
        active_combination=assembled_spec,
        modules=built_modules,
    )
    if target_spec is not None:
        return filter_summary(result, target_spec)
    return result


def filter_module_summary(
    summary: ModuleSummary,
    combination: CombinationSelector,
) -> ModuleSummary:
    """Filter a precomputed ModuleSummary to an active subset without recomputing."""
    if not isinstance(summary, ModuleSummary):
        raise SummaryValidationError(
            f"summary must be a ModuleSummary instance, got {type(summary).__name__}"
        )
    target_spec = _resolve_summary_combination(combination)
    missing_models = [
        model for model in target_spec.models if model not in summary.assembled_combination.models
    ]
    if missing_models:
        raise SummaryValidationError(
            f"Cannot filter {summary.assembled_combination.key!r} to {target_spec.key!r}; "
            f"missing assembled models: {', '.join(missing_models)}"
        )
    return ModuleSummary(
        module_slot=summary.module_slot,
        assembled_combination=summary.assembled_combination,
        active_combination=target_spec,
        placa=summary.placa,
        months=summary.months,
        drop_zeros=summary.drop_zeros,
        row_count_used=summary.row_count_used,
        _extrema_by_model=summary._extrema_by_model,
        _curve_conditions_by_model=summary._curve_conditions_by_model,
        _master_extrema_frame=summary._master_extrema_frame,
    )


def filter_summary(
    result: AnnualSummaryResult,
    combination: CombinationSelector,
) -> AnnualSummaryResult:
    """Filter a 1- or 2-module AnnualSummaryResult to an active subset without feedback."""
    if not isinstance(result, AnnualSummaryResult):
        raise SummaryValidationError(
            f"result must be an AnnualSummaryResult instance, got {type(result).__name__}"
        )
    target_spec = _resolve_summary_combination(combination)
    filtered_modules = tuple(
        filter_module_summary(module, target_spec) for module in result.modules
    )
    return AnnualSummaryResult(
        assembled_combination=result.assembled_combination,
        active_combination=target_spec,
        modules=filtered_modules,
    )


__all__ = [
    "ALL_SUMMARY_OUTPUT_COLUMNS",
    "CURVE_CONDITION_COLUMNS",
    "EXTREMA_COLUMNS",
    "EXTREMA_MODEL_ORDER",
    "EXTREMA_SINGLE_FAIMAN_COLUMNS",
    "LEGACY_CURVE_MODEL_ORDER",
    "MULTI_CURVE_CONDITION_KINDS",
    "SINGLE_CURVE_CONDITION_KINDS",
    "SUMMARY_MODELS",
    "AnnualSummaryResult",
    "CurveConditionKind",
    "CurveConditionRow",
    "ExtremaMetricKey",
    "ExtremaRow",
    "ModuleSummary",
    "SummaryModelSpec",
    "SummarySource",
    "SummaryValidationError",
    "build_summary",
    "filter_module_summary",
    "filter_summary",
]
