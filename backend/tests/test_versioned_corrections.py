"""Opt-in B-05 and B-09 corrections. Synthetic cases establish no measured parity."""

from hashlib import sha256

import pandas as pd  # type: ignore[import-untyped]
import pytest

from sunergy.contracts import MeasurementBook
from sunergy.electrical import (
    ELECTRICAL_COMBINATIONS,
    ElectricalCombinationKey,
    calculate_electrical_series,
)
from sunergy.iv import (
    IVCalculationError,
    IVValidationError,
    calculate_ci2_iv,
    calculate_ci_iv,
    normalize_pe_conditions,
)
from sunergy.measurements import LoadedMeasurementBook, MeasuredCurve, MeasurementInfoRow
from sunergy.plate import build_preset_plate
from sunergy.summary import build_summary

CURVE = MeasuredCurve(
    sheet_name="IV1",
    curve_id="IV1",
    volts=(0.0, 10.0, 30.0, 37.0),
    amps=(8.5, 8.6, 8.0, 0.0),
    watts=(0.0, 86.0, 240.0, 0.0),
)


@pytest.fixture(scope="module")
def annual() -> pd.DataFrame:
    time = pd.date_range("2024-06-21 10:00-06:00", periods=3, freq="h", name="Time")
    thermal = pd.DataFrame(
        {
            "Year": time.year,
            "Month": time.month,
            "Poa_global": [500.0, 900.0, 760.0],
            "TFeinman": [30.0, 41.0, 35.0],
            "Tsandia": [31.0, 40.0, 36.0],
            "NOCT": [32.0, 42.0, 37.0],
        },
        index=time,
    )
    return calculate_electrical_series(
        thermal, build_preset_plate(), combination="F+S+N"
    ).primary.frame


@pytest.mark.parametrize("selection", ELECTRICAL_COMBINATIONS)
def test_v2_labels_only_maximum_operating_voltage(
    annual: pd.DataFrame, selection: ElectricalCombinationKey
) -> None:
    module = build_summary(annual, combination=selection).primary
    original = module.resume
    corrected = module.curve_conditions_frame_v2
    names = {"faiman": "Faiman", "sandia": "Sandia", "noct": "NOCT"}
    columns = {"faiman": "Vmax_F", "sandia": "Vmax_S", "noct": "Vmax_NOCT"}
    expected = original.copy()
    for index, row in enumerate(module.curve_condition_rows):
        if row.condition_kind == "vmax":
            assert original.at[index, "Condiciones"].lower().startswith("temperatura minima")
            assert row.vm_v == annual[columns[row.model_key]].max()
            suffix = f" {names[row.model_key]}" if "+" in selection else ""
            expected.at[index, "Condiciones"] = "Voltaje máximo de operación" + suffix
    changed = corrected["Condiciones"] != original["Condiciones"]
    assert changed.sum() == len(ELECTRICAL_COMBINATIONS[selection].models)
    pd.testing.assert_frame_equal(corrected, expected, check_exact=True)
    pd.testing.assert_frame_equal(module.resume, original, check_exact=True)
    assert [c.condition_id for c in normalize_pe_conditions(corrected)] == list(
        expected["Condiciones"]
    )


@pytest.mark.parametrize("selection", ELECTRICAL_COMBINATIONS)
def test_numeric_v2_handles_object_scalars_without_changing_the_error_definition(
    annual: pd.DataFrame, selection: ElectricalCombinationKey
) -> None:
    plate = build_preset_plate()
    measured = CURVE.to_dataframe().astype(object)
    assert type(measured["Amps"].iloc[0]) is float
    original = calculate_ci2_iv(
        plate,
        annual,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measured_curve=CURVE.to_dataframe(),
        selection=selection,
    )
    result = calculate_ci2_iv(
        plate,
        annual,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measured_curve=measured,
        selection=selection,
        error_profile="numeric-v2",
    )
    assert result.effective_assumptions["ci2_error_profile"] == "numeric-v2"
    assert "ci2_error_profile" not in original.effective_assumptions
    assert original.matched_annual_indices == result.matched_annual_indices
    assert original.table_records == result.table_records
    pd.testing.assert_frame_equal(measured, CURVE.to_dataframe().astype(object), check_exact=True)
    # Endpoint Isc (8.5 A) differs from max current (8.6 A).
    references = (8.5, 37.0, 8.0, 30.0, 240.0)
    for row, curve in zip(result.table_records, result.simulated_curves, strict=True):
        simulated = (curve.i_sc_a, curve.v_oc_v, curve.i_mp_a, curve.v_mp_v, curve.p_mp_w)
        assert row[1:] == tuple(
            round(abs(ref - value) / ref * 100, 2)
            for ref, value in zip(references, simulated, strict=True)
        )


@pytest.mark.parametrize(
    ("value", "error"),
    [(0.0, IVCalculationError), (1e-305, IVCalculationError), (float("nan"), IVValidationError)],
)
def test_numeric_v2_rejects_invalid_denominators(
    annual: pd.DataFrame, value: float, error: type[Exception]
) -> None:
    measured = CURVE.to_dataframe().astype(object)
    measured.at[0, "Amps"] = value
    with pytest.raises(error):
        calculate_ci2_iv(
            build_preset_plate(),
            annual,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=measured,
            selection="F",
            error_profile="numeric-v2",
        )


def test_two_module_ci_preserves_identity_check_and_applies_v2_to_ci2(annual: pd.DataFrame) -> None:
    plate = build_preset_plate()
    raw = b"synthetic"
    info = MeasurementInfoRow(
        row_index=1,
        curve_sheet_name="IV1",
        curve_id="IV1",
        voc_v=37.0,
        irrad1_w_m2=980.0,
        temp1_c=42.0,
        temp2_c=42.0,
        isc_a=8.5,
        power_w=240.0,
        normalized=None,
        date_time=None,
        raw_fields={},
    )
    book = LoadedMeasurementBook(
        raw_bytes=raw,
        sha256=sha256(raw).hexdigest(),
        byte_length=len(raw),
        sheet_names=("Info", "IV1"),
        info_sheet_name="Info",
        info_columns=(),
        info_rows=(info,),
        curves=(CURVE,),
        module_identity="A",
        source_path=None,
        contract=MeasurementBook(module_identity="A", sheet_names=("Info", "IV1")),
    )
    result = calculate_ci_iv(
        plate,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measurement_book=book,
        plate_identity="A",
        require_explicit_identity=True,
        second_placa=plate,
        second_annual_series=annual,
        second_measured_curve=CURVE.to_dataframe().astype(object),
        second_selection="F",
        ci2_error_profile="numeric-v2",
    )
    assert result.primary.identity_validation and result.primary.identity_validation.passed
    assert result.secondary is not None
    assert result.secondary.effective_assumptions["ci2_error_profile"] == "numeric-v2"
