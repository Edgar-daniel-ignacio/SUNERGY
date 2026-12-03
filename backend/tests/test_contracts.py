"""Contract tests for reconciled S0, S1-S3, S4, and S7 boundaries anchored to MVP captures."""

import csv
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from sunergy.contracts import (
    ANNUAL_CAPTURE_COLUMNS,
    PENDING_MEASUREMENT_BOOK_FIELDS,
    PLACA_LEGACY_KEYS,
    WEATHER_CAPTURE_COLUMNS,
    AnnualRecord,
    AnnualSeries,
    CapabilityResponse,
    CatalogModule,
    HealthResponse,
    ManualModule,
    MeasurementBook,
    ModuleIVRequest,
    OperatingPoint,
    Placa,
    Site,
    SourceRecord,
    UnavailableResponse,
    WeatherRecord,
    WeatherSeries,
)

ROOT = Path(__file__).resolve().parents[2]
MVP_FIXTURE = ROOT / "tests/fixtures/legacy/mvp"

WEATHER_INT_COLUMNS = frozenset({"Year", "Month", "Day", "Hour", "Minute"})
ANNUAL_INT_COLUMNS = frozenset({"Year", "Month"})


def _load_weather_rows(limit: int | None = None) -> tuple[list[str], list[dict[str, Any]]]:
    with (MVP_FIXTURE / "g_2019_8760.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None
        header = list(reader.fieldnames)
        rows: list[dict[str, Any]] = []
        for idx, raw in enumerate(reader):
            if limit is not None and idx >= limit:
                break
            row: dict[str, Any] = {"Time": raw[""]}
            for col in WEATHER_CAPTURE_COLUMNS:
                row[col] = int(raw[col]) if col in WEATHER_INT_COLUMNS else float(raw[col])
            rows.append(row)
    return header, rows


def _load_annual_rows(limit: int | None = None) -> tuple[list[str], list[dict[str, Any]]]:
    with (MVP_FIXTURE / "PE_2019_8760.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None
        header = list(reader.fieldnames)
        rows: list[dict[str, Any]] = []
        for idx, raw in enumerate(reader):
            if limit is not None and idx >= limit:
                break
            row: dict[str, Any] = {"Time": raw["Time"]}
            for col in ANNUAL_CAPTURE_COLUMNS[1:]:
                row[col] = int(raw[col]) if col in ANNUAL_INT_COLUMNS else float(raw[col])
            rows.append(row)
    return header, rows


def _prueba_temixco_payload() -> dict[str, Any]:
    return {
        "p_max_w": 250.0,
        "v_mp_v": 30.12,
        "i_mp_a": 8.3,
        "v_oc_v": 37.85,
        "i_sc_a": 8.65,
        "alpha_sc_percent_per_c": 0.01,
        "beta_voc_percent_per_c": -0.31,
        "gamma_pmp_percent_per_c": -0.5,
        "cells_in_series": 60,
        "temp_ref_c": 25.0,
        "cell_type": "polySi",
        "noct_c": 43.0,
    }


def test_previous_contracts_coexist_intact() -> None:
    existing = (
        Site,
        SourceRecord,
        ManualModule,
        CatalogModule,
        OperatingPoint,
        ModuleIVRequest,
        HealthResponse,
        CapabilityResponse,
        UnavailableResponse,
    )
    assert all(model is not None for model in existing)
    assert HealthResponse(version="0.1.0").status == "ok"


def test_placa_accepts_prueba_temixco_preset_and_declares_coefficient_units() -> None:
    assert len(PLACA_LEGACY_KEYS) == 14
    placa = Placa.model_validate(_prueba_temixco_payload())
    assert placa.p_max_w == 250.0
    assert placa.v_mp_v == 30.12
    assert placa.i_mp_a == 8.3
    assert placa.v_oc_v == 37.85
    assert placa.i_sc_a == 8.65
    assert placa.alpha_sc_percent_per_c == 0.01
    assert placa.beta_voc_percent_per_c == -0.31
    assert placa.gamma_pmp_percent_per_c == -0.5
    assert placa.cells_in_series == 60
    assert placa.temp_ref_c == 25.0
    assert placa.cell_type == "polySi"
    assert placa.area_m2 == 1.33
    assert placa.boltzmann_j_per_k == 1.380649e-23
    assert placa.elementary_charge_c == 1.602176634e-19
    assert placa.noct_c == 43.0

    for name in ("alpha_sc_percent_per_c", "beta_voc_percent_per_c", "gamma_pmp_percent_per_c"):
        description = Placa.model_fields[name].description or ""
        assert "%/degC" in description


def test_placa_normalizes_prueba_temixco_float_cells_in_series() -> None:
    payload = _prueba_temixco_payload()
    payload["cells_in_series"] = 60.0
    placa = Placa.model_validate(payload)
    assert placa.cells_in_series == 60
    assert type(placa.cells_in_series) is int


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("v_mp_v", 37.85),
        ("i_mp_a", 8.65),
        ("cells_in_series", 60.5),
        ("temp_ref_c", -273.15),
        ("noct_c", 20.0),
        ("alpha_sc_percent_per_c", float("nan")),
    ],
)
def test_placa_rejects_invalid_values(field: str, value: object) -> None:
    payload = _prueba_temixco_payload()
    payload[field] = value
    with pytest.raises(ValidationError):
        Placa.model_validate(payload)


