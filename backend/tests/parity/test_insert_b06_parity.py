"""Regression and parity tests for legacy S0 INSERT / B-06 capture and plate.py fix.

CAPTURA LEGACY (B-06):
- Verifies the offline CaptureManifest (`tests/fixtures/legacy/s0/insert_b06/meta.json`) and
  pinned AST execution capture (`tests/fixtures/legacy/s0/insert_b06/outputs.json`) showing that
  legacy `'INSERT'` paths route to `Input_File_DIV_Mac_Informe.Placa_Prueba:982-1015` and
  discard all 11 user-supplied parameters, returning the 250 W `Prueba(Temixco)` C-06 dict.

CORRECCIÓN EN `sunergy.plate`:
- Verifies `ManualPlateInput`, `build_manual_plate`, `build_plate`, `build_plates`, and
  `build_c06_plates` preserve all 11 supplied manual parameters (1 and 2 modules) instead of
  collapsing to the captured legacy 250 W `returned_c06`, while `build_preset_plate` /
  `build_preset_bundle` (`kind='preset'`) retain exact parity with `Prueba(Temixco)`.
"""

import json
import socket
from pathlib import Path
from typing import Any, Final

import pytest

from sunergy.contracts import PLACA_LEGACY_KEYS, Placa
from sunergy.plate import (
    LEGACY_AREA_M2,
    LEGACY_BOLTZMANN_J_PER_K,
    LEGACY_ELEMENTARY_CHARGE_C,
    PRUEBA_TEMIXCO_RAW,
    ManualPlateInput,
    PresetPlateInput,
    build_c06_plates,
    build_manual_plate,
    build_plate,
    build_plates,
    build_preset_bundle,
    build_preset_plate,
    placa_to_c06,
)
from sunergy.regression import CaptureManifest, verify_capture_artifacts

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
INSERT_CAPTURE_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/s0/insert_b06"
INSERT_INPUTS_JSON: Final[Path] = INSERT_CAPTURE_DIR / "inputs.json"
INSERT_OUTPUTS_JSON: Final[Path] = INSERT_CAPTURE_DIR / "outputs.json"
INSERT_META_JSON: Final[Path] = INSERT_CAPTURE_DIR / "meta.json"
PRESET_CAPTURE_JSON: Final[Path] = ROOT / "tests/fixtures/legacy/s0/s0_placa_temixco.json"

SUPPLIED_TO_MANUAL_FIELD: Final[tuple[tuple[str, str, str], ...]] = (
    ("Pmax0", "p_max_w", "Pmax"),
    ("Vmax60", "v_mp_v", "Vmax60"),
    ("Imax0", "i_mp_a", "Imax"),
    ("Voc0", "v_oc_v", "Voc"),
    ("Isc0", "i_sc_a", "Isc"),
    ("alpha", "alpha_sc_percent_per_c", "alpha"),
    ("beta", "beta_voc_percent_per_c", "beta"),
    ("deltha", "gamma_pmp_percent_per_c", "deltha"),
    ("cells_in_series", "cells_in_series", "cells_in_series"),
    ("temp_ref", "temp_ref_c", "temp_ref"),
    ("celltype", "cell_type", "cell_type"),
)


def _load_verified_insert_capture() -> tuple[CaptureManifest, dict[str, Any], dict[str, Any]]:
    manifest = CaptureManifest.model_validate_json(INSERT_META_JSON.read_bytes())
    verify_capture_artifacts(ROOT, manifest)
    inputs = json.loads(INSERT_INPUTS_JSON.read_text(encoding="utf-8"))
    outputs = json.loads(INSERT_OUTPUTS_JSON.read_text(encoding="utf-8"))
    return manifest, inputs, outputs


