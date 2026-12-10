"""NREL/NSRDB PSM4 GOES climate acquisition (TMY and SY/Aggregated) separated from run_pipeline.

Anchored to legacy/Primer_Funcion_Clima.py:59-173 using pvlib 0.13.1 PSM4 GOES endpoints on
developer.nlr.gov (no PSM3 fallback). Credentials (NREL_API_KEY, NREL_API_EMAIL) are read
strictly from the server process environment and never from secret files or UI payloads.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite
from typing import Any, Final, Literal, Protocol

import pandas as pd  # type: ignore[import-untyped]
import pvlib.iotools
from pvlib.iotools import psm4 as pvlib_psm4

from sunergy.weather import (
    TMY_INTERVAL_MINUTES,
    WEATHER_DATE_COLUMNS,
    WEATHER_INPUT_COLUMNS,
    WeatherValidationError,
    validate_sy_weather,
    validate_tmy_weather,
)

URL_PSM4_TMY: Final[str] = (
    "https://developer.nlr.gov/api/nsrdb/v2/solar/nsrdb-GOES-tmy-v4-0-0-download.csv"
)
URL_PSM4_AGG: Final[str] = (
    "https://developer.nlr.gov/api/nsrdb/v2/solar/nsrdb-GOES-aggregated-v4-0-0-download.csv"
)

TMY_ALLOWED_INTERVALS_MIN: Final[tuple[int, ...]] = (TMY_INTERVAL_MINUTES,)
SY_NSRDB_ALLOWED_INTERVALS_MIN: Final[tuple[int, ...]] = (60, 30)
DEFAULT_SY_INTERVAL_MIN: Final[int] = 60
DEFAULT_NSRDB_TIMEOUT_S: Final[float] = 60.0
MIN_SY_YEAR: Final[int] = 1998
MAX_SY_YEAR: Final[int] = 2100

_URL_QUERY_RE: Final[re.Pattern[str]] = re.compile(r"(https?://[^\s?\"'<>]+)\?[^\s\"'<>]*")
_QUERY_SECRET_RE: Final[re.Pattern[str]] = re.compile(
    r"(?i)\b(api_key|email|nrel_api_key|nrel_api_email)=([^&\s\"'<>]+)"
)


class NsrdbError(RuntimeError):
    """Base error for NREL/NSRDB acquisition."""


class NsrdbCredentialsError(NsrdbError):
    """Raised when server environment credentials NREL_API_KEY/NREL_API_EMAIL are absent."""


class NsrdbValidationError(NsrdbError, ValueError):
    """Raised when coordinates, mode, SY years, or interval are unsupported for PSM4 GOES."""


class NsrdbDownloadError(NsrdbError):
    """Raised when downloading or normalizing NSRDB PSM4 data fails (message is sanitized)."""


class NsrdbTransport(Protocol):
    """Injectable transport protocol for offline/mocked testing without sockets."""

    def __call__(
        self,
        *,
        kind: Literal["tmy", "aggregated"],
        url: str,
        latitude: float,
        longitude: float,
        api_key: str,
        email: str,
        year: str,
        time_step: int,
        leap_day: bool,
        map_variables: bool,
        timeout: float,
    ) -> tuple[pd.DataFrame, dict[str, Any]]: ...


@dataclass(frozen=True)
class NsrdbCredentials:
    """Server-only NREL/NSRDB credentials resolved from process environment."""

    api_key: str
    email: str


@dataclass(frozen=True)
class NsrdbWeatherResult:
    """Normalized in-memory S1 climate dataset acquired from NREL/NSRDB PSM4 GOES."""

    frame: pd.DataFrame
    metadata: dict[str, Any]
    weather_mode: Literal["tmy", "sy"]
    interval_minutes: int
    years: tuple[int, ...]
    endpoint_url: str
    source: Literal["nsrdb_psm4_goes"] = "nsrdb_psm4_goes"

    @property
    def row_count(self) -> int:
        return int(len(self.frame))


def sanitize_nsrdb_error_message(
    raw_message: str,
    *,
    secrets: Sequence[str] = (),
) -> str:
    """Strip URL query strings and redact credentials from error messages."""
    sanitized = _URL_QUERY_RE.sub(r"\1", raw_message)
    sanitized = _QUERY_SECRET_RE.sub(r"\1=[REDACTED]", sanitized)
    for secret in secrets:
        if secret:
            sanitized = sanitized.replace(secret, "[REDACTED]")
    return sanitized


def resolve_nrel_credentials(
    env: Mapping[str, str] | None = None,
) -> NsrdbCredentials:
    """Read NREL_API_KEY and NREL_API_EMAIL strictly from process environment variables."""
    source_env = os.environ if env is None else env
    api_key = (source_env.get("NREL_API_KEY") or "").strip()
    email = (source_env.get("NREL_API_EMAIL") or "").strip()
    if not api_key or not email:
        raise NsrdbCredentialsError(
            "Credenciales NREL no configuradas en el entorno del servidor. "
            "Define NREL_API_KEY y NREL_API_EMAIL en variables de entorno (sin archivos secretos)."
        )
    return NsrdbCredentials(api_key=api_key, email=email)


def _validate_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise NsrdbValidationError("Latitud y longitud deben ser numéricas reales.")
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (TypeError, ValueError) as exc:
        raise NsrdbValidationError("Latitud y longitud deben ser numéricas reales.") from exc
    if not (isfinite(lat) and -90.0 <= lat <= 90.0):
        raise NsrdbValidationError(f"Latitud fuera de rango [-90, 90]: {latitude!r}.")
    if not (isfinite(lon) and -180.0 <= lon <= 180.0):
        raise NsrdbValidationError(f"Longitud fuera de rango [-180, 180]: {longitude!r}.")
    return lat, lon


def _validate_sy_years(years: Sequence[int | str] | None) -> tuple[int, ...]:
    if not years:
        raise NsrdbValidationError(
            "Modo SY requiere al menos un año calendario (ej. 2020) para descargar de NSRDB."
        )
    parsed: list[int] = []
    for raw in years:
        if isinstance(raw, bool):
            raise NsrdbValidationError(f"Año SY inválido: {raw!r}.")
        try:
            year_int = int(str(raw).strip()) if isinstance(raw, str) else int(raw)
        except (TypeError, ValueError) as exc:
            raise NsrdbValidationError(f"Año SY inválido: {raw!r}.") from exc
        if isinstance(raw, float) and raw != year_int:
            raise NsrdbValidationError(f"Año SY debe ser entero: {raw!r}.")
        if not (MIN_SY_YEAR <= year_int <= MAX_SY_YEAR):
            raise NsrdbValidationError(
                f"Año SY fuera de rango [{MIN_SY_YEAR}, {MAX_SY_YEAR}]: {year_int}."
            )
        parsed.append(year_int)

    unique_sorted = tuple(sorted(set(parsed)))
    for idx in range(1, len(unique_sorted)):
        if unique_sorted[idx] != unique_sorted[idx - 1] + 1:
            raise NsrdbValidationError(
                "Años SY múltiples deben ser consecutivos para mantener una serie continua "
                f"sin huecos temporales (recibido: {list(unique_sorted)})."
            )
    return unique_sorted


def validate_nsrdb_request(
    *,
    latitude: float,
    longitude: float,
    weather_mode: Literal["tmy", "sy"],
    sy_years: Sequence[int | str] | None = None,
    interval_minutes: int | None = None,
) -> tuple[float, float, Literal["tmy", "sy"], tuple[int, ...], int]:
    """Validate site coordinates, mode, SY years, and PSM4 GOES admitted intervals."""
    lat, lon = _validate_coordinates(latitude, longitude)
    mode_norm = str(weather_mode).strip().lower()
    if mode_norm not in ("tmy", "sy"):
        raise NsrdbValidationError(
            f"Modo climático no soportado para NSRDB: {weather_mode!r} (usa 'tmy' o 'sy')."
        )

    if interval_minutes is not None:
        if isinstance(interval_minutes, bool):
            raise NsrdbValidationError(f"Intervalo temporal inválido: {interval_minutes!r}.")
        try:
            interval_int = int(interval_minutes)
        except (TypeError, ValueError) as exc:
            raise NsrdbValidationError(
                f"Intervalo temporal inválido: {interval_minutes!r}."
            ) from exc
    else:
        interval_int = TMY_INTERVAL_MINUTES if mode_norm == "tmy" else DEFAULT_SY_INTERVAL_MIN

    if mode_norm == "tmy":
        if interval_int not in TMY_ALLOWED_INTERVALS_MIN:
            raise NsrdbValidationError(
                f"NSRDB PSM4 GOES TMY solo admite intervalo de {TMY_INTERVAL_MINUTES} min "
                f"(recibido: {interval_int} min)."
            )
        return lat, lon, "tmy", (), TMY_INTERVAL_MINUTES

    if interval_int not in SY_NSRDB_ALLOWED_INTERVALS_MIN:
        raise NsrdbValidationError(
            "NSRDB PSM4 GOES Aggregated (SY) solo admite intervalos "
            f"{SY_NSRDB_ALLOWED_INTERVALS_MIN} min (recibido: {interval_int} min). "
            "Usa carga CSV para 15 o 5 min."
        )
    years_tuple = _validate_sy_years(sy_years)
    return lat, lon, "sy", years_tuple, interval_int


def _default_pvlib_transport(
    *,
    kind: Literal["tmy", "aggregated"],
    url: str,
    latitude: float,
    longitude: float,
    api_key: str,
    email: str,
    year: str,
    time_step: int,
    leap_day: bool,
    map_variables: bool,
    timeout: float,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    if kind == "tmy":
        fetch_tmy = getattr(pvlib.iotools, "get_nsrdb_psm4_tmy", None)
        if not callable(fetch_tmy):
            raise NsrdbDownloadError(
                "pvlib.iotools.get_nsrdb_psm4_tmy no está disponible en este entorno."
            )
        df, meta = fetch_tmy(
            latitude=latitude,
            longitude=longitude,
            api_key=api_key,
            email=email,
            year=year,
            time_step=time_step,
            parameters=pvlib_psm4.PARAMETERS,
            leap_day=leap_day,
            map_variables=map_variables,
            url=url,
            timeout=timeout,
        )
        return df, dict(meta)

    fetch_agg = getattr(pvlib.iotools, "get_nsrdb_psm4_aggregated", None)
    if not callable(fetch_agg):
        raise NsrdbDownloadError(
            "pvlib.iotools.get_nsrdb_psm4_aggregated no está disponible en este entorno."
        )
    df, meta = fetch_agg(
        latitude=latitude,
        longitude=longitude,
        api_key=api_key,
        email=email,
        year=year,
        time_step=time_step,
        parameters=pvlib_psm4.PARAMETERS,
        leap_day=leap_day,
        map_variables=map_variables,
        url=url,
        timeout=timeout,
    )
    return df, dict(meta)


def _normalize_psm4_raw_frame(raw_df: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(raw_df, pd.DataFrame) or raw_df.empty:
        raise NsrdbDownloadError("La respuesta de NSRDB PSM4 no contiene filas climáticas.")

    missing = [col for col in WEATHER_INPUT_COLUMNS if col not in raw_df.columns]
    if missing:
        raise NsrdbDownloadError(
            "La respuesta de NSRDB PSM4 omitió columnas requeridas: " + ", ".join(missing)
        )

    cols_to_keep = list(WEATHER_INPUT_COLUMNS)
    has_datetime_index = isinstance(raw_df.index, pd.DatetimeIndex)
    if not has_datetime_index and "Time" in raw_df.columns:
        cols_to_keep = ["Time", *cols_to_keep]

    projected = raw_df.loc[:, cols_to_keep].copy()
    if has_datetime_index:
        idx_copy = projected.index.copy()
        idx_copy.name = "Time"
        projected.index = idx_copy
    return projected


def _sanitize_metadata(meta: Mapping[str, Any] | None) -> dict[str, Any]:
    if not meta:
        return {}
    cleaned: dict[str, Any] = {}
    for key, val in meta.items():
        key_str = str(key)
        if any(tok in key_str.lower() for tok in ("api_key", "email", "secret", "token")):
            continue
        if val is None or isinstance(val, (str, bool, int, float)):
            cleaned[key_str] = val
        elif hasattr(val, "item"):
            cleaned[key_str] = val.item()
        else:
            cleaned[key_str] = str(val)
    return cleaned


def weather_frame_to_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Serialize a validated S1 DataFrame (DatetimeIndex 'Time' + 14 inputs) to JSON records."""
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.name != "Time":
        raise WeatherValidationError("El DataFrame climático debe tener DatetimeIndex 'Time'.")

    int_cols = set(WEATHER_DATE_COLUMNS)
    times = frame.index.to_pydatetime()
    raw_records = frame.loc[:, list(WEATHER_INPUT_COLUMNS)].to_dict(orient="records")
    serialized: list[dict[str, Any]] = []
    for ts, row in zip(times, raw_records, strict=True):
        item: dict[str, Any] = {"Time": ts.isoformat()}
        for col in WEATHER_INPUT_COLUMNS:
            val = row[col]
            item[col] = int(val) if col in int_cols else float(val)
        serialized.append(item)
    return serialized


