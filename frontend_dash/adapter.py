"""Backend adapter for the F3-002 Dash frontend.

Delegates all plate construction, CEC catalog loading/filtering, weather/workbook
validation, and backend capability/pipeline calls to ``sunergy.*`` without
embedding scientific, thermal, or electrical arithmetic.
"""

from __future__ import annotations

import base64
import binascii
import csv
import io
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Final, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from sunergy import application, iv, measurements, nsrdb, plate, weather
from sunergy.contracts import AssetManifest, BoundaryModel, NonEmpty, Placa, WeatherSeries
from sunergy.electrical import ElectricalCombinationKey, resolve_combination
from sunergy.iv import CIIVResult, PEIVResult, VEIVResult
from sunergy.plate import CecCatalogLoadResult, CecCatalogRow, PresetPlateInput
from sunergy.thermal_contracts import (
    FaimanProfile,
    NoctProfile,
    SandiaProfile,
    ThermalProfile,
    ThermalSelectionRequest,
)

MODE_PRESET: Final[str] = "preset"
MODE_MANUAL: Final[str] = "manual"
MODE_CEC: Final[str] = "cec"

POA_MODE_AUTO: Final[str] = "Pos_i"
POA_MODE_EXPLICIT: Final[str] = "Pos_e"

DEFAULT_SITE: Final[dict[str, float]] = {
    "latitude_deg": 18.84045,
    "longitude_deg": -99.23625,
}
DEFAULT_POA_ORIENTATION: Final[dict[str, Any]] = {
    "mode": POA_MODE_AUTO,
    "tilt_deg": 18.84045,
    "azimuth_deg": 180.0,
}
DEFAULT_FAIMAN_U0_W_M2_K: Final[float] = 25.0
DEFAULT_FAIMAN_U1_W_M2_K_PER_M_S: Final[float] = 6.84
DEFAULT_SANDIA_MOUNTING: Final[Literal[1, 2, 3, 4]] = 1
DEFAULT_NOCT_C: Final[float] = 43.0

CELL_TYPE_OPTIONS: Final[tuple[str, ...]] = (
    "monoSi",
    "multiSi",
    "polySi",
    "cis",
    "cigs",
    "cdte",
    "amorphous",
)
WEATHER_SOURCE_NSRDB: Final[str] = "nsrdb"
WEATHER_SOURCE_CSV: Final[str] = "csv"
SY_INTERVAL_OPTIONS: Final[tuple[int, ...]] = weather.SY_ALLOWED_INTERVALS_MIN
NSRDB_SY_INTERVAL_OPTIONS: Final[tuple[int, ...]] = nsrdb.SY_NSRDB_ALLOWED_INTERVALS_MIN
NSRDB_SY_YEAR_OPTIONS: Final[tuple[int, ...]] = tuple(range(1998, 2025))
SANDIA_MOUNTING_OPTIONS: Final[tuple[tuple[int, str], ...]] = (
    (1, "1 · Glass/glass open-rack"),
    (2, "2 · Glass/glass close-roof"),
    (3, "3 · Glass/polymer open-rack"),
    (4, "4 · Glass/polymer insulated back"),
)
DEFAULT_VE_GRID_ROWS: Final[list[dict[str, float]]] = [
    {"irradiancia": float(g), "temperatura": float(t)} for g, t in iv.DEFAULT_VE_GRID
]
LEGACY_VE_GAMMA_DEFAULT: Final[float] = iv.LEGACY_VE_GAMMA_PMP_PERCENT_PER_C
USER_SAME_MODULE_CONFIRMATION: Final[str] = measurements.USER_SAME_MODULE_CONFIRMATION

_WEATHER_DATE_COLS: Final[set[str]] = set(weather.WEATHER_DATE_COLUMNS)
_WEATHER_REQUIRED_COLS: Final[tuple[str, ...]] = weather.WEATHER_INPUT_COLUMNS
_WEATHER_CAPTURE_COLS: Final[set[str]] = set(weather.WEATHER_CAPTURE_COLUMNS)

_DEFAULT_REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
_CEC_BUNDLE_CACHE: dict[Path, tuple[CecCatalogLoadResult, CecFilterOptions, dict[int, int]]] = {}


class _WeatherInputRowModel(BoundaryModel):
    """Schema and domain boundary for one uploaded S1 weather CSV record."""

    Time: NonEmpty
    Year: int = Field(ge=1900, le=2200, strict=True)
    Month: int = Field(ge=1, le=12, strict=True)
    Day: int = Field(ge=1, le=31, strict=True)
    Hour: int = Field(ge=0, le=23, strict=True)
    Minute: int = Field(ge=0, le=59, strict=True)
    temp_air: float = Field(gt=-273.15)
    temp_dew: float = Field(gt=-273.15)
    dhi: float = Field(ge=0.0)
    dni: float = Field(ge=0.0)
    ghi: float = Field(ge=0.0)
    albedo: float = Field(ge=0.0, le=1.0)
    pressure: float = Field(gt=0.0)
    wind_direction: float = Field(ge=0.0, le=360.0)
    wind_speed: float = Field(ge=0.0)


class PlateViewResult(BoundaryModel):
    """Normalized S0 plate view returned by preset, manual, and CEC builders."""

    ok: bool
    mode: str
    modules: list[dict[str, float | int | str]] = Field(default_factory=list)
    metadata: list[dict[str, str | float | int | None]] = Field(default_factory=list)
    faiman_defaults: dict[str, float] | None = None
    noct_c: float | None = None
    error: str | None = None


class CecFilterOptions(BoundaryModel):
    """Distinct filter options and provenance counts for the loaded CEC catalog."""

    manufacturers: list[str]
    models: list[str]
    p_max_values: list[float]
    total_valid_rows: int
    rejected_rows: int
    thin_film_rejected_count: int
    catalog_sha256: str


class CecCatalogRowView(BoundaryModel):
    """UI-ready projection of a validated ``CecCatalogRow`` with its catalog index."""

    row_index: int
    manufacturer: str
    model_number: str
    nameplate_pmax_w: float
    nameplate_vpmax_v: float
    nameplate_ipmax_a: float
    nameplate_voc_v: float
    nameplate_isc_a: float
    alpha_isc_percent_per_c: float
    beta_voc_percent_per_c: float
    gamma_pmp_percent_per_c: float
    n_s: int
    average_noct_c: float
    technology: str


class BackendStatusView(BoundaryModel):
    """Summary of backend health, capabilities, and F3-001 pipeline availability."""

    health_status: str
    version: str
    module_iv: str
    legacy_reproduction: str
    compatibility_models: list[str]
    f3_001_available: bool
    f3_001_reason: str


class WeatherUploadView(BoundaryModel):
    """Validated in-memory S1 climate payload (from NREL/NSRDB or CSV, no disk fixtures)."""

    ok: bool
    source: Literal["csv", "nsrdb"] = "csv"
    filename: str | None = None
    weather_mode: Literal["tmy", "sy"] = "tmy"
    sy_interval_minutes: int | None = None
    row_count: int = 0
    columns: list[str] = Field(default_factory=list)
    years: list[int] = Field(default_factory=list)
    preview_rows: list[dict[str, Any]] = Field(default_factory=list)
    records: list[dict[str, Any]] = Field(default_factory=list)
    mode_compatible: bool = False
    mode_notice: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class NsrdbDownloadInput(BoundaryModel):
    """Boundary validation for S1 NREL/NSRDB acquisition requests from Dash."""

    latitude_deg: float = Field(ge=-90.0, le=90.0)
    longitude_deg: float = Field(ge=-180.0, le=180.0)
    weather_mode: Literal["tmy", "sy"] = "tmy"
    sy_years: list[int | str] | None = None
    sy_interval_minutes: int | None = None


