"""Provisional external contracts; successful parsing is only schema validation."""

from pathlib import PurePosixPath
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_validator,
    model_validator,
)

NonEmpty = Annotated[str, Field(min_length=1, pattern=r"\S")]
Sha256 = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class BoundaryModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Site(BoundaryModel):
    latitude_deg: float = Field(ge=-90, le=90)
    longitude_deg: float = Field(ge=-180, le=180)
    timezone: NonEmpty = Field(description="IANA zone; no inferred current UTC offset")

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as error:
            raise ValueError("Use an installed IANA timezone") from error
        return value


class SourceRecord(BoundaryModel):
    source_id: NonEmpty
    snapshot_sha256: Sha256
    record_id: NonEmpty


class ManualModule(BoundaryModel):
    kind: Literal["manual"]
    name: NonEmpty
    cell_type: Literal["monoSi", "multiSi", "polySi", "cis", "cigs", "cdte", "amorphous"]
    cells_in_series: int = Field(gt=0, strict=True)
    v_mp_v: float = Field(gt=0)
    i_mp_a: float = Field(gt=0)
    v_oc_v: float = Field(gt=0)
    i_sc_a: float = Field(gt=0)
    alpha_sc_a_per_c: float = Field(description="Absolute Isc temperature coefficient, A/°C")
    beta_voc_v_per_c: float = Field(description="Absolute Voc temperature coefficient, V/°C")
    gamma_pmp_percent_per_c: float = Field(description="Pmp coefficient, percent/°C, not Vmp")
    reference_irradiance_w_m2: float = Field(gt=0)
    reference_cell_temperature_c: float = Field(gt=-273.15)
    source_record: SourceRecord | None = None

    @model_validator(mode="after")
    def ordered_nameplate_points(self) -> "ManualModule":
        if self.v_mp_v >= self.v_oc_v or self.i_mp_a >= self.i_sc_a:
            raise ValueError("MPP voltage/current must be below open/short circuit values")
        return self


class CatalogModule(BoundaryModel):
    kind: Literal["catalog"]
    source_record: SourceRecord


class OperatingPoint(BoundaryModel):
    effective_irradiance_w_m2: float = Field(ge=0, description="Effective in-plane irradiance")
    cell_temperature_c: float = Field(gt=-273.15, description="Cell, not ambient temperature")


class ModuleIVRequest(BoundaryModel):
    """Reserved point-simulation boundary; no model is implemented yet."""

    site: Site
    module: Annotated[ManualModule | CatalogModule, Field(discriminator="kind")]
    operating_point: OperatingPoint
    model_id: NonEmpty = Field(description="Explicit versioned selection; no production default")
    # Measurements are intentionally absent: optional future evaluation is a separate use case.


class HealthResponse(BoundaryModel):
    status: Literal["ok"] = "ok"
    service: Literal["sunergy"] = "sunergy"
    version: str


class CapabilityResponse(BoundaryModel):
    module_iv: Literal["not_implemented"] = "not_implemented"
    legacy_reproduction: Literal["partial_iv_r_and_thermal"] = "partial_iv_r_and_thermal"
    compatibility_models: list[str] = Field(
        default_factory=lambda: ["legacy-iv-r-v1", "legacy-faiman-v1", "legacy-noct-v1"]
    )
    scientific_verification: Literal["incomplete_mpp_target_unmet"] = "incomplete_mpp_target_unmet"
    measurement_comparison: Literal["not_implemented"] = "not_implemented"
    calibration: Literal["not_implemented"] = "not_implemented"


class UnavailableResponse(BoundaryModel):
    code: Literal["module_iv_not_implemented"] = "module_iv_not_implemented"
    message: str = "Module I–V simulation awaits independent legacy capture and implementation."


CellType = Literal["monoSi", "multiSi", "polySi", "cis", "cigs", "cdte", "amorphous"]

PLACA_LEGACY_KEYS: tuple[str, ...] = (
    "Pmax",
    "Vmax60",
    "Imax",
    "Voc",
    "Isc",
    "alpha",
    "beta",
    "deltha",
    "cells_in_series",
    "temp_ref",
    "cell_type",
    "A",
    "Boltzmann",
    "Elementary_charge",
)