def test_placa_rejects_unitless_legacy_coefficient_keys() -> None:
    payload = _prueba_temixco_payload()
    payload["alpha"] = 0.01
    with pytest.raises(ValidationError):
        Placa.model_validate(payload)


def test_weather_series_matches_captured_g_2019_8760() -> None:
    header, rows = _load_weather_rows()
    assert header == ["", *WEATHER_CAPTURE_COLUMNS]
    assert tuple(WeatherRecord.model_fields) == ("Time", *WEATHER_CAPTURE_COLUMNS)

    series = WeatherSeries.model_validate({"records": rows})
    assert len(series.records) == 8760
    assert series.records[0].Year == 2019
    assert series.records[-1].Year == 2024


@pytest.mark.parametrize("missing_column", ["ghi", "Poa_global", "TFeinman", "Time"])
def test_weather_series_rejects_missing_captured_column(missing_column: str) -> None:
    _, rows = _load_weather_rows(limit=1)
    del rows[0][missing_column]
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": rows})


@pytest.mark.parametrize("uncaptured_column", ["Tsandia", "NOCT", "Gamma_F"])
def test_weather_series_rejects_uncaptured_columns(uncaptured_column: str) -> None:
    _, rows = _load_weather_rows(limit=1)
    rows[0][uncaptured_column] = 25.0
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": rows})


def test_weather_series_rejects_timeline_and_component_inconsistencies() -> None:
    _, rows = _load_weather_rows(limit=2)

    naive = dict(rows[0], Time="2019-01-01 00:30:00")
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": [naive]})

    mismatched_year = dict(rows[0], Year=2020)
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": [mismatched_year]})

    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": [rows[0], rows[0]]})

    other_offset = dict(rows[1], Time="2019-01-01 01:30:00+00:00")
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": [rows[0], other_offset]})


def test_annual_series_matches_captured_pe_2019_8760() -> None:
    header, rows = _load_annual_rows()
    assert header == list(ANNUAL_CAPTURE_COLUMNS)
    assert tuple(AnnualRecord.model_fields) == ANNUAL_CAPTURE_COLUMNS

    series = AnnualSeries.model_validate({"records": rows})
    assert len(series.records) == 8760
    assert series.records[0].Pmax_F == 0.0
    assert series.records[12].Pmax_F > 200.0


@pytest.mark.parametrize("missing_column", ["Gamma_F", "Isc0_F", "Pmax_F", "T_Feinman", "AF"])
def test_annual_series_rejects_missing_captured_column(missing_column: str) -> None:
    _, rows = _load_annual_rows(limit=1)
    del rows[0][missing_column]
    with pytest.raises(ValidationError):
        AnnualSeries.model_validate({"records": rows})


@pytest.mark.parametrize("uncaptured_column", ["Gamma_S", "Voc_NOCT", "TFeinman", "ghi"])
def test_annual_series_rejects_uncaptured_or_weather_columns(uncaptured_column: str) -> None:
    _, rows = _load_annual_rows(limit=1)
    rows[0][uncaptured_column] = 1.0
    with pytest.raises(ValidationError):
        AnnualSeries.model_validate({"records": rows})


def test_weather_and_annual_series_remain_separate_contracts() -> None:
    _, weather_rows = _load_weather_rows(limit=1)
    _, annual_rows = _load_annual_rows(limit=1)

    assert not issubclass(WeatherSeries, AnnualSeries)
    assert not issubclass(AnnualSeries, WeatherSeries)
    assert set(WeatherRecord.model_fields) != set(AnnualRecord.model_fields)
    with pytest.raises(ValidationError):
        WeatherSeries.model_validate({"records": annual_rows})
    with pytest.raises(ValidationError):
        AnnualSeries.model_validate({"records": weather_rows})


def test_measurement_book_is_explicitly_unvalidated_with_pending_fields() -> None:
    book = MeasurementBook()
    assert book.capture_validation_status == "unvalidated_against_capture"
    assert book.pending_fields == PENDING_MEASUREMENT_BOOK_FIELDS
    assert book.source_record is None
    assert book.module_identity is None
    assert book.sheet_names is None

    with_sheets = MeasurementBook(sheet_names=("IV1", "IV2", "Info"))
    assert with_sheets.info_sheet_name == "Info"

    with pytest.raises(ValidationError):
        MeasurementBook.model_validate({"capture_validation_status": "validated"})

    with pytest.raises(ValidationError):
        MeasurementBook.model_validate({"pending_fields": ("info_rows",)})

    with pytest.raises(ValidationError):
        MeasurementBook.model_validate({"sheet_names": ("IV1", "IV2")})

    with pytest.raises(ValidationError):
        MeasurementBook.model_validate({"sheet_names": ("Info", "Info")})

    with pytest.raises(ValidationError):
        MeasurementBook.model_validate({"info_rows": []})