class MeasuredCurvePayload(BoundaryModel):
    """Serialized measured I-V curve payload for 2-module CI (``IV_CI2``)."""

    sheet_name: NonEmpty
    curve_id: NonEmpty
    volts: list[float] = Field(min_length=1)
    amps: list[float] = Field(min_length=1)
    watts: list[float] = Field(min_length=1)

    @field_validator("volts", "amps", "watts", mode="before")
    @classmethod
    def _reject_bool_elements(cls, value: Any) -> Any:
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
            if any(isinstance(item, bool) for item in value):
                raise ValueError("MeasuredCurvePayload no acepta valores booleanos.")
        return value

    @model_validator(mode="after")
    def _validate_equal_lengths(self) -> MeasuredCurvePayload:
        if not (len(self.volts) == len(self.amps) == len(self.watts)):
            raise ValueError(
                "MeasuredCurvePayload volts, amps y watts deben tener la misma longitud."
            )
        return self


class MeasurementBookUploadView(BoundaryModel):
    """Validated in-memory S6/S7 ``.xlsx`` measurement workbook summary."""

    ok: bool
    filename: str | None = None
    content_b64: str | None = None
    sha256: str | None = None
    byte_length: int = 0
    curve_count: int = 0
    sheet_names: list[str] = Field(default_factory=list)
    curve_sheet_names: list[str] = Field(default_factory=list)
    module_identity: str | None = None
    preview_rows: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None


class PipelineExecutionRequest(BoundaryModel):
    """Validated UI request payload for end-to-end simulation execution."""

    mode: Literal["preset", "manual", "cec"]
    latitude_deg: float = Field(ge=-90, le=90)
    longitude_deg: float = Field(ge=-180, le=180)
    modules: list[dict[str, float | int | str]]
    weather: WeatherSeries | list[dict[str, Any]] | None = None
    weather_mode: Literal["tmy", "sy"] = "tmy"
    sy_interval_minutes: int | None = None
    tilt_deg: float | None = Field(default=None, ge=0, le=180)
    azimuth_deg: float | None = Field(default=None, ge=0, le=360)
    thermal_profiles: list[ThermalProfile] | None = None
    electrical_combination: ElectricalCombinationKey | None = None
    summary_year: int | None = Field(default=None, ge=1900, le=2200)
    summary_months: tuple[int, ...] | None = None
    summary_drop_zeros: bool = True
    iv_method: Literal["PE", "VE", "CI", "module_iv"] = "PE"
    ve_grid: list[dict[str, Any]] | list[tuple[float, float]] | None = None
    ve_use_default_grid: bool = False
    ve_gamma_pmp_percent_per_c: float = LEGACY_VE_GAMMA_DEFAULT
    ve_second_gamma_pmp_percent_per_c: float | None = None
    ci_irradiance_w_m2: float | None = None
    ci_temperature_c: float | None = None
    ci_correction_enabled: bool = False
    ci_validate_identity: bool = True
    ci_plate_identity: str | None = None
    ci_require_explicit_identity: bool = False
    ci_user_confirmation: str | None = None
    ci_second_measured_curve: MeasuredCurvePayload | None = None
    ci_second_selection: ElectricalCombinationKey | None = None
    module_iv_model_id: str | None = None
    s7: application.S7CorrectionOptions | None = None
    measurement_book_bytes: bytes | None = None

    @field_validator("summary_year", mode="before")
    @classmethod
    def _reject_bool_summary_year(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("summary_year debe ser un año entero, no bool.")
        return value


class PipelineExecutionResult(BoundaryModel):
    """Explicit outcome of invoking ``sunergy.application.run_pipeline`` if present."""

    available: bool
    status: Literal["unavailable", "ok", "error"]
    error_code: str | None = None
    message: str
    plates_c06: list[dict[str, float | int | str]]
    payload: dict[str, Any] | None = None


def decode_upload_contents(contents: str) -> bytes:
    """Decode Dash ``dcc.Upload`` data-URI base64 contents or plain UTF-8 text."""
    if not isinstance(contents, str) or not contents:
        raise ValueError("El archivo cargado está vacío.")
    if contents.startswith("data:") and "," in contents:
        _, encoded = contents.split(",", 1)
        try:
            return base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"Contenido base64 inválido en archivo cargado: {exc}") from exc
    return contents.encode("utf-8")


def encode_bytes_b64(raw_bytes: bytes) -> str:
    """Encode raw bytes as ASCII base64 for JSON-serializable Dash store."""
    return base64.b64encode(raw_bytes).decode("ascii")


def decode_bytes_b64(encoded: str) -> bytes:
    """Decode ASCII base64 back into raw bytes."""
    return base64.b64decode(encoded.encode("ascii"), validate=True)


def check_weather_mode_compatibility(
    row_count: int,
    weather_mode: Literal["tmy", "sy"],
    sy_interval_minutes: int | None,
) -> tuple[bool, str]:
    """Check high-level S1 mode compatibility for uploaded climate metadata."""
    if weather_mode == "tmy":
        if row_count == weather.TMY_EXPECTED_ROWS:
            return True, f"TMY listo ({row_count} registros horarios, 60 min)."
        return (
            False,
            f"TMY requiere {weather.TMY_EXPECTED_ROWS} registros horarios; "
            f"el CSV cargado tiene {row_count}. Cambia a SY o carga un TMY completo.",
        )
    if sy_interval_minutes is not None and sy_interval_minutes not in SY_INTERVAL_OPTIONS:
        return (
            False,
            f"Paso SY no soportado ({sy_interval_minutes} min); usa {SY_INTERVAL_OPTIONS}.",
        )
    step_label = (
        f"{sy_interval_minutes} min" if sy_interval_minutes is not None else "detección automática"
    )
    return True, f"SY listo ({row_count} registros, paso {step_label})."


def _parse_strict_int(raw: str, col_name: str, row_idx: int) -> int:
    text = raw.strip()
    if not text:
        raise ValueError(f"Fila {row_idx}: columna entera '{col_name}' vacía.")
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(
            f"Fila {row_idx}: columna '{col_name}' requiere entero, recibido {raw!r}."
        ) from exc


def _parse_float(raw: str, col_name: str, row_idx: int) -> float:
    text = raw.strip()
    if not text:
        raise ValueError(f"Fila {row_idx}: columna numérica '{col_name}' vacía.")
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(
            f"Fila {row_idx}: columna '{col_name}' requiere número real, recibido {raw!r}."
        ) from exc