WEATHER_CAPTURE_COLUMNS: tuple[str, ...] = (
    "Year",
    "Month",
    "Day",
    "Hour",
    "Minute",
    "temp_air",
    "temp_dew",
    "dhi",
    "dni",
    "ghi",
    "albedo",
    "pressure",
    "wind_direction",
    "wind_speed",
    "Poa_global",
    "Poa_direct",
    "Poa_diffuse",
    "Poa_sky_diffuse",
    "Poa_ground_diffuse",
    "TFeinman",
)

ANNUAL_CAPTURE_COLUMNS: tuple[str, ...] = (
    "Time",
    "Poa_global",
    "Year",
    "Month",
    "Gamma_F",
    "Isc0_F",
    "Voc_F",
    "Imax_F",
    "Vmax_F",
    "Pmax_F",
    "T_Feinman",
    "AF",
)

PENDING_MEASUREMENT_BOOK_FIELDS: tuple[str, ...] = (
    "info_rows",
    "curve_sheets",
    "column_dtypes",
    "units_and_sensors",
)


class Placa(BoundaryModel):
    """Effective legacy S0 nameplate (14 C-06 keys plus optional UI NOCT).

    Anchored to legacy Placa_Prueba/Placa_D1/Placa_D2 (Input_File_DIV_Mac_Informe.py:982-1057)
    and the NOCT_In default (43 degC, Input_File_DIV_Mac_Informe.py:752). Temperature
    coefficients enter in %/degC as in the legacy UI; downstream calculation owns conversion.
    """

    p_max_w: float = Field(gt=0, description="Nameplate maximum power, W (legacy key 'Pmax')")
    v_mp_v: float = Field(gt=0, description="MPP voltage, V (legacy key 'Vmax60')")
    i_mp_a: float = Field(gt=0, description="MPP current, A (legacy key 'Imax')")
    v_oc_v: float = Field(gt=0, description="Open-circuit voltage, V (legacy key 'Voc')")
    i_sc_a: float = Field(gt=0, description="Short-circuit current, A (legacy key 'Isc')")
    alpha_sc_percent_per_c: float = Field(
        ge=-1.0,
        le=1.0,
        description=(
            "Isc temperature coefficient in %/degC as entered in legacy UI (legacy key 'alpha'; "
            "legacy PE converts to A/degC via (alpha/100)*Isc for fit_cec_sam, divides by 100 "
            "for Isc0/Imax, and passes raw %/degC to calcparams_desoto). Bounded to [-1.0, 1.0] "
            "%/degC: PV cells (c-Si ~+0.01 to +0.10 %/degC, thin-film within +-0.2 %/degC) lie "
            "well inside +-1 %/degC; larger magnitudes violate bandgap-narrowing Isc physics"
        ),
    )
    beta_voc_percent_per_c: float = Field(
        ge=-1.0,
        le=1.0,
        description=(
            "Voc temperature coefficient in %/degC as entered in legacy UI (legacy key 'beta'; "
            "legacy PE converts to V/degC via (beta/100)*Voc for fit_cec_sam and divides by 100 "
            "for Voc60). Bounded to [-1.0, 1.0] %/degC: PV cells (c-Si ~-0.25 to -0.45 %/degC, "
            "thin-film ~-0.2 to -0.4 %/degC) lie inside +-1 %/degC; |beta| > 1 %/degC implies "
            ">100 % Voc shift over 100 degC"
        ),
    )
    gamma_pmp_percent_per_c: float = Field(
        ge=-1.0,
        le=1.0,
        description=(
            "Pmp temperature coefficient in %/degC as entered in legacy UI under label Gamma "
            "(legacy key 'deltha'; legacy PE passes raw %/degC to fit_cec_sam and divides by "
            "100 for Vmax60). Bounded to [-1.0, 1.0] %/degC: PV cells (c-Si and thin-film "
            "typically -0.15 to -0.55 %/degC) lie inside +-1 %/degC; |gamma| > 1 %/degC implies "
            ">100 % Pmp shift over 100 degC"
        ),
    )
    cells_in_series: int = Field(
        gt=0,
        strict=True,
        description="Number of cells in series, count (legacy key 'cells_in_series')",
    )
    temp_ref_c: float = Field(
        gt=-273.15,
        description=(
            "Reference cell temperature, degC (legacy key 'temp_ref'; note legacy CEC mode "
            "places Average NOCT here)"
        ),
    )
    cell_type: CellType = Field(description="Cell technology identifier (legacy key 'cell_type')")
    area_m2: float = Field(
        default=1.33,
        gt=0,
        description="Module area, m2 (legacy key 'A'; hardcoded to 1.33 in legacy S0 builders)",
    )
    boltzmann_j_per_k: float = Field(
        default=1.380649e-23,
        gt=0,
        description="Boltzmann constant, J/K (legacy key 'Boltzmann'; scipy.constants.Boltzmann)",
    )
    elementary_charge_c: float = Field(
        default=1.602176634e-19,
        gt=0,
        description=(
            "Elementary charge, C (legacy key 'Elementary_charge'; "
            "scipy.constants.elementary_charge)"
        ),
    )
    noct_c: float | None = Field(
        default=None,
        gt=20,
        description=(
            "Nominal operating cell temperature, degC (legacy UI NOCT_In default 43.0; "
            "outside the 14-key C-06 dict)"
        ),
    )

    @field_validator("cells_in_series", mode="before")
    @classmethod
    def normalize_integral_float_cells(cls, value: object) -> object:
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value

    @model_validator(mode="after")
    def ordered_nameplate_points(self) -> "Placa":
        if self.v_mp_v >= self.v_oc_v or self.i_mp_a >= self.i_sc_a:
            raise ValueError("MPP voltage/current must be below open/short circuit values")
        return self


