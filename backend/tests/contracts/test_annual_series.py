"""Boundary rejection tests for AnnualSeries and AnnualRecord."""

from typing import Any

import pytest
from pydantic import ValidationError

from sunergy.contracts import ANNUAL_CAPTURE_COLUMNS, AnnualRecord, AnnualSeries

from .conftest import UTC, make_annual_row


@pytest.mark.parametrize("negative_pmax", [-0.01, -1.0, -250.0])
def test_annual_series_rejects_negative_pmax(
    annual_row: dict[str, Any], negative_pmax: float
) -> None:
    annual_row["Pmax_F"] = negative_pmax
    with pytest.raises(ValidationError) as exc_info:
        AnnualSeries.model_validate({"records": [annual_row]})

    assert any(err["loc"] == ("records", 0, "Pmax_F") for err in exc_info.value.errors())


def test_annual_series_rejects_ambiguous_pmax_key_without_suffix(
    annual_row: dict[str, Any],
) -> None:
    del annual_row["Pmax_F"]
    annual_row["Pmax"] = -10.0
    with pytest.raises(ValidationError):
        AnnualSeries.model_validate({"records": [annual_row]})


@pytest.mark.parametrize("missing_field", ANNUAL_CAPTURE_COLUMNS)
def test_annual_series_rejects_missing_required_column(
    annual_row: dict[str, Any], missing_field: str
) -> None:
    del annual_row[missing_field]
    with pytest.raises(ValidationError) as exc_info:
        AnnualSeries.model_validate({"records": [annual_row]})

    assert any(err["loc"] == ("records", 0, missing_field) for err in exc_info.value.errors())


def test_annual_series_rejects_empty_and_incoherent_timelines() -> None:
    with pytest.raises(ValidationError):
        AnnualSeries.model_validate({"records": []})

    row_a = make_annual_row(offset_hours=0)
    row_b_utc = make_annual_row(offset_hours=1, tz=UTC)

    with pytest.raises(ValidationError):
        AnnualSeries.model_validate({"records": [dict(row_a, Time="2019-01-01 12:30:00")]})

    with pytest.raises(ValidationError, match="unique"):
        AnnualSeries.model_validate({"records": [row_a, row_a]})

    with pytest.raises(ValidationError, match="UTC offset"):
        AnnualSeries.model_validate({"records": [row_a, row_b_utc]})

    with pytest.raises(ValidationError, match="Year/Month"):
        AnnualSeries.model_validate({"records": [dict(row_a, Month=2)]})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("Poa_global", -1.0),
        ("Gamma_F", 0.0),
        ("Gamma_F", -0.01),
        ("Isc0_F", -0.1),
        ("Voc_F", -0.1),
        ("Imax_F", -0.1),
        ("Vmax_F", -0.1),
        ("Pmax_F", float("nan")),
        ("Pmax_F", float("-inf")),
        ("T_Feinman", -273.15),
        ("AF", 0.0),
        ("Year", 2019.0),
        ("Month", 0),
    ],
)
def test_annual_record_rejects_invalid_values(
    annual_row: dict[str, Any], field: str, value: object
) -> None:
    annual_row[field] = value
    with pytest.raises(ValidationError):
        AnnualRecord.model_validate(annual_row)


@pytest.mark.parametrize("extra_field", ["ghi", "TFeinman", "Gamma_S", "Voc_NOCT"])
def test_annual_series_rejects_weather_or_uncaptured_columns(
    annual_row: dict[str, Any], extra_field: str
) -> None:
    annual_row[extra_field] = 1.0
    with pytest.raises(ValidationError):
        AnnualSeries.model_validate({"records": [annual_row]})