def parse_weather_upload(
    contents: str,
    *,
    filename: str | None = None,
    weather_mode: Literal["tmy", "sy"] = "tmy",
    sy_interval_minutes: int | None = None,
) -> WeatherUploadView:
    """Parse and validate an uploaded S1 climate CSV strictly in memory."""
    try:
        raw_bytes = decode_upload_contents(contents)
        text = raw_bytes.decode("utf-8-sig")
    except (UnicodeDecodeError, ValueError) as exc:
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error=f"No se pudo decodificar el archivo CSV: {exc}",
        )

    reader = csv.DictReader(io.StringIO(text))
    fieldnames = reader.fieldnames
    if not fieldnames:
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error="El CSV climático no contiene encabezados.",
        )

    if len(fieldnames) != len(set(fieldnames)):
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error="El CSV climático contiene columnas duplicadas.",
        )

    header_set = set(fieldnames)
    has_time = "Time" in header_set
    has_unnamed = "Unnamed: 0" in header_set
    if has_time and has_unnamed:
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error="Columnas de tiempo ambiguas: el CSV tiene 'Time' y 'Unnamed: 0'.",
        )
    if not has_time and not has_unnamed:
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error="Falta columna de tiempo requerida ('Time' o 'Unnamed: 0').",
        )

    time_col = "Time" if has_time else "Unnamed: 0"
    missing_cols = [col for col in _WEATHER_REQUIRED_COLS if col not in header_set]
    if missing_cols:
        missing_txt = ", ".join(missing_cols)
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error=f"Faltan columnas climáticas requeridas: {missing_txt}.",
        )

    body_cols = [col for col in fieldnames if col != time_col]
    extra_cols = [col for col in body_cols if col not in _WEATHER_CAPTURE_COLS]
    if extra_cols:
        extra_txt = ", ".join(extra_cols)
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error=f"Columnas climáticas no esperadas: {extra_txt}.",
        )

    records: list[dict[str, Any]] = []
    years_seen: set[int] = set()
    try:
        for row_idx, raw_row in enumerate(reader, start=1):
            if None in raw_row:
                raise ValueError(
                    f"Fila {row_idx}: número de columnas inconsistente con encabezado."
                )
            ts_raw = (raw_row.get(time_col) or "").strip()
            parsed_row: dict[str, Any] = {"Time": ts_raw}
            for col in _WEATHER_REQUIRED_COLS:
                cell = raw_row.get(col)
                if cell is None:
                    raise ValueError(f"Fila {row_idx}: falta valor en '{col}'.")
                if col in _WEATHER_DATE_COLS:
                    parsed_row[col] = _parse_strict_int(cell, col, row_idx)
                else:
                    parsed_row[col] = _parse_float(cell, col, row_idx)
            validated = _WeatherInputRowModel.model_validate(parsed_row)
            record = validated.model_dump()
            for col in body_cols:
                if col not in record:
                    cell = raw_row.get(col)
                    if cell is None:
                        raise ValueError(f"Fila {row_idx}: falta valor en '{col}'.")
                    record[col] = _parse_float(cell, col, row_idx)
            records.append(record)
            years_seen.add(validated.Year)
    except (ValidationError, ValueError) as exc:
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error=f"Validación de CSV climático fallida: {exc}",
        )

    if not records:
        return WeatherUploadView(
            ok=False,
            filename=filename,
            weather_mode=weather_mode,
            sy_interval_minutes=sy_interval_minutes,
            error="El CSV climático no contiene filas de datos.",
        )

    compatible, notice = check_weather_mode_compatibility(
        len(records), weather_mode, sy_interval_minutes
    )
    out_cols = ["Time", *body_cols]
    return WeatherUploadView(
        ok=True,
        source="csv",
        filename=filename,
        weather_mode=weather_mode,
        sy_interval_minutes=sy_interval_minutes,
        row_count=len(records),
        columns=out_cols,
        years=sorted(years_seen),
        preview_rows=records[:10],
        records=records,
        mode_compatible=compatible,
        mode_notice=notice,
        metadata={},
        error=None,
    )


def download_nsrdb_weather_view(
    *,
    latitude_deg: Any,
    longitude_deg: Any,
    weather_mode: Literal["tmy", "sy"] = "tmy",
    sy_years: Sequence[int | str] | None = None,
    sy_interval_minutes: int | None = None,
    transport: nsrdb.NsrdbTransport | None = None,
    env: Mapping[str, str] | None = None,
) -> WeatherUploadView:
    """Download and normalize S1 climate data from NREL/NSRDB PSM4 GOES in memory."""
    mode_lit: Literal["tmy", "sy"] = "sy" if weather_mode == "sy" else "tmy"
    try:
        validated = NsrdbDownloadInput.model_validate(
            {
                "latitude_deg": latitude_deg,
                "longitude_deg": longitude_deg,
                "weather_mode": mode_lit,
                "sy_years": list(sy_years) if sy_years is not None else None,
                "sy_interval_minutes": sy_interval_minutes,
            }
        )
        result = nsrdb.download_nsrdb_weather(
            latitude=validated.latitude_deg,
            longitude=validated.longitude_deg,
            weather_mode=validated.weather_mode,
            sy_years=validated.sy_years,
            interval_minutes=validated.sy_interval_minutes,
            transport=transport,
            env=env,
        )
        records = nsrdb.weather_frame_to_records(result.frame)
    except (ValidationError, nsrdb.NsrdbError, weather.WeatherValidationError) as exc:
        return WeatherUploadView(
            ok=False,
            source="nsrdb",
            weather_mode=mode_lit,
            sy_interval_minutes=sy_interval_minutes,
            error=str(exc),
        )

    compatible, notice = check_weather_mode_compatibility(
        result.row_count, result.weather_mode, result.interval_minutes
    )
    out_cols = ["Time", *weather.WEATHER_INPUT_COLUMNS]
    mode_tag = "TMY" if result.weather_mode == "tmy" else "SY"
    source_label = f"NSRDB PSM4 GOES {mode_tag} ({result.interval_minutes} min)"
    return WeatherUploadView(
        ok=True,
        source="nsrdb",
        filename=source_label,
        weather_mode=result.weather_mode,
        sy_interval_minutes=result.interval_minutes,
        row_count=result.row_count,
        columns=out_cols,
        years=list(result.years),
        preview_rows=records[:10],
        records=records,
        mode_compatible=compatible,
        mode_notice=notice,
        metadata=result.metadata,
        error=None,
    )


def parse_measurement_book_upload(
    contents: str,
    *,
    filename: str | None = None,
    info_sheet_name: str = "Info",
) -> MeasurementBookUploadView:
    """Parse and validate an uploaded S6/S7 ``.xlsx`` workbook in memory."""
    try:
        raw_bytes = decode_upload_contents(contents)
        loaded = measurements.load_measurement_book_bytes(
            raw_bytes,
            info_sheet_name=info_sheet_name,
        )
    except Exception as exc:
        return MeasurementBookUploadView(
            ok=False,
            filename=filename,
            error=f"Libro de mediciones inválido ({type(exc).__name__}): {exc}",
        )

    preview = [
        {
            "curve_id": row.curve_id,
            "sheet": row.curve_sheet_name,
            "Voc": row.voc_v,
            "Irrad1": row.irrad1_w_m2,
            "Temp1": row.temp1_c,
            "Temp2": row.temp2_c,
        }
        for row in loaded.info_rows[:10]
    ]
    return MeasurementBookUploadView(
        ok=True,
        filename=filename,
        content_b64=encode_bytes_b64(loaded.raw_bytes),
        sha256=loaded.sha256,
        byte_length=loaded.byte_length,
        curve_count=len(loaded.curves),
        sheet_names=list(loaded.sheet_names),
        curve_sheet_names=[curve.sheet_name for curve in loaded.curves],
        module_identity=loaded.module_identity,
        preview_rows=preview,
        error=None,
    )


def build_ci_second_curve_options(
    book_store: Mapping[str, Any] | MeasurementBookUploadView | None,
    current_value: Any = None,
) -> tuple[list[dict[str, str]], str | None, bool]:
    """Build 2nd-module CI curve dropdown options, selected sheet, and disabled state."""
    if book_store is None:
        return [], None, True
    data = (
        book_store.model_dump()
        if isinstance(book_store, MeasurementBookUploadView)
        else dict(book_store)
        if isinstance(book_store, Mapping)
        else None
    )
    if not data or data.get("ok") is False:
        return [], None, True

    raw_sheets = data.get("curve_sheet_names")
    available_sheets = (
        [str(item) for item in raw_sheets if isinstance(item, str) and item.strip()]
        if isinstance(raw_sheets, Sequence) and not isinstance(raw_sheets, (str, bytes))
        else []
    )
    if not available_sheets and data.get("content_b64"):
        try:
            loaded = measurements.load_measurement_book_bytes(
                decode_bytes_b64(str(data["content_b64"]))
            )
            available_sheets = [curve.sheet_name for curve in loaded.curves]
        except Exception:
            return [], None, True

    if not available_sheets:
        return [], None, True

    options = [{"label": name, "value": name} for name in available_sheets]
    selected = (
        current_value
        if isinstance(current_value, str) and current_value in available_sheets
        else available_sheets[0]
    )
    return options, selected, False


def extract_second_measured_curve_from_book(
    book_store: Mapping[str, Any] | MeasurementBookUploadView | None,
    sheet_name: str | None = None,
) -> MeasuredCurvePayload | None:
    """Extract a validated 2nd-module ``MeasuredCurvePayload`` from an in-memory .xlsx store."""
    if book_store is None:
        return None
    data = (
        book_store.model_dump()
        if isinstance(book_store, MeasurementBookUploadView)
        else dict(book_store)
        if isinstance(book_store, Mapping)
        else None
    )
    if not data or data.get("ok") is False:
        return None

    content_b64 = data.get("content_b64")
    if not content_b64:
        return None

    raw_bytes = decode_bytes_b64(str(content_b64))
    loaded = measurements.load_measurement_book_bytes(raw_bytes)
    if not loaded.curves:
        raise ValueError("El libro de mediciones del Módulo 2 no contiene curvas.")

    target_sheet = sheet_name.strip() if isinstance(sheet_name, str) else None
    curve = loaded.curve_by_name(target_sheet) if target_sheet else loaded.curves[0]
    return MeasuredCurvePayload(
        sheet_name=curve.sheet_name,
        curve_id=curve.curve_id,
        volts=list(curve.volts),
        amps=list(curve.amps),
        watts=list(curve.watts),
    )