class WeatherRecord(BoundaryModel):
    """Single S1-S3 row anchored to g_2019_8760.csv (index 'Time' + 20 captured columns)."""

    Time: AwareDatetime = Field(
        description=(
            "Timezone-aware timestamp index (unnamed leading column '' in g_2019_8760.csv, "
            "normalized to 'Time')"
        )
    )
    Year: int = Field(
        ge=1900,
        le=2200,
        strict=True,
        description="Source meteorological record year (varies by month in TMY)",
    )
    Month: int = Field(ge=1, le=12, strict=True, description="Calendar month, 1-12")
    Day: int = Field(ge=1, le=31, strict=True, description="Day of month, 1-31")
    Hour: int = Field(ge=0, le=23, strict=True, description="Hour of day, 0-23")
    Minute: int = Field(ge=0, le=59, strict=True, description="Minute of hour, 0-59")
    temp_air: float = Field(gt=-273.15, description="Ambient dry-bulb air temperature, degC")
    temp_dew: float = Field(gt=-273.15, description="Dew-point temperature, degC")
    dhi: float = Field(ge=0, description="Diffuse horizontal irradiance, W/m2")
    dni: float = Field(ge=0, description="Direct normal irradiance, W/m2")
    ghi: float = Field(ge=0, description="Global horizontal irradiance, W/m2")
    albedo: float = Field(ge=0, le=1, description="Surface albedo, dimensionless [0, 1]")
    pressure: float = Field(gt=0, description="Surface atmospheric pressure, mbar (hPa)")
    wind_direction: float = Field(ge=0, le=360, description="Wind direction, deg [0, 360]")
    wind_speed: float = Field(ge=0, description="Wind speed, m/s")
    Poa_global: float = Field(ge=0, description="Total plane-of-array irradiance, W/m2")
    Poa_direct: float = Field(ge=0, description="Beam/direct plane-of-array irradiance, W/m2")
    Poa_diffuse: float = Field(ge=0, description="Total diffuse plane-of-array irradiance, W/m2")
    Poa_sky_diffuse: float = Field(ge=0, description="Sky diffuse plane-of-array irradiance, W/m2")
    Poa_ground_diffuse: float = Field(
        ge=0, description="Ground-reflected diffuse plane-of-array irradiance, W/m2"
    )
    TFeinman: float = Field(
        gt=-273.15, description="Legacy S3 Faiman cell temperature, degC (g_2019_8760.csv)"
    )

    @model_validator(mode="after")
    def date_components_match_time(self) -> "WeatherRecord":
        expected = (
            self.Time.year,
            self.Time.month,
            self.Time.day,
            self.Time.hour,
            self.Time.minute,
        )
        if (self.Year, self.Month, self.Day, self.Hour, self.Minute) != expected:
            raise ValueError("Year/Month/Day/Hour/Minute must match Time timestamp components")
        return self


