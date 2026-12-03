"""Simulation boundary and legacy B-09 reproduction tests (F2-020)."""

from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest
from fastapi.testclient import TestClient

from sunergy.api import app
from sunergy.application import reproduce_legacy_iv, request_module_iv
from sunergy.compatibility import LegacyIVRequest, LegacyIVResponse
from sunergy.contracts import ModuleIVRequest, Placa
from sunergy.electrical import calculate_electrical_series
from sunergy.iv import (
    CI2_TABLE_COLUMNS,
    LEGACY_IV_GRID_POINTS,
    calculate_ci2_iv,
)
from sunergy.measurements import MeasuredCurve
from sunergy.model import LegacyCalculationError
from sunergy.physics import OperatingCondition, SimulationUnavailable, simulate_module_iv
from sunergy.plate import ManualPlateInput, build_manual_plate, build_preset_plate
from sunergy.thermal import (
    FaimanParameters,
    NoctParameters,
    SandiaParameters,
    calculate_thermal_series,
)


def _sample_annual_frame(placa: Placa) -> pd.DataFrame:
    times = pd.date_range("2019-06-01 11:00:00-06:00", periods=4, freq="1h", name="Time")
    poa_frame = pd.DataFrame(
        {
            "Year": times.year,
            "Month": times.month,
            "Day": times.day,
            "Hour": times.hour,
            "Minute": times.minute,
            "temp_air": [24.0, 26.0, 28.0, 25.0],
            "temp_dew": [10.0, 10.5, 11.0, 10.0],
            "dhi": [110.0, 125.0, 130.0, 115.0],
            "dni": [650.0, 820.0, 880.0, 700.0],
            "ghi": [640.0, 840.0, 910.0, 710.0],
            "albedo": [0.2, 0.2, 0.2, 0.2],
            "pressure": [875.0, 875.0, 875.0, 875.0],
            "wind_direction": [180.0, 180.0, 180.0, 180.0],
            "wind_speed": [2.0, 2.5, 1.8, 2.2],
            "Poa_global": [700.0, 920.0, 995.0, 770.0],
            "Poa_direct": [590.0, 795.0, 865.0, 655.0],
            "Poa_diffuse": [110.0, 125.0, 130.0, 115.0],
            "Poa_sky_diffuse": [100.0, 113.0, 118.0, 105.0],
            "Poa_ground_diffuse": [10.0, 12.0, 12.0, 10.0],
        },
        index=times,
    )
    thermal = calculate_thermal_series(
        poa_frame,
        (FaimanParameters(25.0, 6.84), SandiaParameters(1), NoctParameters(43.0)),
    )
    return calculate_electrical_series(thermal, placa, combination="F+S+N").primary.frame


def _sample_measured_curve(placa: Placa) -> MeasuredCurve:
    v = np.linspace(0.0, placa.v_oc_v * 0.96, 20)
    i = placa.i_sc_a * (1.0 - (v / v[-1]) ** 6)
    i[-1] = 0.0
    p = v * i
    return MeasuredCurve(
        sheet_name="M2",
        curve_id="M2",
        volts=tuple(float(val) for val in v),
        amps=tuple(float(val) for val in i),
        watts=tuple(float(val) for val in p),
    )


def _valid_compatibility_payload(placa: Placa) -> dict[str, Any]:
    return {
        "model_id": "legacy-iv-r-v1",
        "module": {
            "p_mp_w": placa.p_max_w,
            "v_mp_v": placa.v_mp_v,
            "i_mp_a": placa.i_mp_a,
            "v_oc_v": placa.v_oc_v,
            "i_sc_a": placa.i_sc_a,
            "alpha_sc_percent_per_c": placa.alpha_sc_percent_per_c,
            "beta_voc_percent_per_c": placa.beta_voc_percent_per_c,
            "gamma_pmp_percent_per_c": placa.gamma_pmp_percent_per_c,
            "cells_in_series": placa.cells_in_series,
            "source_reference_temperature_c": placa.temp_ref_c,
            "source_cell_type": placa.cell_type,
        },
        "cases": [
            {
                "condition_id": "MaxPower",
                "effective_irradiance_w_m2": 980.0,
                "cell_temperature_c": 42.0,
                "comparison_i_sc_a": 8.7,
                "comparison_v_oc_v": 35.1,
                "comparison_i_mp_a": 8.21,
                "comparison_v_mp_v": 27.6,
                "comparison_p_mp_w": 226.5,
            }
        ],
    }


