"""Shared valid-payload builders for boundary rejection tests."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

TZ_MINUS_6 = timezone(timedelta(hours=-6))


def make_weather_row(offset_hours: int = 0, tz: timezone = TZ_MINUS_6) -> dict[str, Any]:
    dt = datetime(2019, 1, 1, 12, 30, tzinfo=tz) + timedelta(hours=offset_hours)
    return {
        "Time": dt.isoformat(),
        "Year": dt.year,
        "Month": dt.month,
        "Day": dt.day,
        "Hour": dt.hour,
        "Minute": dt.minute,
        "temp_air": 21.5,
        "temp_dew": 8.0,
        "dhi": 120.0,
        "dni": 650.0,
        "ghi": 580.0,
        "albedo": 0.2,
        "pressure": 875.0,
        "wind_direction": 180.0,
        "wind_speed": 2.4,
        "Poa_global": 620.0,
        "Poa_direct": 500.0,
        "Poa_diffuse": 120.0,
        "Poa_sky_diffuse": 110.0,
        "Poa_ground_diffuse": 10.0,
        "TFeinman": 35.0,
    }


def make_annual_row(offset_hours: int = 0, tz: timezone = TZ_MINUS_6) -> dict[str, Any]:
    dt = datetime(2019, 1, 1, 12, 30, tzinfo=tz) + timedelta(hours=offset_hours)
    return {
        "Time": dt.isoformat(),
        "Poa_global": 620.0,
        "Year": dt.year,
        "Month": dt.month,
        "Gamma_F": 0.04,
        "Isc0_F": 5.4,
        "Voc_F": 36.2,
        "Imax_F": 5.1,
        "Vmax_F": 29.4,
        "Pmax_F": 149.94,
        "T_Feinman": 35.0,
        "AF": 1.5,
    }


def make_placa_payload() -> dict[str, Any]:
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


def make_module_iv_request_payload() -> dict[str, Any]:
    return {
        "site": {"latitude_deg": 18.84045, "longitude_deg": -99.23625, "timezone": "Etc/UTC"},
        "module": {
            "kind": "manual",
            "name": "Synthetic Test Module",
            "cell_type": "polySi",
            "cells_in_series": 60,
            "v_mp_v": 30.12,
            "i_mp_a": 8.3,
            "v_oc_v": 37.85,
            "i_sc_a": 8.65,
            "alpha_sc_a_per_c": 0.000865,
            "beta_voc_v_per_c": -0.117,
            "gamma_pmp_percent_per_c": -0.5,
            "reference_irradiance_w_m2": 1000.0,
            "reference_cell_temperature_c": 25.0,
        },
        "operating_point": {"effective_irradiance_w_m2": 800.0, "cell_temperature_c": 40.0},
        "model_id": "synthetic-unimplemented-v1",
    }


@pytest.fixture
def weather_row() -> dict[str, Any]:
    return make_weather_row()


@pytest.fixture
def annual_row() -> dict[str, Any]:
    return make_annual_row()


@pytest.fixture
def placa_payload() -> dict[str, Any]:
    return make_placa_payload()


@pytest.fixture
def module_iv_request_payload() -> dict[str, Any]:
    return make_module_iv_request_payload()


__all__ = [
    "TZ_MINUS_6",
    "UTC",
    "make_annual_row",
    "make_module_iv_request_payload",
    "make_placa_payload",
    "make_weather_row",
]