def build_thermal_profiles(
    selected_models: Sequence[int | str] | None,
    *,
    faiman_u0: Any = DEFAULT_FAIMAN_U0_W_M2_K,
    faiman_u1: Any = DEFAULT_FAIMAN_U1_W_M2_K_PER_M_S,
    sandia_mounting: Any = DEFAULT_SANDIA_MOUNTING,
    noct_c: Any = DEFAULT_NOCT_C,
) -> list[ThermalProfile]:
    """Construct validated S3 ``ThermalProfile`` instances from UI inputs."""
    if not selected_models:
        raise ValueError("Selecciona al menos un modelo térmico S3 (Faiman, Sandia o NOCT).")
    selected_ints = {int(item) for item in selected_models}
    profiles: list[ThermalProfile] = []
    if 1 in selected_ints:
        profiles.append(
            FaimanProfile(
                profile_id="legacy-faiman-v1",
                u0_w_m2_k=float(faiman_u0),
                u1_w_m2_k_per_m_s=float(faiman_u1),
            )
        )
    if 2 in selected_ints:
        profiles.append(
            SandiaProfile(
                profile_id="legacy-sandia-v1",
                mounting_selector=int(sandia_mounting),  # type: ignore[arg-type]
            )
        )
    if 3 in selected_ints:
        profiles.append(
            NoctProfile(
                profile_id="legacy-noct-v1",
                nominal_operating_temperature_c=float(noct_c),
            )
        )
    ThermalSelectionRequest(models=tuple(profiles))
    return profiles


def get_backend_status() -> BackendStatusView:
    """Query backend health, capabilities, and whether F3-001 ``run_pipeline`` exists."""
    health_resp = application.health()
    caps_resp = application.capabilities()
    run_pipeline_fn = getattr(application, "run_pipeline", None)
    f3_001_available = callable(run_pipeline_fn)
    f3_001_reason = (
        "F3-001 end-to-end pipeline (sunergy.application.run_pipeline) is available."
        if f3_001_available
        else (
            "F3-001 end-to-end pipeline (sunergy.application.run_pipeline) is not "
            "implemented in the backend yet (F3_001_UNAVAILABLE)."
        )
    )
    return BackendStatusView(
        health_status=health_resp.status,
        version=health_resp.version,
        module_iv=caps_resp.module_iv,
        legacy_reproduction=caps_resp.legacy_reproduction,
        compatibility_models=list(caps_resp.compatibility_models),
        f3_001_available=f3_001_available,
        f3_001_reason=f3_001_reason,
    )


def build_preset_module_view() -> PlateViewResult:
    """Build the S0 ``Prueba(Temixco)`` preset view via ``sunergy.plate.build_preset_bundle``."""
    bundle = plate.build_preset_bundle()
    c06 = plate.placa_to_c06(bundle.placa)
    return PlateViewResult(
        ok=True,
        mode=MODE_PRESET,
        modules=[c06],
        metadata=[
            {
                "source": MODE_PRESET,
                "preset_id": "prueba_temixco",
                "label": "Prueba(Temixco)",
                "cell_type": bundle.placa.cell_type,
                "temp_ref_c": bundle.placa.temp_ref_c,
                "noct_c": bundle.placa.noct_c,
                "faiman_profile_id": bundle.faiman.profile_id,
                "noct_profile_id": bundle.noct.profile_id,
            }
        ],
        faiman_defaults={
            "u0_w_m2_k": bundle.faiman.u0_w_m2_k,
            "u1_w_m2_k_per_m_s": bundle.faiman.u1_w_m2_k_per_m_s,
        },
        noct_c=bundle.noct.nominal_operating_temperature_c,
        error=None,
    )


def build_manual_module_view(raw: Mapping[str, Any]) -> PlateViewResult:
    """Validate and serialize manual S0 inputs without overwriting them with 250 W (B-06)."""
    try:
        placa = plate.build_manual_plate(raw)
    except (ValidationError, ValueError) as exc:
        return PlateViewResult(
            ok=False,
            mode=MODE_MANUAL,
            modules=[],
            metadata=[],
            faiman_defaults=None,
            noct_c=None,
            error=str(exc),
        )
    c06 = plate.placa_to_c06(placa)
    return PlateViewResult(
        ok=True,
        mode=MODE_MANUAL,
        modules=[c06],
        metadata=[
            {
                "source": MODE_MANUAL,
                "cell_type": placa.cell_type,
                "temp_ref_c": placa.temp_ref_c,
                "noct_c": placa.noct_c,
            }
        ],
        faiman_defaults=None,
        noct_c=placa.noct_c,
        error=None,
    )


def _load_cec_bundle_with_index(
    root: Path | None = None,
) -> tuple[CecCatalogLoadResult, CecFilterOptions, dict[int, int]]:
    resolved_root = (root if root is not None else _DEFAULT_REPO_ROOT).resolve()
    cached = _CEC_BUNDLE_CACHE.get(resolved_root)
    if cached is not None:
        return cached

    meta_path = resolved_root / "tests/fixtures/legacy/cec/meta.json"
    manifest = AssetManifest.model_validate_json(meta_path.read_text(encoding="utf-8"))
    rel_catalog_path = (
        Path(manifest.path)
        if manifest.path is not None
        else Path("tests/fixtures/legacy/cec/catalog.csv")
    )
    catalog_path = resolved_root / rel_catalog_path
    load_result = plate.load_cec_catalog_csv(catalog_path, expected_sha256=manifest.sha256)
    options = CecFilterOptions(
        manufacturers=sorted({row.manufacturer for row in load_result.rows}),
        models=sorted({row.model_number for row in load_result.rows}),
        p_max_values=sorted({row.nameplate_pmax_w for row in load_result.rows}),
        total_valid_rows=len(load_result.rows),
        rejected_rows=len(load_result.rejections),
        thin_film_rejected_count=load_result.thin_film_rejected_count,
        catalog_sha256=manifest.sha256,
    )
    row_index_by_id = {id(row): idx for idx, row in enumerate(load_result.rows)}
    entry = (load_result, options, row_index_by_id)
    _CEC_BUNDLE_CACHE[resolved_root] = entry
    return entry


def get_cec_catalog_bundle(
    root: Path | None = None,
) -> tuple[CecCatalogLoadResult, CecFilterOptions]:
    """Load, verify, and cache the CEC catalog and its filter options by resolved root."""
    load_result, options, _ = _load_cec_bundle_with_index(root=root)
    return load_result, options


def _row_to_view(row: CecCatalogRow, row_index: int) -> CecCatalogRowView:
    return CecCatalogRowView(
        row_index=row_index,
        manufacturer=row.manufacturer,
        model_number=row.model_number,
        nameplate_pmax_w=row.nameplate_pmax_w,
        nameplate_vpmax_v=row.nameplate_vpmax_v,
        nameplate_ipmax_a=row.nameplate_ipmax_a,
        nameplate_voc_v=row.nameplate_voc_v,
        nameplate_isc_a=row.nameplate_isc_a,
        alpha_isc_percent_per_c=row.alpha_isc_percent_per_c,
        beta_voc_percent_per_c=row.beta_voc_percent_per_c,
        gamma_pmp_percent_per_c=row.gamma_pmp_percent_per_c,
        n_s=row.n_s,
        average_noct_c=row.average_noct_c,
        technology=row.technology,
    )


