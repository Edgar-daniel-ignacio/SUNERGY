"""Use cases shared by HTTP handlers and non-HTTP callers."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from sunergy import __version__
from sunergy.compatibility import (
    TABLE_COLUMNS,
    LegacyIVCaseResult,
    LegacyIVRequest,
    LegacyIVResponse,
)
from sunergy.contracts import (
    BoundaryModel,
    CapabilityResponse,
    HealthResponse,
    ModuleIVRequest,
    NonEmpty,
    Placa,
    WeatherSeries,
)
from sunergy.correction import (
    LEGACY_BOOTSTRAP_DEFAULT_SEED,
    AnalysisAction,
    CorrectionError,
    CorrectionMethod,
    CorrectionResult,
    MeasurementMode,
    RepresentativeBootstrapResult,
    RepresentativeCurveUnavailableError,
    TableSelection,
    TableSelectionResult,
    run_bootstrap,
    run_correction,
)
from sunergy.electrical import (
    AnnualElectricalResult,
    ElectricalCombinationKey,
    ElectricalValidationError,
    ModuleAnnualElectricalSeries,
    calculate_electrical_series,
)
from sunergy.iv import (
    DEFAULT_VE_GRID,
    LEGACY_VE_GAMMA_PMP_PERCENT_PER_C,
    CIIVResult,
    CorrectionChainResult,
    IVCorrectionUnavailableError,
    IVError,
    PEIVResult,
    VECondition,
    VEIVResult,
    calculate_ci_iv,
    calculate_pe_iv,
    calculate_ve_iv,
    prepare_correction_chain,
)
from sunergy.measurements import (
    LoadedMeasurementBook,
    MeasuredCurve,
    MeasurementBookError,
    PlateIdentityError,
    PlateIdentityValidation,
    load_measurement_book_bytes,
)
from sunergy.model import (
    LegacyCondition,
    LegacyModuleParameters,
    fit_legacy_iv,
    legacy_fit_inputs,
    solve_legacy_iv,
)
from sunergy.physics import OperatingCondition, SimulationUnavailable, simulate_module_iv
from sunergy.plate import (
    CecPlateInput,
    ManualPlateInput,
    PresetPlateInput,
    build_plate,
    build_preset_bundle,
    placa_to_c06,
)
from sunergy.poa import PoaValidationError, calculate_poa
from sunergy.summary import AnnualSummaryResult, SummaryValidationError, build_summary
from sunergy.thermal import (
    ThermalParameters,
    ThermalValidationError,
    calculate_thermal,
    calculate_thermal_series,
)
from sunergy.thermal_contracts import (
    FaimanProfile,
    ThermalProfile,
    ThermalRequest,
    ThermalResponse,
    ThermalSelectionRequest,
)
from sunergy.weather import WeatherValidationError, validate_sy_weather, validate_tmy_weather

type PipelineStage = Literal["input", "S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7"]
type PipelineStatus = Literal["ok", "error", "unavailable"]
type PipelineModuleSpec = PresetPlateInput | ManualPlateInput | CecPlateInput | Placa


class PipelineFailure(BoundaryModel):
    """Explicit typed failure returned by ``run_pipeline`` without inventing results."""

    code: NonEmpty
    stage: PipelineStage
    message: NonEmpty
    exception_type: NonEmpty | None = None
    identity_validation: dict[str, Any] | None = None


class S7CorrectionOptions(BoundaryModel):
    """Validated options for optional S7 correction, R-04 identity check, and bootstrap."""

    enabled: bool = True
    module_slot: Literal[1, 2] = 1
    method: CorrectionMethod = "M2"
    measurement_mode: MeasurementMode = "Completos"
    analysis_action: AnalysisAction = "Medidos"
    representative_curve: (
        bool | int | tuple[int, ...] | Literal["Curva representativa", "Sin curva representativa"]
    ) = False
    table_selection: TableSelection | None = None
    validate_identity: bool = True
    plate_identity: str | None = None
    require_explicit_identity: bool = False
    user_confirmation: str | None = None
    reference_irradiance_w_m2: float | None = Field(default=None, gt=0)
    reference_temperature_c: float | None = Field(default=None, gt=-273.15)
    bootstrap_seed: int | None = LEGACY_BOOTSTRAP_DEFAULT_SEED
    info_sheet_name: NonEmpty = "Info"
    workbook_module_identity: str | None = None
    expected_sha256: str | None = None


class PipelineOptions(BoundaryModel):
    """Validated S0-S7 pipeline options for offline, in-memory execution."""

    latitude_deg: float = Field(ge=-90, le=90)
    longitude_deg: float = Field(ge=-180, le=180)
    tilt_deg: float | None = Field(default=None, ge=0, le=180)
    azimuth_deg: float | None = Field(default=None, ge=0, le=360)
    modules: tuple[PipelineModuleSpec, ...] = Field(min_length=1, max_length=2)
    weather_mode: Literal["tmy", "sy"] = "tmy"
    sy_interval_minutes: int | None = None
    thermal_profiles: tuple[ThermalProfile, ...] | None = Field(
        default=None, min_length=1, max_length=3
    )
    electrical_combination: ElectricalCombinationKey | None = None
    summary_combination: ElectricalCombinationKey | None = None
    summary_year: int | None = Field(default=None, ge=1900, le=2200)
    summary_months: tuple[int, ...] | None = None
    summary_drop_zeros: bool = True
    iv_method: Literal["PE", "VE", "CI", "module_iv"] = "PE"
    ve_use_default_grid: bool = False
    ve_gamma_pmp_percent_per_c: float = LEGACY_VE_GAMMA_PMP_PERCENT_PER_C
    ve_second_gamma_pmp_percent_per_c: float | None = None
    ci_irradiance_w_m2: float | None = None
    ci_temperature_c: float | None = None
    ci_correction_enabled: bool = False
    ci_validate_identity: bool = True
    ci_plate_identity: str | None = None
    ci_require_explicit_identity: bool = False
    ci_user_confirmation: str | None = None
    ci_second_selection: ElectricalCombinationKey | None = None
    module_iv_model_id: str | None = None
    s7: S7CorrectionOptions | None = None

    @field_validator("summary_year", mode="before")
    @classmethod
    def _reject_bool_summary_year(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("summary_year must be an integer year, not bool")
        return value

    @model_validator(mode="after")
    def _validate_cross_stage_options(self) -> "PipelineOptions":
        if self.weather_mode == "tmy" and self.sy_interval_minutes is not None:
            raise ValueError("sy_interval_minutes is only valid when weather_mode='sy'")
        if self.weather_mode == "tmy" and self.summary_year is not None:
            raise ValueError("summary_year is only valid when weather_mode='sy'")
        if (self.tilt_deg is None) != (self.azimuth_deg is None):
            raise ValueError("Explicit orientation requires both tilt_deg and azimuth_deg")
        if self.thermal_profiles is not None:
            ThermalSelectionRequest(models=self.thermal_profiles)
        return self


class PipelineRequest(BaseModel):
    """Combined validated options and injected in-memory inputs for ``run_pipeline``."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, arbitrary_types_allowed=True)

    options: PipelineOptions
    weather: object | None = None
    measurement_book: object | None = None
    ve_grid: (
        pd.DataFrame | Sequence[VECondition | tuple[float, float] | Mapping[str, Any]] | None
    ) = None
    ci_second_measured_curve: MeasuredCurve | pd.DataFrame | None = None
    ci_info_sheet_name: NonEmpty = "Info"
    ci_workbook_module_identity: str | None = None
    ci_expected_sha256: str | None = None