def _valid_forward_payload() -> dict[str, Any]:
    return {
        "site": {
            "latitude_deg": 18.84045,
            "longitude_deg": -99.23625,
            "timezone": "America/Mexico_City",
        },
        "module": {
            "kind": "manual",
            "name": "Temixco-forward-check",
            "cell_type": "polySi",
            "cells_in_series": 60,
            "v_mp_v": 30.12,
            "i_mp_a": 8.3,
            "v_oc_v": 37.85,
            "i_sc_a": 8.65,
            "alpha_sc_a_per_c": (0.01 / 100.0) * 8.65,
            "beta_voc_v_per_c": (-0.31 / 100.0) * 37.85,
            "gamma_pmp_percent_per_c": -0.5,
            "reference_irradiance_w_m2": 1000.0,
            "reference_cell_temperature_c": 25.0,
        },
        "operating_point": {"effective_irradiance_w_m2": 980.0, "cell_temperature_c": 42.0},
        "model_id": "pending-forward-iv-v1",
    }


def test_ci2_reproduces_legacy_b09_scalar_minus_list_by_dataframe_dtype() -> None:
    placa = build_manual_plate(
        ManualPlateInput(
            p_max_w=570.0,
            v_mp_v=38.5,
            i_mp_a=14.79,
            v_oc_v=45.8,
            i_sc_a=15.85,
            alpha_sc_percent_per_c=0.04,
            beta_voc_percent_per_c=-0.25,
            gamma_pmp_percent_per_c=-0.34,
            cells_in_series=66,
            temp_ref_c=27.5,
            cell_type="monoSi",
            noct_c=45.0,
        )
    )
    annual = _sample_annual_frame(placa)
    measured = _sample_measured_curve(placa)
    measured_float64 = measured.to_dataframe()
    measured_object = measured_float64.astype(object)
    assert isinstance(measured_float64["Amps"].iloc[0], np.floating)
    assert type(measured_object["Amps"].iloc[0]) is float

    res_curve = calculate_ci2_iv(
        placa,
        annual,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measured_curve=measured,
        selection="F+S+N",
    )
    res_float64 = calculate_ci2_iv(
        placa,
        annual,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measured_curve=measured_float64,
        selection="F+S+N",
    )
    assert res_float64.table_columns == CI2_TABLE_COLUMNS
    assert res_float64.table_records == res_curve.table_records

    with pytest.raises(TypeError, match="unsupported operand type"):
        calculate_ci2_iv(
            placa,
            annual,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=measured_object,
            selection="F+S+N",
        )


def test_compatibility_simulation_produces_results_and_declared_failures() -> None:
    placa = build_preset_plate()
    valid_payload = _valid_compatibility_payload(placa)
    response_obj = reproduce_legacy_iv(LegacyIVRequest.model_validate(valid_payload))
    assert isinstance(response_obj, LegacyIVResponse)
    assert len(response_obj.cases) == 1
    assert len(response_obj.cases[0].voltage_v) == LEGACY_IV_GRID_POINTS
    assert len(response_obj.cases[0].current_a) == LEGACY_IV_GRID_POINTS

    unsolvable_payload = _valid_compatibility_payload(placa)
    unsolvable_payload["module"]["v_mp_v"] = 37.849
    unsolvable_payload["module"]["i_mp_a"] = 8.649
    with pytest.raises(LegacyCalculationError):
        reproduce_legacy_iv(LegacyIVRequest.model_validate(unsolvable_payload))

    invalid_schema_payload = _valid_compatibility_payload(placa)
    invalid_schema_payload["cases"][0]["effective_irradiance_w_m2"] = 0.0

    with TestClient(app) as client:
        ok_resp = client.post("/api/v1/compatibility/iv-r", json=valid_payload)
        assert ok_resp.status_code == 200
        assert ok_resp.json() == response_obj.model_dump()

        calc_fail = client.post("/api/v1/compatibility/iv-r", json=unsolvable_payload)
        assert calc_fail.status_code == 400
        assert calc_fail.json()["code"] == "legacy_iv_calculation_failed"
        assert "cases" not in calc_fail.json()

        schema_fail = client.post("/api/v1/compatibility/iv-r", json=invalid_schema_payload)
        assert schema_fail.status_code == 422


def test_general_module_iv_boundary_remains_501_pending_formula_decisions() -> None:
    payload = _valid_forward_payload()
    with pytest.raises(SimulationUnavailable):
        simulate_module_iv(OperatingCondition(980.0, 42.0), model_id="pending-forward-iv-v1")
    with pytest.raises(SimulationUnavailable):
        request_module_iv(ModuleIVRequest.model_validate(payload))

    invalid_payload = _valid_forward_payload()
    invalid_payload["operating_point"]["effective_irradiance_w_m2"] = -1.0

    with TestClient(app) as client:
        unavail = client.post("/api/v1/module-iv", json=payload)
        assert unavail.status_code == 501
        assert unavail.json()["code"] == "module_iv_not_implemented"

        bad_schema = client.post("/api/v1/module-iv", json=invalid_payload)
        assert bad_schema.status_code == 422