class WeatherSeries(BoundaryModel):
    """S1-S3 climate, POA, and Faiman cell-temperature series anchored to g_2019_8760.csv.

    Distinct from AnnualSeries (S4). Only columns present in the real MVP capture exist here;
    uncaptured thermal columns (Tsandia, NOCT) are intentionally omitted until captured.
    """

    records: tuple[WeatherRecord, ...] = Field(
        min_length=1,
        description="Ordered S1-S3 records carrying exact g_2019_8760.csv columns",
    )

    @model_validator(mode="after")
    def coherent_timeline(self) -> "WeatherSeries":
        if len({record.Time for record in self.records}) != len(self.records):
            raise ValueError("WeatherSeries timestamps must be unique")
        if len({record.Time.utcoffset() for record in self.records}) != 1:
            raise ValueError("WeatherSeries records must share a single UTC offset")
        return self


class AnnualRecord(BoundaryModel):
    """Single S4 electrical parameter row anchored to PE_2019_8760.csv (12 captured columns)."""

    Time: AwareDatetime = Field(
        description="Timezone-aware timestamp index ('Time' column in PE_2019_8760.csv)"
    )
    Poa_global: float = Field(
        ge=0, description="Total plane-of-array irradiance carried from S2/S3, W/m2"
    )
    Year: int = Field(
        ge=1900,
        le=2200,
        strict=True,
        description="Source meteorological record year (varies by month in TMY)",
    )
    Month: int = Field(ge=1, le=12, strict=True, description="Calendar month, 1-12")
    Gamma_F: float = Field(
        gt=0,
        description=(
            "Captured S4 value from PE_2019_8760.csv preserved as-is for Part I reproduction "
            "(AF * k_B * (T_Feinman + 273.15) / q). Dimensional discrepancy: NOT in V — legacy "
            "stores nNsVth in V under AF (legacy/Input_File_DIV_Mac_Informe.py:1409) and "
            "multiplies by k_B*T/q in V (legacy/Input_File_DIV_Mac_Informe.py:1488), yielding V^2 "
            "(see docs/assumptions.md:162). Fixing this legacy defect belongs to Part II."
        ),
    )
    Isc0_F: float = Field(ge=0, description="Short-circuit current under Faiman temperature, A")
    Voc_F: float = Field(ge=0, description="Open-circuit voltage under Faiman temperature, V")
    Imax_F: float = Field(ge=0, description="MPP current under Faiman temperature, A")
    Vmax_F: float = Field(ge=0, description="MPP voltage under Faiman temperature, V")
    Pmax_F: float = Field(ge=0, description="Maximum power (Vmax_F * Imax_F), W")
    T_Feinman: float = Field(
        gt=-273.15,
        description="Faiman cell temperature in S4, degC (underscored in PE_2019_8760.csv)",
    )
    AF: float = Field(
        gt=0, description="De Soto modified ideality factor product nNsVth under Faiman, V"
    )

    @model_validator(mode="after")
    def date_components_match_time(self) -> "AnnualRecord":
        if (self.Year, self.Month) != (self.Time.year, self.Time.month):
            raise ValueError("Year/Month must match Time timestamp components")
        return self


