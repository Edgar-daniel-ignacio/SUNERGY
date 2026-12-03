"""Boundary rejection tests for WeatherSeries and WeatherRecord."""

from typing import Any

import pytest
from pydantic import ValidationError

from sunergy.contracts import WEATHER_CAPTURE_COLUMNS, WeatherRecord, WeatherSeries

from .conftest import UTC, make_weather_row


def test_weather_series_rejects_missing_ghi_with_field_name_in_error(
    weather_row: dict[str, Any],
) -> None:
    del weather_row["ghi"]
    with pytest.raises(ValidationError) as exc_info:
        WeatherSeries.model_validate({"records": [weather_row]})

    errors = exc_info.value.errors()
    assert any(err["loc"] == ("records", 0, "ghi") and err["type"] == "missing" for err in errors)
    assert "ghi" in str(exc_info.value)


@pytest.mark.parametrize("missing_field", ["Time", *WEATHER_CAPTURE_COLUMNS])
def test_weather_series_rejects_any_missing_required_field(
    weather_row: dict[str, Any], missing_field: str
) -> None:
    del weather_row[missing_field]
    with pytest.raises(ValidationError) as exc_info:
        WeatherSeries.model_validate({"records": [weather_row]})

    assert any(err["loc"] == ("records", 0, missing_field) for err in exc_info.value.errors())


def test_weather_series_rejects_columnar_series_with_mismatched_lengths() -> None:
    row_a = make_weather_row(offset_hours=0)
    row_b = make_weather_row(offset_hours=1)
    columnar_payload: dict[str, list[Any]] = {
        key: [row_a[key], row_b[key]] for key in ("Time", *WEATHER_CAPTURE_COLUMNS)
    }
    columnar_payload["ghi"] = [row_a["ghi"]]

    with pytest.raises(ValidationError):
        WeatherSeries.model_validate(columnar_payload)


def test_weather_series_rejects_records_with_unequal_column_presence() -> None:
    row_a = make_weather_row(offset_hours=0)
    row_b = make_weather_row(offset_hours=1)
    del row_b["ghi"]

    with pytest.raises(ValidationError) as exc_info:
        WeatherSeries.model_validate({"records": [row_a, row_b]})

    assert any(err["loc"] == ("records", 1, "ghi") for err in exc_info.value.errors())


def test_weather_series_rejects_empty_records() -> None:
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": []})


def test_weather_series_rejects_timeline_inconsistencies() -> None:
    row_a = make_weather_row(offset_hours=0)
    row_b = make_weather_row(offset_hours=1)

    naive_row = dict(row_a, Time="2019-01-01 12:30:00")
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": [naive_row]})

    with pytest.raises(ValidationError, match="unique"):
        WeatherSeries.model_validate({"records": [row_a, row_a]})

    row_b_utc = make_weather_row(offset_hours=1, tz=UTC)
    with pytest.raises(ValidationError, match="UTC offset"):
        WeatherSeries.model_validate({"records": [row_a, row_b_utc]})

    mismatched_hour = dict(row_b, Hour=(row_b["Hour"] + 1) % 24)
    with pytest.raises(ValidationError, match="Year/Month/Day/Hour/Minute"):
        WeatherSeries.model_validate({"records": [row_a, mismatched_hour]})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ghi", -0.1),
        ("dhi", -1.0),
        ("dni", -1.0),
        ("Poa_global", -0.5),
        ("Poa_direct", -0.5),
        ("Poa_diffuse", -0.5),
        ("Poa_sky_diffuse", -0.5),
        ("Poa_ground_diffuse", -0.5),
        ("albedo", -0.01),
        ("albedo", 1.01),
        ("pressure", 0.0),
        ("wind_direction", -1.0),
        ("wind_direction", 360.1),
        ("wind_speed", -0.1),
        ("temp_air", -273.15),
        ("temp_dew", -300.0),
        ("TFeinman", -273.15),
        ("ghi", float("nan")),
        ("temp_air", float("inf")),
        ("Year", 2019.0),
        ("Month", 13),
    ],
)
def test_weather_record_rejects_out_of_range_or_invalid_types(
    weather_row: dict[str, Any], field: str, value: object
) -> None:
    weather_row[field] = value
    with pytest.raises(ValidationError):
        WeatherRecord.model_validate(weather_row)


@pytest.mark.parametrize("extra_field", ["Tsandia", "NOCT", "Gamma_F", "unexpected"])
def test_weather_series_rejects_extra_or_uncaptured_fields(
    weather_row: dict[str, Any], extra_field: str
) -> None:
    weather_row[extra_field] = 25.0
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": [weather_row]})