def download_nsrdb_weather(
    *,
    latitude: float,
    longitude: float,
    weather_mode: Literal["tmy", "sy"] = "tmy",
    sy_years: Sequence[int | str] | None = None,
    interval_minutes: int | None = None,
    timeout: float = DEFAULT_NSRDB_TIMEOUT_S,
    transport: NsrdbTransport | None = None,
    env: Mapping[str, str] | None = None,
) -> NsrdbWeatherResult:
    """Download and normalize NSRDB PSM4 GOES climate data into the in-memory weather contract.

    Unlike legacy/Primer_Funcion_Clima.py:152 (which passed leap_day=False for SY), SY
    requests pass leap_day=True so multi-year/leap-year series satisfy continuous-step
    validation in sunergy.weather.validate_sy_weather without synthetic gap filling.
    """
    lat, lon, mode_lit, years_tuple, interval_int = validate_nsrdb_request(
        latitude=latitude,
        longitude=longitude,
        weather_mode=weather_mode,
        sy_years=sy_years,
        interval_minutes=interval_minutes,
    )
    creds = resolve_nrel_credentials(env=env)
    active_transport = _default_pvlib_transport if transport is None else transport
    secrets = (creds.api_key, creds.email)

    if mode_lit == "tmy":
        try:
            raw_df, raw_meta = active_transport(
                kind="tmy",
                url=URL_PSM4_TMY,
                latitude=lat,
                longitude=lon,
                api_key=creds.api_key,
                email=creds.email,
                year="tmy",
                time_step=TMY_INTERVAL_MINUTES,
                leap_day=False,
                map_variables=True,
                timeout=timeout,
            )
            projected = _normalize_psm4_raw_frame(raw_df)
            validated = validate_tmy_weather(projected)
        except NsrdbError:
            raise
        except Exception as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            prefix = f"HTTP {status_code}: " if status_code is not None else ""
            safe_msg = sanitize_nsrdb_error_message(str(exc), secrets=secrets)
            raise NsrdbDownloadError(
                f"Error al descargar/validar TMY de NSRDB PSM4 GOES ({prefix}{safe_msg})."
            ) from None

        detected_years = tuple(sorted({int(y) for y in validated["Year"].tolist()}))
        return NsrdbWeatherResult(
            frame=validated,
            metadata=_sanitize_metadata(raw_meta),
            weather_mode="tmy",
            interval_minutes=TMY_INTERVAL_MINUTES,
            years=detected_years,
            endpoint_url=URL_PSM4_TMY,
        )

    yearly_frames: list[pd.DataFrame] = []
    last_meta: dict[str, Any] = {}
    for year_int in years_tuple:
        try:
            raw_df, raw_meta = active_transport(
                kind="aggregated",
                url=URL_PSM4_AGG,
                latitude=lat,
                longitude=lon,
                api_key=creds.api_key,
                email=creds.email,
                year=str(year_int),
                time_step=interval_int,
                leap_day=True,
                map_variables=True,
                timeout=timeout,
            )
            yearly_frames.append(_normalize_psm4_raw_frame(raw_df))
            last_meta = dict(raw_meta)
        except NsrdbError:
            raise
        except Exception as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            prefix = f"HTTP {status_code}: " if status_code is not None else ""
            safe_msg = sanitize_nsrdb_error_message(str(exc), secrets=secrets)
            raise NsrdbDownloadError(
                f"Error al descargar SY {year_int} ({interval_int} min) de NSRDB PSM4 GOES "
                f"({prefix}{safe_msg})."
            ) from None

    combined = yearly_frames[0] if len(yearly_frames) == 1 else pd.concat(yearly_frames)
    if isinstance(combined.index, pd.DatetimeIndex):
        idx_copy = combined.index.copy()
        idx_copy.name = "Time"
        combined.index = idx_copy

    try:
        validated = validate_sy_weather(combined, interval_minutes=interval_int)
    except Exception as exc:
        safe_msg = sanitize_nsrdb_error_message(str(exc), secrets=secrets)
        raise NsrdbDownloadError(f"Serie SY descargada de NSRDB inválida ({safe_msg}).") from None

    return NsrdbWeatherResult(
        frame=validated,
        metadata=_sanitize_metadata(last_meta),
        weather_mode="sy",
        interval_minutes=interval_int,
        years=years_tuple,
        endpoint_url=URL_PSM4_AGG,
    )