def _to_manual_payload(supplied: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {"kind": "manual"}
    for supplied_key, manual_attr, _ in SUPPLIED_TO_MANUAL_FIELD:
        payload[manual_attr] = supplied[supplied_key]
    return payload


def _assert_manual_plate_preserves_inputs_over_b06(
    supplied: dict[str, Any],
    legacy_returned_c06: dict[str, Any],
    placa: Placa,
    c06: dict[str, float | int | str],
) -> None:
    assert tuple(c06.keys()) == PLACA_LEGACY_KEYS
    for supplied_key, manual_attr, c06_key in SUPPLIED_TO_MANUAL_FIELD:
        expected = supplied[supplied_key]
        assert c06[c06_key] != legacy_returned_c06[c06_key], (
            f"B-06 regression: manual field {manual_attr} collapsed to legacy default "
            f"{legacy_returned_c06[c06_key]!r}"
        )
        assert getattr(placa, manual_attr) == expected
        assert c06[c06_key] == expected

    assert type(c06["cells_in_series"]) is int
    assert c06["A"] == LEGACY_AREA_M2
    assert c06["Boltzmann"] == LEGACY_BOLTZMANN_J_PER_K
    assert c06["Elementary_charge"] == LEGACY_ELEMENTARY_CHARGE_C


def test_legacy_insert_capture_documents_b06_overwriting_manual_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline B-06 parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    manifest, inputs, outputs = _load_verified_insert_capture()
    assert manifest.capture_id == "legacy-s0-insert-b06-v1"
    assert outputs["entrypoint"] == "Input_File_DIV_Mac_Informe.Placa_Prueba:982-1015"

    call_sites = outputs["insert_call_sites"]
    assert len(call_sites) == 30
    assert {site["callee"] for site in call_sites} == {"input.Placa_Prueba"}
    assert {site["function"] for site in call_sites} == {
        "electric_parameters",
        "IV_Corrct",
        "Tabla_R_Boots",
    }

    preset_capture = json.loads(PRESET_CAPTURE_JSON.read_text(encoding="utf-8"))
    preset_fields = preset_capture["fields"]
    expected_preset_c06 = placa_to_c06(build_preset_plate())

    assert len(outputs["cases"]) == len(inputs["cases"]) == 2
    for input_case, captured_case in zip(inputs["cases"], outputs["cases"], strict=True):
        assert captured_case["case_id"] == input_case["case_id"]
        assert captured_case["supplied_arguments"] == input_case["arguments"]
        assert captured_case["key_order"] == list(PLACA_LEGACY_KEYS)
        assert len(captured_case["discarded_supplied_keys"]) == 11

        returned = captured_case["returned_c06"]
        assert returned["cells_in_series"] == 60.0
        assert type(returned["cells_in_series"]) is float
        assert {**returned, "cells_in_series": int(returned["cells_in_series"])} == (
            expected_preset_c06
        )
        assert returned["Pmax"] == float(preset_fields["Pmax"]["value"])
        assert returned["cell_type"] == preset_fields["cell_type"]["value"]


def test_plate_manual_mode_fixes_b06_while_preset_parity_stays_green(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline B-06 parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    _, _, outputs = _load_verified_insert_capture()

    manual_payloads: list[dict[str, Any]] = []
    for captured_case in outputs["cases"]:
        supplied = captured_case["supplied_arguments"]
        legacy_returned = captured_case["returned_c06"]
        payload = _to_manual_payload(supplied)
        manual_payloads.append(payload)

        via_manual = build_manual_plate(payload)
        via_dispatch = build_plate(payload)
        via_model = build_plate(ManualPlateInput.model_validate(payload))
        assert via_manual == via_dispatch == via_model
        assert via_manual.noct_c is None

        c06 = placa_to_c06(via_manual)
        _assert_manual_plate_preserves_inputs_over_b06(supplied, legacy_returned, via_manual, c06)

    # Two-module manual run and mixed preset+manual run preserve each module independently.
    two_manual_plates = build_plates(manual_payloads)
    two_manual_c06 = build_c06_plates(manual_payloads)
    assert len(two_manual_plates) == len(two_manual_c06) == 2
    for captured_case, placa, c06 in zip(
        outputs["cases"], two_manual_plates, two_manual_c06, strict=True
    ):
        _assert_manual_plate_preserves_inputs_over_b06(
            captured_case["supplied_arguments"],
            captured_case["returned_c06"],
            placa,
            c06,
        )

    mixed_c06 = build_c06_plates([PresetPlateInput(), manual_payloads[0]])
    assert mixed_c06[0]["Pmax"] == PRUEBA_TEMIXCO_RAW["Pmax"] == 250.0
    assert mixed_c06[1]["Pmax"] == outputs["cases"][0]["supplied_arguments"]["Pmax0"] == 570.0

    # Preset parity ('SELEC' -> Prueba(Temixco)) remains untouched and exact.
    preset_bundle = build_preset_bundle()
    preset_c06 = placa_to_c06(preset_bundle.placa)
    legacy_case0 = outputs["cases"][0]["returned_c06"]
    assert preset_c06 == {
        **legacy_case0,
        "cells_in_series": int(legacy_case0["cells_in_series"]),
    }
    assert preset_bundle.faiman.u0_w_m2_k == 25.0
    assert preset_bundle.faiman.u1_w_m2_k_per_m_s == 6.84
    assert preset_bundle.noct.nominal_operating_temperature_c == 43.0


def test_b06_regression_check_rejects_preset_fallback() -> None:
    _, _, outputs = _load_verified_insert_capture()
    captured_case = outputs["cases"][0]
    supplied = captured_case["supplied_arguments"]
    legacy_returned = captured_case["returned_c06"]

    broken_placa = build_preset_plate()
    broken_c06 = placa_to_c06(broken_placa)
    with pytest.raises(AssertionError, match="B-06 regression"):
        _assert_manual_plate_preserves_inputs_over_b06(
            supplied,
            legacy_returned,
            broken_placa,
            broken_c06,
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