def search_cec_catalog(
    manufacturers: Sequence[str] | None = None,
    model_numbers: Sequence[str] | None = None,
    p_max_w: Sequence[float] | None = None,
    limit: int = 100,
    root: Path | None = None,
) -> tuple[list[CecCatalogRowView], int]:
    """Filter the cached CEC catalog via ``filter_cec_rows`` and return ``(slice, total)``."""
    if limit < 0:
        raise ValueError("limit must be non-negative")
    load_result, _, row_index_by_id = _load_cec_bundle_with_index(root=root)
    eff_manufacturers = list(manufacturers) if manufacturers else None
    eff_models = list(model_numbers) if model_numbers else None
    eff_pmax = list(p_max_w) if p_max_w else None
    matched = plate.filter_cec_rows(
        load_result.rows,
        p_max_w=eff_pmax,
        model_numbers=eff_models,
        manufacturers=eff_manufacturers,
    )
    total_matched = len(matched)
    views = [_row_to_view(row, row_index_by_id[id(row)]) for row in matched[:limit]]
    return views, total_matched


def build_cec_modules_view(selected_rows: Sequence[Mapping[str, Any]]) -> PlateViewResult:
    """Build 1 or 2 C-06 plates from selected CEC rows, preserving ``Average NOCT -> temp_ref``."""
    if len(selected_rows) not in (1, 2):
        return PlateViewResult(
            ok=False,
            mode=MODE_CEC,
            modules=[],
            metadata=[],
            faiman_defaults=None,
            noct_c=None,
            error=f"CEC mode requires 1 or 2 selected modules, got {len(selected_rows)}.",
        )

    modules: list[dict[str, float | int | str]] = []
    metadata: list[dict[str, str | float | int | None]] = []
    try:
        for raw_row in selected_rows:
            row_payload = dict(raw_row)
            row_index = row_payload.pop("row_index", None)
            cec_row = CecCatalogRow.model_validate(row_payload)
            placa = plate.build_cec_plate(cec_row)
            modules.append(plate.placa_to_c06(placa))
            meta_entry: dict[str, str | float | int | None] = {
                "source": MODE_CEC,
                "manufacturer": cec_row.manufacturer,
                "model_number": cec_row.model_number,
                "average_noct_c": cec_row.average_noct_c,
                "temp_ref_c": placa.temp_ref_c,
                "cell_type": placa.cell_type,
                "noct_c": placa.noct_c,
            }
            if isinstance(row_index, int) and not isinstance(row_index, bool):
                meta_entry["row_index"] = row_index
            metadata.append(meta_entry)
    except (ValidationError, ValueError) as exc:
        return PlateViewResult(
            ok=False,
            mode=MODE_CEC,
            modules=[],
            metadata=[],
            faiman_defaults=None,
            noct_c=None,
            error=str(exc),
        )

    return PlateViewResult(
        ok=True,
        mode=MODE_CEC,
        modules=modules,
        metadata=metadata,
        faiman_defaults=None,
        noct_c=None,
        error=None,
    )


def _c06_to_pipeline_module(
    mode: str,
    module_dict: Mapping[str, float | int | str],
) -> PresetPlateInput | Placa:
    if mode == MODE_PRESET:
        preset_c06 = plate.placa_to_c06(plate.build_preset_plate())
        if dict(module_dict) == preset_c06:
            return PresetPlateInput()
    return Placa.model_validate(
        {
            "p_max_w": module_dict["Pmax"],
            "v_mp_v": module_dict["Vmax60"],
            "i_mp_a": module_dict["Imax"],
            "v_oc_v": module_dict["Voc"],
            "i_sc_a": module_dict["Isc"],
            "alpha_sc_percent_per_c": module_dict["alpha"],
            "beta_voc_percent_per_c": module_dict["beta"],
            "gamma_pmp_percent_per_c": module_dict["deltha"],
            "cells_in_series": module_dict["cells_in_series"],
            "temp_ref_c": module_dict["temp_ref"],
            "cell_type": module_dict["cell_type"],
            "area_m2": module_dict["A"],
            "boltzmann_j_per_k": module_dict["Boltzmann"],
            "elementary_charge_c": module_dict["Elementary_charge"],
        }
    )


def _build_application_request(request: PipelineExecutionRequest) -> application.PipelineRequest:
    modules = tuple(_c06_to_pipeline_module(request.mode, item) for item in request.modules)
    thermal_profiles = (
        tuple(request.thermal_profiles) if request.thermal_profiles is not None else None
    )
    ci_second_curve = (
        measurements.MeasuredCurve(
            sheet_name=request.ci_second_measured_curve.sheet_name,
            curve_id=request.ci_second_measured_curve.curve_id,
            volts=tuple(request.ci_second_measured_curve.volts),
            amps=tuple(request.ci_second_measured_curve.amps),
            watts=tuple(request.ci_second_measured_curve.watts),
        )
        if request.ci_second_measured_curve is not None
        else None
    )
    ci_second_selection = request.ci_second_selection
    if len(modules) == 2 and request.iv_method == "CI" and ci_second_selection is None:
        if request.electrical_combination is not None:
            ci_second_selection = request.electrical_combination
        elif request.thermal_profiles:
            ci_second_selection = resolve_combination(
                [profile.profile_id for profile in request.thermal_profiles]
            ).key
        else:
            ci_second_selection = "F"
    options = application.PipelineOptions(
        latitude_deg=request.latitude_deg,
        longitude_deg=request.longitude_deg,
        tilt_deg=request.tilt_deg,
        azimuth_deg=request.azimuth_deg,
        modules=modules,
        weather_mode=request.weather_mode,
        sy_interval_minutes=request.sy_interval_minutes,
        thermal_profiles=thermal_profiles,
        electrical_combination=request.electrical_combination,
        summary_year=request.summary_year,
        summary_months=request.summary_months,
        summary_drop_zeros=request.summary_drop_zeros,
        iv_method=request.iv_method,
        ve_use_default_grid=request.ve_use_default_grid,
        ve_gamma_pmp_percent_per_c=request.ve_gamma_pmp_percent_per_c,
        ve_second_gamma_pmp_percent_per_c=request.ve_second_gamma_pmp_percent_per_c,
        ci_irradiance_w_m2=request.ci_irradiance_w_m2,
        ci_temperature_c=request.ci_temperature_c,
        ci_correction_enabled=request.ci_correction_enabled,
        ci_validate_identity=request.ci_validate_identity,
        ci_plate_identity=request.ci_plate_identity,
        ci_require_explicit_identity=request.ci_require_explicit_identity,
        ci_user_confirmation=request.ci_user_confirmation,
        ci_second_selection=ci_second_selection,
        module_iv_model_id=request.module_iv_model_id,
        s7=request.s7,
    )
    return application.PipelineRequest(
        options=options,
        weather=request.weather,
        measurement_book=request.measurement_book_bytes,
        ve_grid=request.ve_grid,
        ci_second_measured_curve=ci_second_curve,
    )


def _serialize_scalar(val: Any) -> Any:
    if val is None or isinstance(val, (str, bool, int, float)):
        return val
    if hasattr(val, "isoformat"):
        return val.isoformat()
    if hasattr(val, "item"):
        return val.item()
    return str(val)


def _frame_to_table_payload(frame: Any) -> tuple[list[str], list[dict[str, Any]]]:
    columns = [str(col) for col in frame.columns]
    raw_records = frame.to_dict(orient="records")
    records = [{str(k): _serialize_scalar(v) for k, v in row.items()} for row in raw_records]
    return columns, records


def _extract_s4_module_columns(frame: Any) -> dict[str, list[Any]]:
    data: dict[str, list[Any]] = {
        "Time": [_serialize_scalar(ts) for ts in frame.index.tolist()],
    }
    for col in frame.columns:
        data[str(col)] = [_serialize_scalar(v) for v in frame[col].tolist()]
    return data