@dataclass(frozen=True)
class S7PipelineResult:
    """In-memory S7 correction, R-04 identity validation, and optional bootstrap outputs."""

    chain: CorrectionChainResult
    correction: CorrectionResult
    table_selection: TableSelectionResult | None
    bootstrap: RepresentativeBootstrapResult | None
    identity_validation: PlateIdentityValidation | None


@dataclass(frozen=True)
class PipelineResult:
    """Explicit outcome of ``run_pipeline`` across S0-S7."""

    ok: bool
    status: PipelineStatus
    error: PipelineFailure | None = None
    options: PipelineOptions | None = None
    executed_stages: tuple[PipelineStage, ...] = ()
    plates: tuple[Placa, ...] = ()
    plates_c06: tuple[dict[str, float | int | str], ...] = ()
    weather_frame: pd.DataFrame | None = None
    poa_frame: pd.DataFrame | None = None
    thermal_frame: pd.DataFrame | None = None
    electrical: AnnualElectricalResult | None = None
    summary: AnnualSummaryResult | None = None
    iv: PEIVResult | VEIVResult | CIIVResult | None = None
    s7: S7PipelineResult | None = None


class _PipelineError(Exception):
    def __init__(
        self,
        *,
        stage: PipelineStage,
        code: str,
        message: str,
        status: PipelineStatus = "error",
        exception_type: str | None = None,
        identity_validation: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.stage = stage
        self.code = code
        self.message = message
        self.status = status
        self.exception_type = exception_type
        self.identity_validation = identity_validation


def _failure_result(
    err: _PipelineError,
    *,
    options: PipelineOptions | None = None,
    executed_stages: tuple[PipelineStage, ...] = (),
    plates: tuple[Placa, ...] = (),
    plates_c06: tuple[dict[str, float | int | str], ...] = (),
    weather_frame: pd.DataFrame | None = None,
    poa_frame: pd.DataFrame | None = None,
    thermal_frame: pd.DataFrame | None = None,
    electrical: AnnualElectricalResult | None = None,
    summary: AnnualSummaryResult | None = None,
    iv: PEIVResult | VEIVResult | CIIVResult | None = None,
) -> PipelineResult:
    return PipelineResult(
        ok=False,
        status=err.status,
        error=PipelineFailure(
            code=err.code,
            stage=err.stage,
            message=err.message,
            exception_type=err.exception_type,
            identity_validation=err.identity_validation,
        ),
        options=options,
        executed_stages=executed_stages,
        plates=plates,
        plates_c06=plates_c06,
        weather_frame=weather_frame,
        poa_frame=poa_frame,
        thermal_frame=thermal_frame,
        electrical=electrical,
        summary=summary,
        iv=iv,
        s7=None,
    )


def _domain_error_to_pipeline_error(stage: PipelineStage, exc: Exception) -> _PipelineError:
    status: PipelineStatus = (
        "unavailable"
        if isinstance(
            exc,
            (
                SimulationUnavailable,
                IVCorrectionUnavailableError,
                RepresentativeCurveUnavailableError,
                NotImplementedError,
            ),
        )
        else "error"
    )
    identity_dict: dict[str, Any] | None = None
    if isinstance(exc, PlateIdentityError) and exc.validation is not None:
        identity_dict = asdict(exc.validation)
    return _PipelineError(
        stage=stage,
        code=type(exc).__name__,
        message=str(exc) or type(exc).__name__,
        status=status,
        exception_type=type(exc).__name__,
        identity_validation=identity_dict,
    )


def _build_s0_and_thermal(
    options: PipelineOptions,
) -> tuple[
    tuple[Placa, ...],
    tuple[dict[str, float | int | str], ...],
    tuple[ThermalParameters, ...],
]:
    plates_list: list[Placa] = []
    preset_faimans: list[FaimanProfile] = []
    for spec in options.modules:
        if isinstance(spec, Placa):
            plates_list.append(spec)
        elif isinstance(spec, PresetPlateInput):
            bundle = build_preset_bundle(spec)
            plates_list.append(bundle.placa)
            preset_faimans.append(bundle.faiman)
        else:
            plates_list.append(build_plate(spec))

    plates = tuple(plates_list)
    c06_plates = tuple(placa_to_c06(item) for item in plates)

    if options.thermal_profiles is not None:
        thermal_params = ThermalSelectionRequest(models=options.thermal_profiles).to_parameters()
    elif len(preset_faimans) == len(options.modules):
        thermal_params = (preset_faimans[0].to_parameters(),)
    else:
        raise _PipelineError(
            stage="S3",
            code="MISSING_THERMAL_PROFILES",
            message=(
                "Explicit thermal_profiles are required unless all S0 modules use PresetPlateInput."
            ),
        )
    return plates, c06_plates, thermal_params


def _resolve_in_memory_weather(weather: object) -> pd.DataFrame | WeatherSeries:
    if weather is None:
        raise _PipelineError(
            stage="S1",
            code="MISSING_WEATHER_INPUT",
            message=(
                "In-memory weather data (DataFrame, WeatherSeries, or record mappings) is required."
            ),
        )
    if isinstance(weather, (Path, str, bytes, bytearray)):
        raise _PipelineError(
            stage="S1",
            code="DISK_IO_FORBIDDEN",
            message=(
                "run_pipeline is in-memory only; pass a DataFrame, WeatherSeries, or record "
                "sequence instead of a file path or raw file string."
            ),
        )
    if isinstance(weather, (pd.DataFrame, WeatherSeries)):
        return weather
    if isinstance(weather, Sequence):
        rows = list(weather)
        if not rows or not all(isinstance(row, Mapping) for row in rows):
            raise _PipelineError(
                stage="S1",
                code="INVALID_WEATHER_INPUT",
                message="Weather sequence must be a non-empty sequence of record mappings.",
            )
        return pd.DataFrame([dict(row) for row in rows])
    raise _PipelineError(
        stage="S1",
        code="INVALID_WEATHER_INPUT",
        message=f"Unsupported in-memory weather input type: {type(weather).__name__}",
    )


def _resolve_in_memory_book(
    book: object,
    *,
    stage: PipelineStage,
    info_sheet_name: str,
    module_identity: str | None,
    expected_sha256: str | None,
) -> LoadedMeasurementBook:
    if book is None:
        raise _PipelineError(
            stage=stage,
            code="MISSING_MEASUREMENT_BOOK",
            message=f"{stage} requires an in-memory LoadedMeasurementBook or .xlsx bytes.",
        )
    if isinstance(book, (Path, str)):
        raise _PipelineError(
            stage=stage,
            code="DISK_IO_FORBIDDEN",
            message=(
                "run_pipeline is in-memory only; pass LoadedMeasurementBook or .xlsx bytes "
                "instead of a file path."
            ),
        )
    if isinstance(book, LoadedMeasurementBook):
        return book
    if isinstance(book, (bytes, bytearray)):
        return load_measurement_book_bytes(
            bytes(book),
            info_sheet_name=info_sheet_name,
            module_identity=module_identity,
            expected_sha256=expected_sha256,
        )
    raise _PipelineError(
        stage=stage,
        code="INVALID_MEASUREMENT_BOOK",
        message=f"Unsupported measurement_book type: {type(book).__name__}",
    )


def _filter_electrical_for_summary_year(
    electrical: AnnualElectricalResult,
    summary_year: int,
) -> AnnualElectricalResult:
    """Slice S4 electrical frames to one SY year for S5/PE without mutating S4."""
    available_years = sorted({int(year) for year in electrical.primary.frame["Year"].unique()})
    if summary_year not in available_years:
        raise _PipelineError(
            stage="S5",
            code="INVALID_SUMMARY_YEAR",
            message=(
                f"Requested summary_year={summary_year} is not available in S4 years "
                f"{available_years}."
            ),
        )
    filtered_modules: list[ModuleAnnualElectricalSeries] = []
    for mod in electrical.modules:
        year_frame = mod.frame.loc[mod.frame["Year"] == summary_year].copy(deep=True)
        if year_frame.empty:
            raise _PipelineError(
                stage="S5",
                code="INVALID_SUMMARY_YEAR",
                message=(
                    f"No S4 rows remain for module slot {mod.module_slot} "
                    f"with summary_year={summary_year}."
                ),
            )
        filtered_modules.append(
            ModuleAnnualElectricalSeries(
                module_slot=mod.module_slot,
                combination=mod.combination,
                placa=mod.placa,
                fit_parameters=mod.fit_parameters,
                frame=year_frame,
            )
        )
    return AnnualElectricalResult(
        combination=electrical.combination,
        modules=tuple(filtered_modules),
    )


def _run_s6_iv(
    req: PipelineRequest,
    plates: tuple[Placa, ...],
    electrical: AnnualElectricalResult,
    summary: AnnualSummaryResult,
) -> PEIVResult | VEIVResult | CIIVResult:
    options = req.options
    if options.iv_method == "module_iv":
        simulate_module_iv(
            OperatingCondition(1000.0, 25.0),
            model_id=options.module_iv_model_id or "unimplemented",
        )
        raise AssertionError("simulate_module_iv must raise SimulationUnavailable")

    if options.iv_method == "PE":
        if len(plates) == 2:
            if summary.secondary is None:
                raise _PipelineError(
                    stage="S6",
                    code="MISSING_SECONDARY_SUMMARY",
                    message="2-module PE requires secondary summary conditions.",
                )
            return calculate_pe_iv(
                plates[0],
                summary.resume,
                second_placa=plates[1],
                second_conditions=summary.resume2,
            )
        return calculate_pe_iv(plates[0], summary.resume)

    if options.iv_method == "VE":
        grid = req.ve_grid
        if grid is None:
            if not options.ve_use_default_grid:
                raise _PipelineError(
                    stage="S6",
                    code="MISSING_VE_GRID",
                    message=(
                        "VE I-V calculation requires ve_grid or explicit ve_use_default_grid=True."
                    ),
                )
            grid = DEFAULT_VE_GRID
        if len(plates) == 2:
            return calculate_ve_iv(
                plates[0],
                grid,
                gamma_pmp_percent_per_c=options.ve_gamma_pmp_percent_per_c,
                second_placa=plates[1],
                second_gamma_pmp_percent_per_c=options.ve_second_gamma_pmp_percent_per_c,
            )
        return calculate_ve_iv(
            plates[0],
            grid,
            gamma_pmp_percent_per_c=options.ve_gamma_pmp_percent_per_c,
        )

    if options.ci_irradiance_w_m2 is None or options.ci_temperature_c is None:
        raise _PipelineError(
            stage="S6",
            code="MISSING_CI_INPUTS",
            message="S6 CI requires explicit ci_irradiance_w_m2 and ci_temperature_c.",
        )
    book = _resolve_in_memory_book(
        req.measurement_book,
        stage="S6",
        info_sheet_name=req.ci_info_sheet_name,
        module_identity=req.ci_workbook_module_identity,
        expected_sha256=req.ci_expected_sha256,
    )
    if len(plates) == 2:
        if electrical.secondary is None:
            raise _PipelineError(
                stage="S6",
                code="MISSING_SECONDARY_ELECTRICAL",
                message="2-module CI requires secondary annual electrical series.",
            )
        return calculate_ci_iv(
            plates[0],
            measurement_irradiance_w_m2=options.ci_irradiance_w_m2,
            measurement_temperature_c=options.ci_temperature_c,
            measurement_book=book,
            correction_enabled=options.ci_correction_enabled,
            validate_identity=options.ci_validate_identity,
            plate_identity=options.ci_plate_identity,
            require_explicit_identity=options.ci_require_explicit_identity,
            user_confirmation=options.ci_user_confirmation,
            second_placa=plates[1],
            second_annual_series=electrical.secondary.frame,
            second_measured_curve=req.ci_second_measured_curve,
            second_selection=options.ci_second_selection,
        )
    return calculate_ci_iv(
        plates[0],
        measurement_irradiance_w_m2=options.ci_irradiance_w_m2,
        measurement_temperature_c=options.ci_temperature_c,
        measurement_book=book,
        correction_enabled=options.ci_correction_enabled,
        validate_identity=options.ci_validate_identity,
        plate_identity=options.ci_plate_identity,
        require_explicit_identity=options.ci_require_explicit_identity,
        user_confirmation=options.ci_user_confirmation,
    )


def _run_s7_correction(
    req: PipelineRequest,
    plates: tuple[Placa, ...],
) -> S7PipelineResult:
    s7_opts = req.options.s7
    assert s7_opts is not None
    if s7_opts.module_slot > len(plates):
        raise _PipelineError(
            stage="S7",
            code="INVALID_S7_MODULE_SLOT",
            message=(
                f"S7 module_slot={s7_opts.module_slot} requested, "
                f"but only {len(plates)} module(s) configured."
            ),
        )
    target_placa = plates[s7_opts.module_slot - 1]
    book = _resolve_in_memory_book(
        req.measurement_book,
        stage="S7",
        info_sheet_name=s7_opts.info_sheet_name,
        module_identity=s7_opts.workbook_module_identity,
        expected_sha256=s7_opts.expected_sha256,
    )
    chain = prepare_correction_chain(
        target_placa,
        measurement_book=book,
        validate_identity=s7_opts.validate_identity,
        plate_identity=s7_opts.plate_identity,
        require_explicit_identity=s7_opts.require_explicit_identity,
        user_confirmation=s7_opts.user_confirmation,
    )
    correction = run_correction(
        chain=chain,
        method=s7_opts.method,
        measurement_mode=s7_opts.measurement_mode,
        analysis_action=s7_opts.analysis_action,
        representative_curve=s7_opts.representative_curve,
        reference_irradiance_w_m2=s7_opts.reference_irradiance_w_m2,
        reference_temperature_c=s7_opts.reference_temperature_c,
    )
    table_sel = (
        correction.select_table(s7_opts.table_selection)
        if s7_opts.table_selection is not None
        else None
    )
    bootstrap = (
        run_bootstrap(correction, seed=s7_opts.bootstrap_seed)
        if correction.representative_curve.enabled
        else None
    )
    return S7PipelineResult(
        chain=chain,
        correction=correction,
        table_selection=table_sel,
        bootstrap=bootstrap,
        identity_validation=chain.identity_validation,
    )


def run_pipeline(request: PipelineRequest | Mapping[str, Any]) -> PipelineResult:
    """Offline, in-memory S0-S7 end-to-end use case without Dash, disk I/O, or HTTP."""
    try:
        req = (
            request
            if isinstance(request, PipelineRequest)
            else PipelineRequest.model_validate(request)
        )
    except ValidationError as exc:
        return _failure_result(
            _PipelineError(
                stage="input",
                code="ValidationError",
                message=str(exc),
                exception_type="ValidationError",
            )
        )

    options = req.options
    executed: list[PipelineStage] = []
    plates: tuple[Placa, ...] = ()
    c06_plates: tuple[dict[str, float | int | str], ...] = ()
    weather_frame: pd.DataFrame | None = None
    poa_frame: pd.DataFrame | None = None
    thermal_frame: pd.DataFrame | None = None
    electrical: AnnualElectricalResult | None = None
    summary: AnnualSummaryResult | None = None
    iv_result: PEIVResult | VEIVResult | CIIVResult | None = None
    s7_result: S7PipelineResult | None = None
    current_stage: PipelineStage = "S0"

    try:
        plates, c06_plates, thermal_params = _build_s0_and_thermal(options)
        executed.append("S0")

        current_stage = "S1"
        weather_source = _resolve_in_memory_weather(req.weather)
        weather_frame = (
            validate_tmy_weather(weather_source)
            if options.weather_mode == "tmy"
            else validate_sy_weather(
                weather_source,
                interval_minutes=options.sy_interval_minutes,
            )
        )
        executed.append("S1")

        current_stage = "S2"
        poa_frame = calculate_poa(
            weather_frame,
            options.latitude_deg,
            options.longitude_deg,
            tilt=options.tilt_deg,
            azimuth=options.azimuth_deg,
        )
        executed.append("S2")

        current_stage = "S3"
        thermal_frame = calculate_thermal_series(poa_frame, thermal_params)
        executed.append("S3")

        current_stage = "S4"
        electrical = calculate_electrical_series(
            thermal_frame,
            plates,
            combination=options.electrical_combination,
        )
        executed.append("S4")

        current_stage = "S5"
        summary_electrical = (
            _filter_electrical_for_summary_year(electrical, options.summary_year)
            if options.summary_year is not None
            else electrical
        )
        summary = build_summary(
            summary_electrical,
            combination=options.summary_combination,
            months=options.summary_months,
            drop_zeros=options.summary_drop_zeros,
        )
        executed.append("S5")

        current_stage = "S6"
        iv_result = _run_s6_iv(req, plates, summary_electrical, summary)
        executed.append("S6")

        if options.s7 is not None and options.s7.enabled:
            current_stage = "S7"
            s7_result = _run_s7_correction(req, plates)
            executed.append("S7")
    except _PipelineError as err:
        return _failure_result(
            err,
            options=options,
            executed_stages=tuple(executed),
            plates=plates,
            plates_c06=c06_plates,
            weather_frame=weather_frame,
            poa_frame=poa_frame,
            thermal_frame=thermal_frame,
            electrical=electrical,
            summary=summary,
            iv=iv_result,
        )
    except (
        ValidationError,
        WeatherValidationError,
        PoaValidationError,
        ThermalValidationError,
        ElectricalValidationError,
        SummaryValidationError,
        IVError,
        MeasurementBookError,
        CorrectionError,
        SimulationUnavailable,
        IVCorrectionUnavailableError,
        RepresentativeCurveUnavailableError,
        NotImplementedError,
        ValueError,
    ) as exc:
        return _failure_result(
            _domain_error_to_pipeline_error(current_stage, exc),
            options=options,
            executed_stages=tuple(executed),
            plates=plates,
            plates_c06=c06_plates,
            weather_frame=weather_frame,
            poa_frame=poa_frame,
            thermal_frame=thermal_frame,
            electrical=electrical,
            summary=summary,
            iv=iv_result,
        )

    return PipelineResult(
        ok=True,
        status="ok",
        error=None,
        options=options,
        executed_stages=tuple(executed),
        plates=plates,
        plates_c06=c06_plates,
        weather_frame=weather_frame,
        poa_frame=poa_frame,
        thermal_frame=thermal_frame,
        electrical=electrical,
        summary=summary,
        iv=iv_result,
        s7=s7_result,
    )


def health() -> HealthResponse:
    """Process liveness only; no claim about scientific readiness or upstream services."""
    return HealthResponse(version=__version__)


def capabilities() -> CapabilityResponse:
    return CapabilityResponse()


def request_thermal(request: ThermalRequest) -> ThermalResponse:
    """Validated offline thermal point use case; no annual/weather inference."""
    points, parameters = request.to_calculation_inputs()
    return ThermalResponse.from_result(calculate_thermal(points, parameters))


def request_module_iv(request: ModuleIVRequest) -> None:
    simulate_module_iv(
        OperatingCondition(
            request.operating_point.effective_irradiance_w_m2,
            request.operating_point.cell_temperature_c,
        ),
        model_id=request.model_id,
    )


def reproduce_legacy_iv(request: LegacyIVRequest) -> LegacyIVResponse:
    """Directly callable compatibility use case; no files or HTTP are needed."""
    source = request.module
    module = LegacyModuleParameters(
        source.v_mp_v,
        source.i_mp_a,
        source.v_oc_v,
        source.i_sc_a,
        source.alpha_sc_percent_per_c,
        source.beta_voc_percent_per_c,
        source.gamma_pmp_percent_per_c,
        source.cells_in_series,
    )
    fit = fit_legacy_iv(module)
    results = []
    records: list[list[str | float]] = []
    for case in request.cases:
        result = solve_legacy_iv(
            module,
            fit,
            LegacyCondition(
                case.condition_id,
                case.effective_irradiance_w_m2,
                case.cell_temperature_c,
                (
                    case.comparison_i_sc_a,
                    case.comparison_v_oc_v,
                    case.comparison_i_mp_a,
                    case.comparison_v_mp_v,
                    case.comparison_p_mp_w,
                ),
            ),
        )
        results.append(
            LegacyIVCaseResult(
                condition_id=result.condition_id,
                desoto_parameters=result.parameters,
                desoto_inputs=result.translation_inputs,
                singlediode=result.metrics,
                voltage_v=list(result.voltage_v),
                current_a=list(result.current_a),
            )
        )
        records.append([result.condition_id, *result.error_row])
    return LegacyIVResponse(
        supplied_module=source,
        supplied_cases=request.cases,
        source_record=request.source_record,
        effective_assumptions={
            "cell_type": "monoSi",
            "reference_temperature_c": 25,
            "reference_irradiance_w_m2": 1000,
            "EgRef_eV": 1.121,
            "dEgdT_per_k": -0.0002677,
            "grid_points": 100,
            "solver": "lambertw",
            "desoto_alpha_sc_legacy_raw": source.alpha_sc_percent_per_c,
            "desoto_alpha_interpretation": "Legacy raw percent number passed as A/°C",
            "cec_adjust_usage": "Returned for provenance; ignored by legacy De Soto translation",
        },
        fit_parameters=fit,
        fit_inputs=legacy_fit_inputs(module),
        cases=results,
        table_columns=list(TABLE_COLUMNS),
        table_records=records,
    )