class AnnualSeries(BoundaryModel):
    """S4 annual electrical parameter series anchored to PE_2019_8760.csv.

    Distinct from WeatherSeries (S1-S3). Only Faiman columns present in the real MVP capture
    exist here; uncaptured Sandia/NOCT electrical columns are intentionally omitted until captured.
    """

    records: tuple[AnnualRecord, ...] = Field(
        min_length=1,
        description="Ordered S4 electrical records carrying exact PE_2019_8760.csv columns",
    )

    @model_validator(mode="after")
    def coherent_timeline(self) -> "AnnualSeries":
        if len({record.Time for record in self.records}) != len(self.records):
            raise ValueError("AnnualSeries timestamps must be unique")
        if len({record.Time.utcoffset() for record in self.records}) != 1:
            raise ValueError("AnnualSeries records must share a single UTC offset")
        return self


class MeasurementBook(BoundaryModel):
    """S7 measurement Excel workbook contract — UNVALIDATED AGAINST CAPTURE.

    No captured measurement .xlsx exists in tests/fixtures/ (measurement_snapshot is null in
    tests/fixtures/legacy/mvp/meta.json; see Q-03 in docs/mapas/discrepancias.md). Workbook data
    fields stay explicitly pending until an independent S7 capture verifies sheet layouts, column
    names, units, and dtypes.
    """

    capture_validation_status: Literal["unvalidated_against_capture"] = (
        "unvalidated_against_capture"
    )
    source_record: SourceRecord | None = Field(
        default=None,
        description=(
            "Pending S7 capture: immutable snapshot hash and provenance for original .xlsx bytes"
        ),
    )
    info_sheet_name: NonEmpty = Field(
        default="Info",
        description=(
            "Pending S7 capture confirmation: legacy S7 reads 'Info' by name "
            "(Input_File_DIV_Mac_Informe.py:5700, 5893)"
        ),
    )
    module_identity: NonEmpty | None = Field(
        default=None,
        description=(
            "Pending S7 capture (R-04): explicit module identity linking the workbook to a Placa; "
            "absent in legacy Uploaded_.xlsx"
        ),
    )
    sheet_names: tuple[NonEmpty, ...] | None = Field(
        default=None,
        description=(
            "Pending S7 capture (R-03/Q-03): workbook sheet names; ordering and schema unverified "
            "against a real .xlsx artifact"
        ),
    )
    pending_fields: tuple[NonEmpty, ...] = Field(
        default=PENDING_MEASUREMENT_BOOK_FIELDS,
        min_length=1,
        description=(
            "Workbook data fields withheld until an independent S7 .xlsx capture verifies exact "
            "sheet structure, column names, units, and dtypes"
        ),
    )

    @model_validator(mode="after")
    def coherent_pending_workbook(self) -> "MeasurementBook":
        if self.sheet_names is not None:
            if len(set(self.sheet_names)) != len(self.sheet_names):
                raise ValueError("Workbook sheet names must be unique")
            if self.info_sheet_name not in self.sheet_names:
                raise ValueError("Workbook sheet_names must include info_sheet_name")
        if not set(PENDING_MEASUREMENT_BOOK_FIELDS).issubset(set(self.pending_fields)):
            raise ValueError(
                "MeasurementBook cannot drop pending_fields while unvalidated_against_capture"
            )
        return self


class AssetOrigin(BoundaryModel):
    """Source path and acquisition timestamp for a static repository asset."""

    path: NonEmpty = Field(description="Original source path from which the asset was acquired")
    date: AwareDatetime = Field(description="Timezone-aware acquisition/copy timestamp")
    original_mtime_utc: AwareDatetime | None = None
    workbook_created_utc: AwareDatetime | None = None
    workbook_modified_utc: AwareDatetime | None = None
    copy_method: NonEmpty | None = None


class AssetManifest(BoundaryModel):
    """Strict provenance contract for a static non-capture repository asset."""

    kind: Literal["asset"]
    asset_id: NonEmpty
    path: NonEmpty | None = None
    sha256: Sha256
    bytes: int = Field(gt=0, strict=True)
    origin: AssetOrigin
    description: NonEmpty
    consumer: NonEmpty
    review_status: NonEmpty
    task: NonEmpty | None = None
    shape: dict[str, JsonValue] | None = None
    legacy_anchors: list[NonEmpty] | None = None

    @field_validator("path")
    @classmethod
    def contained_asset_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
            raise ValueError("Asset path must be a contained portable relative path")
        return value