def _extract_iv_curves(iv_result: Any) -> list[dict[str, Any]]:
    curves: list[dict[str, Any]] = []
    if isinstance(iv_result, (PEIVResult, VEIVResult)):
        multi = len(iv_result.modules) > 1
        for mod_idx, mod in enumerate(iv_result.modules, start=1):
            for curve in mod.curves:
                label = f"M{mod_idx}: {curve.label}" if multi else curve.label
                curves.append(
                    {
                        "module_index": mod_idx,
                        "condition_id": curve.condition_id,
                        "label": label,
                        "voltage_v": list(curve.voltage_v),
                        "current_a": list(curve.current_a),
                        "v_oc_v": curve.v_oc_v,
                        "i_sc_a": curve.i_sc_a,
                        "v_mp_v": curve.v_mp_v,
                        "i_mp_a": curve.i_mp_a,
                        "p_mp_w": curve.p_mp_w,
                    }
                )
    elif isinstance(iv_result, CIIVResult):
        sim = iv_result.primary.simulated_curve
        curves.append(
            {
                "module_index": 1,
                "condition_id": sim.condition_id,
                "label": f"Simulada · {sim.label}",
                "voltage_v": list(sim.voltage_v),
                "current_a": list(sim.current_a),
            }
        )
        for meas in iv_result.primary.measured_curves:
            curves.append(
                {
                    "module_index": 1,
                    "condition_id": meas.curve_id,
                    "label": f"Medida · {meas.condition_label}",
                    "voltage_v": list(meas.curve.volts),
                    "current_a": list(meas.curve.amps),
                }
            )
        if iv_result.secondary is not None:
            for sim2 in iv_result.secondary.simulated_curves:
                curves.append(
                    {
                        "module_index": 2,
                        "condition_id": sim2.condition_id,
                        "label": f"M2 Simulada · {sim2.label}",
                        "voltage_v": list(sim2.voltage_v),
                        "current_a": list(sim2.current_a),
                    }
                )
            meas2 = iv_result.secondary.measured_curve
            curves.append(
                {
                    "module_index": 2,
                    "condition_id": meas2.curve_id,
                    "label": f"M2 Medida · {meas2.condition_label}",
                    "voltage_v": list(meas2.curve.volts),
                    "current_a": list(meas2.curve.amps),
                }
            )
    return curves


def _extract_s6_tables(iv_result: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if iv_result is None:
        return out
    if isinstance(iv_result, (PEIVResult, VEIVResult, CIIVResult)):
        p_cols, p_rows = _frame_to_table_payload(iv_result.primary.table_dataframe())
        out["iv_table_primary_columns"] = p_cols
        out["iv_table_primary_rows"] = p_rows
        if iv_result.secondary is not None:
            s_cols, s_rows = _frame_to_table_payload(iv_result.secondary.table_dataframe())
            out["iv_table_secondary_columns"] = s_cols
            out["iv_table_secondary_rows"] = s_rows
    if isinstance(iv_result, CIIVResult):
        out["ci_identity_mode"] = iv_result.identity_verification_mode
        out["ci_identity_warning"] = iv_result.primary.identity_warning
    return out


def _extract_s7_payload(s7: application.S7PipelineResult) -> dict[str, Any]:
    corr = s7.correction
    p_cols, p_rows = _frame_to_table_payload(corr.primary_table())
    m_cols, m_rows = _frame_to_table_payload(corr.measured_table())
    s_cols, s_rows = _frame_to_table_payload(corr.simulated_table())

    s7_curves: list[dict[str, Any]] = []
    if corr.reference_curve is not None:
        s7_curves.append(
            {
                "label": f"Referencia STC · {corr.reference_curve.label}",
                "voltage_v": list(corr.reference_curve.voltage_v),
                "current_a": list(corr.reference_curve.current_a),
            }
        )
    for item in corr.measured_results:
        s7_curves.append(
            {
                "label": f"Corregida Medida · {item.curve_id}",
                "voltage_v": [float(v) for v in item.corrected_voltage_v],
                "current_a": [float(i) for i in item.corrected_current_a],
            }
        )
    for item in corr.simulated_results:
        s7_curves.append(
            {
                "label": f"Corregida Simulada · {item.curve_id}",
                "voltage_v": [float(v) for v in item.corrected_voltage_v],
                "current_a": [float(i) for i in item.corrected_current_a],
            }
        )

    s7_data: dict[str, Any] = {
        "method": corr.method,
        "measurement_mode": corr.measurement_mode,
        "analysis_action": corr.analysis_action,
        "table_selector_visible": corr.table_selector_visible,
        "primary_table_columns": p_cols,
        "primary_table_rows": p_rows,
        "measured_table_columns": m_cols,
        "measured_table_rows": m_rows,
        "simulated_table_columns": s_cols,
        "simulated_table_rows": s_rows,
        "curves": s7_curves,
    }
    if s7.identity_validation is not None:
        s7_data["identity_validation"] = {
            "passed": s7.identity_validation.passed,
            "verification_mode": s7.identity_validation.verification_mode,
            "warning": s7.identity_validation.warning,
        }
    if s7.table_selection is not None:
        sel_cols, sel_rows = _frame_to_table_payload(s7.table_selection.table)
        s7_data["selected_table"] = {
            "selection": s7.table_selection.selection,
            "visible": s7.table_selection.visible,
            "columns": sel_cols,
            "rows": sel_rows,
        }
    if s7.bootstrap is not None and s7.bootstrap.enabled:
        boot_payload: dict[str, Any] = {
            "enabled": True,
            "active_origins": list(s7.bootstrap.active_origins),
        }
        if s7.bootstrap.measured is not None:
            rep_cols, rep_rows = _frame_to_table_payload(
                s7.bootstrap.measured.representative_curve_table()
            )
            comp_cols, comp_rows = _frame_to_table_payload(
                s7.bootstrap.measured_comprobacion_table()
            )
            boot_payload["measured_rep_columns"] = rep_cols
            boot_payload["measured_rep_rows"] = rep_rows
            boot_payload["measured_comp_columns"] = comp_cols
            boot_payload["measured_comp_rows"] = comp_rows
        if s7.bootstrap.simulated is not None:
            rep_cols, rep_rows = _frame_to_table_payload(
                s7.bootstrap.simulated.representative_curve_table()
            )
            comp_cols, comp_rows = _frame_to_table_payload(
                s7.bootstrap.simulated_comprobacion_table()
            )
            boot_payload["simulated_rep_columns"] = rep_cols
            boot_payload["simulated_rep_rows"] = rep_rows
            boot_payload["simulated_comp_columns"] = comp_cols
            boot_payload["simulated_comp_rows"] = comp_rows
        s7_data["bootstrap"] = boot_payload
    return s7_data


def _pipeline_result_to_execution_result(
    raw_result: application.PipelineResult,
    fallback_c06: list[dict[str, float | int | str]],
) -> PipelineExecutionResult:
    plates_c06 = list(raw_result.plates_c06) if raw_result.plates_c06 else list(fallback_c06)
    if not raw_result.ok:
        err = raw_result.error
        status: Literal["unavailable", "error"] = (
            "unavailable" if raw_result.status == "unavailable" else "error"
        )
        return PipelineExecutionResult(
            available=True,
            status=status,
            error_code=err.code if err is not None else "PIPELINE_ERROR",
            message=err.message if err is not None else "Pipeline execution failed.",
            plates_c06=plates_c06,
            payload=None,
        )

    payload: dict[str, Any] = {
        "executed_stages": list(raw_result.executed_stages),
        "iv_method": raw_result.options.iv_method if raw_result.options is not None else None,
        "module_count": len(raw_result.plates),
        "curves": _extract_iv_curves(raw_result.iv),
        "s7_executed": raw_result.s7 is not None,
    }
    payload.update(_extract_s6_tables(raw_result.iv))

    if raw_result.electrical is not None:
        elec = raw_result.electrical
        primary_cols = _extract_s4_module_columns(elec.primary.frame)
        weather_mode = raw_result.options.weather_mode if raw_result.options is not None else "tmy"
        times_col = primary_cols.get("Time", [])
        if weather_mode == "tmy" and times_col:
            # Legacy TMY groups the 8,760h typical year by its first timestamp's year (GIU:1503).
            effective_year = datetime.fromisoformat(str(times_col[0])).year
            years = [effective_year]
            year_counts = {str(effective_year): len(elec.primary.frame)}
        else:
            counts = Counter(int(y) for y in primary_cols.get("Year", []))
            years = sorted(counts)
            year_counts = {str(y): counts[y] for y in years}
        plot_columns = [
            str(col) for col in elec.primary.frame.columns if str(col) not in ("Year", "Month")
        ]
        s4_payload: dict[str, Any] = {
            "combination_key": elec.combination.key,
            "model_keys": list(elec.combination.models),
            "module_count": elec.module_count,
            "row_count": len(elec.primary.frame),
            "weather_mode": weather_mode,
            "years": years,
            "year_counts": year_counts,
            "plot_columns": plot_columns,
            "primary_columns_data": primary_cols,
            "secondary_columns_data": (
                _extract_s4_module_columns(elec.secondary.frame)
                if elec.secondary is not None
                else None
            ),
        }
        payload["s4"] = s4_payload

    if raw_result.summary is not None:
        ext_p_cols, ext_p_rows = _frame_to_table_payload(raw_result.summary.extrema_primary)
        res_p_cols, res_p_rows = _frame_to_table_payload(raw_result.summary.resume)
        payload["summary_primary_rows"] = res_p_rows
        s5_payload: dict[str, Any] = {
            "active_combination": raw_result.summary.active_combination.key,
            "summary_year": raw_result.options.summary_year
            if raw_result.options is not None
            else None,
            "extrema_primary_columns": ext_p_cols,
            "extrema_primary_rows": ext_p_rows,
            "resume_primary_columns": res_p_cols,
            "resume_primary_rows": res_p_rows,
        }
        if raw_result.summary.extrema_secondary is not None:
            ext_s_cols, ext_s_rows = _frame_to_table_payload(raw_result.summary.extrema_secondary)
            s5_payload["extrema_secondary_columns"] = ext_s_cols
            s5_payload["extrema_secondary_rows"] = ext_s_rows
        if raw_result.summary.resume2 is not None:
            res_s_cols, res_s_rows = _frame_to_table_payload(raw_result.summary.resume2)
            s5_payload["resume_secondary_columns"] = res_s_cols
            s5_payload["resume_secondary_rows"] = res_s_rows
        payload["s5"] = s5_payload

    if raw_result.s7 is not None:
        s7_payload = _extract_s7_payload(raw_result.s7)
        payload["s7"] = s7_payload
        if raw_result.s7.identity_validation is not None:
            payload["s7_identity_mode"] = raw_result.s7.identity_validation.verification_mode

    return PipelineExecutionResult(
        available=True,
        status="ok",
        error_code=None,
        message="Pipeline executed successfully.",
        plates_c06=plates_c06,
        payload=payload,
    )


def build_s5_year_options(
    weather_store: Mapping[str, Any] | None,
    *,
    weather_mode: str | None,
    current_value: Any = None,
) -> tuple[list[dict[str, Any]], int | None, bool]:
    """Build Year-Time-IV dropdown options, preserved value, and disabled state."""
    if weather_mode != "sy" or not isinstance(weather_store, Mapping):
        return [], None, True

    raw_years = weather_store.get("years") or []
    records = weather_store.get("records")
    counts: Counter[int] = Counter()
    if isinstance(records, Sequence) and not isinstance(records, (str, bytes)):
        counts = Counter(
            int(row["Year"])
            for row in records
            if isinstance(row, Mapping) and row.get("Year") is not None
        )

    available_years = sorted({int(year) for year in raw_years} | set(counts))
    if not available_years:
        return [], None, True

    options = [
        {
            "label": (
                f"Año {year} [Registros: {counts[year]}]" if counts.get(year) else f"Año {year}"
            ),
            "value": year,
        }
        for year in available_years
    ]
    selected_year: int | None = None
    if current_value not in (None, "", []) and not isinstance(current_value, bool):
        try:
            candidate = int(current_value)
            if candidate in available_years:
                selected_year = candidate
        except (TypeError, ValueError):
            selected_year = None
    return options, selected_year, False


_S8_MODEL_SUFFIXES: Final[Mapping[str, tuple[str, str]]] = {
    "faiman": ("F", "Faiman"),
    "sandia": ("S", "Sandia"),
    "noct": ("NOCT", "NOCT"),
}


def _is_nonzero_finite(val: Any) -> bool:
    """Return True when scalar is numeric, finite, and strictly non-zero."""
    if val is None or isinstance(val, bool):
        return False
    try:
        fval = float(val)
    except (TypeError, ValueError):
        return False
    return fval == fval and fval != float("inf") and fval != float("-inf") and fval != 0.0


def _compute_row_nonzero_mask(cols: Mapping[str, Sequence[Any]], row_count: int) -> list[bool]:
    """Return row-wise non-zero/finite mask matching legacy ``replace(0, nan).dropna()``."""
    data_cols = [c for c in cols if c not in ("Time", "Year", "Month")]
    if not data_cols:
        return [False for _ in range(row_count)]
    return [
        all(idx < len(cols[c]) and _is_nonzero_finite(cols[c][idx]) for c in data_cols)
        for idx in range(row_count)
    ]


def _extract_vi_models_for_module(
    cols: Mapping[str, Sequence[Any]],
    *,
    model_keys: Sequence[Any],
    years_col: Sequence[Any],
    months_col: Sequence[Any],
    nonzero_mask: Sequence[bool],
    is_tmy: bool,
    tmy_year: int | None,
    vi_year: int | None,
    m_start: int,
    m_end: int,
) -> list[dict[str, Any]]:
    """Extract per-model V-I scatter series and peak-power index for one module."""
    models: list[dict[str, Any]] = []
    poa_col = cols.get("Poa_global")
    if poa_col is None:
        return models
    for mkey in model_keys:
        meta = _S8_MODEL_SUFFIXES.get(str(mkey))
        if meta is None:
            continue
        suffix, label = meta
        req = (
            f"Isc0_{suffix}",
            f"Voc_{suffix}",
            f"Imax_{suffix}",
            f"Vmax_{suffix}",
            f"Pmax_{suffix}",
        )
        if not all(name in cols for name in req):
            continue
        isc0_col = cols[req[0]]
        voc_col = cols[req[1]]
        imax_col = cols[req[2]]
        vmax_col = cols[req[3]]
        pmax_col = cols[req[4]]

        isc0_vals: list[float] = []
        voc_vals: list[float] = []
        imax_vals: list[float] = []
        vmax_vals: list[float] = []
        pmax_vals: list[float] = []
        poa_vals: list[float] = []

        for idx, (yr, mo) in enumerate(zip(years_col, months_col, strict=True)):
            if vi_year is not None:
                eff_yr = tmy_year if is_tmy else int(yr)
                if eff_yr != int(vi_year):
                    continue
            if not (m_start <= int(mo) <= m_end):
                continue
            if idx >= len(nonzero_mask) or not nonzero_mask[idx]:
                continue
            isc0_vals.append(float(isc0_col[idx]))
            voc_vals.append(float(voc_col[idx]))
            imax_vals.append(float(imax_col[idx]))
            vmax_vals.append(float(vmax_col[idx]))
            pmax_vals.append(float(pmax_col[idx]))
            poa_vals.append(float(poa_col[idx]))

        peak_idx = max(range(len(pmax_vals)), key=pmax_vals.__getitem__) if pmax_vals else None
        models.append(
            {
                "model_key": str(mkey),
                "suffix": suffix,
                "label": label,
                "isc0": isc0_vals,
                "voc": voc_vals,
                "imax": imax_vals,
                "vmax": vmax_vals,
                "pmax": pmax_vals,
                "poa": poa_vals,
                "peak_idx": peak_idx,
            }
        )
    return models


def _normalize_s8_columns(
    column_name: str | Sequence[str] | None,
    primary_cols: Mapping[str, Any],
) -> list[str]:
    """Normalize single or multi S8 column selection into ordered unique valid column names."""
    if column_name is None:
        raw: list[str] = []
    elif isinstance(column_name, str):
        raw = [column_name] if column_name else []
    else:
        raw = [str(col) for col in column_name if isinstance(col, str) and col]
    seen: set[str] = set()
    valid: list[str] = []
    for col in raw:
        if col in primary_cols and col not in seen:
            seen.add(col)
            valid.append(col)
    return valid


def filter_s4_series_for_s8(
    s4_payload: Mapping[str, Any] | None,
    *,
    selected_years: Sequence[int] | None,
    column_name: str | Sequence[str] | None,
    month_range: Sequence[int] | None,
    vi_year: int | None = None,
) -> dict[str, Any]:
    """Project S4 annual arrays by year and month range for S8 plotting without arithmetic."""
    if not s4_payload:
        return {"ok": False, "message": "Ejecuta el pipeline para poblar las series anuales S4/S8."}

    primary_cols = s4_payload.get("primary_columns_data")
    if not isinstance(primary_cols, Mapping):
        return {
            "ok": False,
            "message": "Selecciona al menos una variable eléctrica válida para S8.",
        }
    valid_columns = _normalize_s8_columns(column_name, primary_cols)
    if not valid_columns:
        return {
            "ok": False,
            "message": "Selecciona al menos una variable eléctrica válida para S8.",
        }

    years_col = primary_cols.get("Year", [])
    months_col = primary_cols.get("Month", [])
    times_col = primary_cols.get("Time", [])
    secondary_cols = s4_payload.get("secondary_columns_data")

    s4_years = [int(y) for y in (s4_payload.get("years") or [])]
    is_tmy = s4_payload.get("weather_mode") == "tmy" and len(s4_years) == 1
    tmy_year = s4_years[0] if is_tmy else None

    year_set = {int(y) for y in selected_years} if selected_years else set()
    if month_range and len(month_range) == 2:
        m_start = int(month_range[0])
        m_end = int(month_range[1])
    else:
        m_start = 1
        m_end = 12

    row_count = len(years_col)
    primary_nonzero_mask = _compute_row_nonzero_mask(primary_cols, row_count)
    sec_row_count = (
        len(secondary_cols.get("Time", [])) if isinstance(secondary_cols, Mapping) else 0
    )
    secondary_nonzero_mask = (
        _compute_row_nonzero_mask(secondary_cols, sec_row_count)
        if isinstance(secondary_cols, Mapping)
        else []
    )

    col_states: list[dict[str, Any]] = []
    for col in valid_columns:
        y1_col = primary_cols.get(col, [])
        has_secondary = isinstance(secondary_cols, Mapping) and col in secondary_cols
        y2_col = secondary_cols.get(col, []) if has_secondary else None
        col_states.append(
            {
                "col": col,
                "y1_col": y1_col,
                "y2_col": y2_col,
                "times": [],
                "y1": [],
                "times2": [] if y2_col is not None else None,
                "y2": [] if y2_col is not None else None,
                "hist_y1": [],
                "hist_y2": [] if y2_col is not None else None,
            }
        )

    for idx, (yr, mo, ts) in enumerate(zip(years_col, months_col, times_col, strict=True)):
        eff_yr = tmy_year if is_tmy else int(yr)
        if year_set and eff_yr not in year_set:
            continue
        if not (m_start <= int(mo) <= m_end):
            continue
        ts_str = str(ts)
        p_nonzero = primary_nonzero_mask[idx]
        s_nonzero = idx < len(secondary_nonzero_mask) and secondary_nonzero_mask[idx]
        for state in col_states:
            y1_col = state["y1_col"]
            if idx < len(y1_col):
                val1 = y1_col[idx]
                if _is_nonzero_finite(val1):
                    state["times"].append(ts_str)
                    state["y1"].append(float(val1))
                if p_nonzero:
                    state["hist_y1"].append(float(val1))
            y2_col = state["y2_col"]
            if y2_col is not None and idx < len(y2_col):
                val2 = y2_col[idx]
                if _is_nonzero_finite(val2):
                    state["times2"].append(ts_str)
                    state["y2"].append(float(val2))
                if s_nonzero:
                    state["hist_y2"].append(float(val2))

    series_by_column: dict[str, dict[str, Any]] = {
        state["col"]: {
            "times": state["times"],
            "y1": state["y1"],
            "times2": state["times2"],
            "y2": state["y2"],
            "hist_y1": state["hist_y1"],
            "hist_y2": state["hist_y2"],
        }
        for state in col_states
    }

    model_keys = s4_payload.get("model_keys") or []
    vi_models_1 = _extract_vi_models_for_module(
        primary_cols,
        model_keys=model_keys,
        years_col=years_col,
        months_col=months_col,
        nonzero_mask=primary_nonzero_mask,
        is_tmy=is_tmy,
        tmy_year=tmy_year,
        vi_year=vi_year,
        m_start=m_start,
        m_end=m_end,
    )
    vi_models_2 = (
        _extract_vi_models_for_module(
            secondary_cols,
            model_keys=model_keys,
            years_col=secondary_cols.get("Year", years_col),
            months_col=secondary_cols.get("Month", months_col),
            nonzero_mask=secondary_nonzero_mask,
            is_tmy=is_tmy,
            tmy_year=tmy_year,
            vi_year=vi_year,
            m_start=m_start,
            m_end=m_end,
        )
        if isinstance(secondary_cols, Mapping)
        else None
    )

    first_col = valid_columns[0]
    first_series = series_by_column[first_col]
    first_vi1 = vi_models_1[0] if vi_models_1 else None
    first_vi2 = vi_models_2[0] if vi_models_2 else None
    vi_year_label = (
        str(vi_year)
        if vi_year is not None
        else (str(tmy_year) if is_tmy and tmy_year is not None else "Todos")
    )

    return {
        "ok": True,
        "column_name": first_col,
        "column_names": valid_columns,
        "series_by_column": series_by_column,
        "times": first_series["times"],
        "y1": first_series["y1"],
        "times2": first_series["times2"],
        "y2": first_series["y2"],
        "hist_y1": first_series["hist_y1"],
        "hist_y2": first_series["hist_y2"],
        "vi_suffix": first_vi1["suffix"] if first_vi1 is not None else None,
        "vi_v1": first_vi1["vmax"] if first_vi1 is not None else [],
        "vi_i1": first_vi1["imax"] if first_vi1 is not None else [],
        "vi_v2": (first_vi2["vmax"] if first_vi2 is not None else [])
        if first_series["y2"] is not None
        else None,
        "vi_i2": (first_vi2["imax"] if first_vi2 is not None else [])
        if first_series["y2"] is not None
        else None,
        "vi_models_1": vi_models_1,
        "vi_models_2": vi_models_2,
        "vi_year_label": vi_year_label,
    }


def run_end_to_end_pipeline(request: PipelineExecutionRequest) -> PipelineExecutionResult:
    """Invoke ``sunergy.application.run_pipeline`` if present, else fail explicitly."""
    run_fn = getattr(application, "run_pipeline", None)
    if not callable(run_fn):
        return PipelineExecutionResult(
            available=False,
            status="unavailable",
            error_code="F3_001_UNAVAILABLE",
            message=(
                "F3-001 end-to-end simulation pipeline (sunergy.application.run_pipeline) "
                "is not available in the backend yet."
            ),
            plates_c06=list(request.modules),
            payload=None,
        )

    try:
        app_request = _build_application_request(request)
        raw_result = run_fn(app_request)
    except Exception as exc:
        return PipelineExecutionResult(
            available=True,
            status="error",
            error_code=type(exc).__name__,
            message=str(exc),
            plates_c06=list(request.modules),
            payload=None,
        )

    if isinstance(raw_result, PipelineExecutionResult):
        return raw_result
    if isinstance(raw_result, application.PipelineResult):
        return _pipeline_result_to_execution_result(raw_result, list(request.modules))
    if isinstance(raw_result, BaseModel):
        payload: dict[str, Any] = raw_result.model_dump(mode="json")
    elif isinstance(raw_result, Mapping):
        payload = dict(raw_result)
    else:
        payload = {"result": raw_result}

    return PipelineExecutionResult(
        available=True,
        status="ok",
        error_code=None,
        message="Pipeline executed successfully.",
        plates_c06=list(request.modules),
        payload=payload,
    )
