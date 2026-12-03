"""Executed S0 parity tests for preset Prueba(Temixco) against the live-DOM capture fixture.

PARITY MODE: EXECUTED (live DOM capture, NOT static source-code constants).
Compares the real backend preset output (`sunergy.plate.build_preset_bundle`, `build_preset_plate`,
`placa_to_c06`, `build_c06_plates`) against the executed capture in
`tests/fixtures/legacy/s0/s0_placa_temixco.json`, verified via its `AssetManifest` in
`tests/fixtures/legacy/s0/meta.json` (SHA-256 and byte count). No thermal or plate contract is
constructed from fixture values during comparison.

Method note:
- The 14 DOM fields captured from the running Dash panel are all contrasted against backend output:
  - 11 nameplate fields mapped to `Placa` / `C-06` (including UI label 'Deltha' -> id 'Gamma'
    -> `Placa.gamma_pmp_percent_per_c` / `C-06['deltha']`).
  - 2 Faiman thermal coefficients (`U_0`, `U_1`) from `Feinman_options`
    (`legacy/Input_File_DIV_Mac_Informe.py:723-742`, `:730` and `:734`, consumed by
    `Temperature_feinman` at `:805-814`), produced by `build_preset_bundle().faiman`
    (`FaimanProfile`) because they belong to the thermal panel, NOT `Placa` / `C-06`.
  - 1 NOCT UI default (`noct`) from `NOCT_In` (`legacy/Input_File_DIV_Mac_Informe.py:745-760`,
    `:752`, consumed by `Temperature_NOCT` at `:817-825`), produced on both `Placa.noct_c` and
    `build_preset_bundle().noct` (`NoctProfile`) and excluded from the 14-key `C-06` dict.
"""

import json
import socket
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from typing import Any, Final, Literal, NamedTuple

import pytest

from sunergy.contracts import PLACA_LEGACY_KEYS, AssetManifest, Placa
from sunergy.plate import (
    LEGACY_AREA_M2,
    LEGACY_BOLTZMANN_J_PER_K,
    LEGACY_ELEMENTARY_CHARGE_C,
    PRUEBA_TEMIXCO_RAW,
    PresetPlateBundle,
    PresetPlateInput,
    build_c06_plates,
    build_preset_bundle,
    build_preset_plate,
    placa_to_c06,
)

PARITY_MODE: Final[Literal["executed"]] = "executed"

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
S0_FIXTURE_DIR: Final[Path] = ROOT / "tests/fixtures/legacy/s0"
S0_CAPTURE_JSON: Final[Path] = S0_FIXTURE_DIR / "s0_placa_temixco.json"
S0_META_JSON: Final[Path] = S0_FIXTURE_DIR / "meta.json"


class CapturedFieldSpec(NamedTuple):
    capture_key: str
    expected_dom_id: str
    value_kind: Literal["float", "int", "str"]
    unit: str
    owner: Literal["placa", "faiman_thermal", "noct_optional"]
    placa_attr: str | None
    c06_key: str | None
    faiman_attr: str | None
    legacy_note: str


CAPTURED_FIELD_SPECS: Final[tuple[CapturedFieldSpec, ...]] = (
    CapturedFieldSpec(
        "Pmax", "Pm", "float", "W", "placa", "p_max_w", "Pmax", None, "Placa_Prueba:984,999"
    ),
    CapturedFieldSpec(
        "Vmax", "Vm", "float", "V", "placa", "v_mp_v", "Vmax60", None, "Placa_Prueba:985,1000"
    ),
    CapturedFieldSpec(
        "Imax", "Im", "float", "A", "placa", "i_mp_a", "Imax", None, "Placa_Prueba:986,1001"
    ),
    CapturedFieldSpec(
        "Voc", "Voc", "float", "V", "placa", "v_oc_v", "Voc", None, "Placa_Prueba:987,1002"
    ),
    CapturedFieldSpec(
        "Isc", "Isc", "float", "A", "placa", "i_sc_a", "Isc", None, "Placa_Prueba:988,1003"
    ),
    CapturedFieldSpec(
        "alpha_percent_per_c",
        "Alpha",
        "float",
        "%/degC",
        "placa",
        "alpha_sc_percent_per_c",
        "alpha",
        None,
        "Placa_Prueba:989,1004",
    ),
    CapturedFieldSpec(
        "beta_percent_per_c",
        "Beta",
        "float",
        "%/degC",
        "placa",
        "beta_voc_percent_per_c",
        "beta",
        None,
        "Placa_Prueba:990,1005",
    ),
    CapturedFieldSpec(
        "gamma_percent_per_c",
        "Gamma",
        "float",
        "%/degC",
        "placa",
        "gamma_pmp_percent_per_c",
        "deltha",
        None,
        "Placa_Prueba:991,1006",
    ),
    CapturedFieldSpec(
        "cells_in_series",
        "CS",
        "int",
        "count",
        "placa",
        "cells_in_series",
        "cells_in_series",
        None,
        "Placa_Prueba:992,1007",
    ),
    CapturedFieldSpec(
        "temp_ref_c",
        "T",
        "float",
        "degC",
        "placa",
        "temp_ref_c",
        "temp_ref",
        None,
        "Placa_Prueba:993,1008",
    ),
    CapturedFieldSpec(
        "cell_type",
        "monosi",
        "str",
        "enum",
        "placa",
        "cell_type",
        "cell_type",
        None,
        "Placa_Prueba:994,1009",
    ),
    CapturedFieldSpec(
        "U_0",
        "U_0",
        "float",
        "W/(m2*K)",
        "faiman_thermal",
        None,
        None,
        "u0_w_m2_k",
        "fuera de Placa/C-06: Feinman_options Input_File_DIV_Mac_Informe.py:723-742,:730",
    ),
    CapturedFieldSpec(
        "U_1",
        "U_1",
        "float",
        "W/(m2*K*(m/s))",
        "faiman_thermal",
        None,
        None,
        "u1_w_m2_k_per_m_s",
        "fuera de Placa/C-06: Feinman_options Input_File_DIV_Mac_Informe.py:723-742,:734",
    ),
    CapturedFieldSpec(
        "noct_c",
        "noct",
        "float",
        "degC",
        "noct_optional",
        "noct_c",
        None,
        None,
        "fuera de C-06: NOCT_In Input_File_DIV_Mac_Informe.py:745-760,:752",
    ),
)


def _parse_dom_value(raw: str, value_kind: Literal["float", "int", "str"]) -> float | int | str:
    if value_kind == "int":
        return int(raw)
    if value_kind == "float":
        return float(raw)
    return raw


def _load_verified_s0_capture() -> tuple[AssetManifest, dict[str, Any]]:
    manifest = AssetManifest.model_validate_json(S0_META_JSON.read_bytes())
    raw_bytes = S0_CAPTURE_JSON.read_bytes()
    assert manifest.path == S0_CAPTURE_JSON.relative_to(ROOT).as_posix()
    assert len(raw_bytes) == manifest.bytes
    assert sha256(raw_bytes).hexdigest() == manifest.sha256
    payload = json.loads(raw_bytes.decode("utf-8"))
    return manifest, payload


def _evaluate_preset_parity(
    capture: dict[str, Any],
    preset: PresetPlateBundle,
) -> tuple[list[str], list[str]]:
    fields: dict[str, dict[str, str]] = capture["fields"]
    assert len(CAPTURED_FIELD_SPECS) == 14
    assert tuple(fields.keys()) == tuple(spec.capture_key for spec in CAPTURED_FIELD_SPECS)

    actual_c06 = placa_to_c06(preset.placa)
    assert tuple(actual_c06.keys()) == PLACA_LEGACY_KEYS

    mismatches: list[str] = []
    report_lines: list[str] = []

    for spec in CAPTURED_FIELD_SPECS:
        entry = fields[spec.capture_key]
        assert entry["id"] == spec.expected_dom_id
        legacy_val = _parse_dom_value(entry["value"], spec.value_kind)

        if spec.owner == "placa":
            assert spec.placa_attr is not None and spec.c06_key is not None
            placa_val = getattr(preset.placa, spec.placa_attr)
            c06_val = actual_c06[spec.c06_key]
            matched = placa_val == legacy_val and c06_val == legacy_val
            status = "MATCH" if matched else "MISMATCH"
            if not matched:
                mismatches.append(
                    f"{spec.capture_key} (dom={spec.expected_dom_id}): "
                    f"captured={legacy_val!r} != Placa.{spec.placa_attr}={placa_val!r} / "
                    f"C-06[{spec.c06_key!r}]={c06_val!r}"
                )
            report_lines.append(
                f"  - {spec.capture_key:20s} | dom={spec.expected_dom_id:6s} | "
                f"legacy={legacy_val!r:8s} | Placa.{spec.placa_attr}={placa_val!r} | "
                f"C-06[{spec.c06_key}]={c06_val!r} [{spec.unit}] -> {status}"
            )
        elif spec.owner == "faiman_thermal":
            assert spec.faiman_attr is not None
            assert spec.capture_key not in Placa.model_fields
            assert spec.capture_key not in actual_c06
            faiman_val = getattr(preset.faiman, spec.faiman_attr)
            matched = faiman_val == legacy_val
            status = "MATCH" if matched else "MISMATCH"
            if not matched:
                mismatches.append(
                    f"{spec.capture_key} (dom={spec.expected_dom_id}): "
                    f"captured={legacy_val!r} != FaimanProfile.{spec.faiman_attr}={faiman_val!r}"
                )
            report_lines.append(
                f"  - {spec.capture_key:20s} | dom={spec.expected_dom_id:6s} | "
                f"legacy={legacy_val!r:8s} | FaimanProfile.{spec.faiman_attr}={faiman_val!r} | "
                f"Placa/C-06=<{spec.legacy_note}> [{spec.unit}] -> {status}"
            )
        else:
            assert spec.placa_attr == "noct_c"
            assert spec.capture_key not in actual_c06
            placa_noct = getattr(preset.placa, spec.placa_attr)
            noct_profile_val = preset.noct.nominal_operating_temperature_c
            matched = placa_noct == legacy_val and noct_profile_val == legacy_val
            status = "MATCH" if matched else "MISMATCH"
            if not matched:
                mismatches.append(
                    f"{spec.capture_key} (dom={spec.expected_dom_id}): "
                    f"captured={legacy_val!r} != Placa.noct_c={placa_noct!r} / "
                    f"NoctProfile={noct_profile_val!r}"
                )
            report_lines.append(
                f"  - {spec.capture_key:20s} | dom={spec.expected_dom_id:6s} | "
                f"legacy={legacy_val!r:8s} | Placa.noct_c={placa_noct!r} | "
                f"NoctProfile={noct_profile_val!r} | C-06=<{spec.legacy_note}> "
                f"[{spec.unit}] -> {status}"
            )

    return mismatches, report_lines


def _assert_preset_parity(capture: dict[str, Any], preset: PresetPlateBundle) -> list[str]:
    mismatches, report_lines = _evaluate_preset_parity(capture, preset)
    assert not mismatches, "S0 preset mismatches:\n" + "\n".join(mismatches)
    return report_lines


def test_preset_prueba_temixco_executed_14_keys_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline S0 parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    assert PARITY_MODE == "executed"
    manifest, capture = _load_verified_s0_capture()

    preset = build_preset_bundle()
    assert preset.placa == build_preset_plate()
    actual_from_builder = placa_to_c06(preset.placa)
    (actual_from_c06_plates,) = build_c06_plates([PresetPlateInput()])
    assert actual_from_builder == actual_from_c06_plates

    mismatches, report_lines = _evaluate_preset_parity(capture, preset)
    matched_count = len(CAPTURED_FIELD_SPECS) - len(mismatches)

    print(
        f"\nParidad S0 {PARITY_MODE.upper()} ({capture['preset_label']}) contra "
        f"{S0_CAPTURE_JSON.relative_to(ROOT)} [sha256={manifest.sha256[:12]}...]"
    )
    print(f"Método de captura: {capture['method']}")
    print("14 claves DOM contrastadas contra salida real de plate.build_preset_bundle():")
    for line in report_lines:
        print(line)
    print(
        f"Resultado paridad: {matched_count} de {len(CAPTURED_FIELD_SPECS)} claves coinciden "
        "contra el fixture."
    )

    assert not mismatches, "S0 preset mismatches:\n" + "\n".join(mismatches)
    assert matched_count == 14

    # Verify the 3 code-added C-06 physical/module constants alongside the 11 DOM keys.
    assert actual_from_builder["A"] == LEGACY_AREA_M2
    assert actual_from_builder["Boltzmann"] == LEGACY_BOLTZMANN_J_PER_K
    assert actual_from_builder["Elementary_charge"] == LEGACY_ELEMENTARY_CHARGE_C


@pytest.mark.parametrize(
    "spec",
    list(CAPTURED_FIELD_SPECS),
    ids=[spec.capture_key for spec in CAPTURED_FIELD_SPECS],
)
def test_preset_prueba_temixco_executed_key_by_key(spec: CapturedFieldSpec) -> None:
    _, capture = _load_verified_s0_capture()
    entry = capture["fields"][spec.capture_key]
    assert entry["id"] == spec.expected_dom_id
    legacy_val = _parse_dom_value(entry["value"], spec.value_kind)

    preset = build_preset_bundle()
    c06 = placa_to_c06(preset.placa)

    if spec.owner == "placa":
        assert spec.placa_attr is not None and spec.c06_key is not None
        assert getattr(preset.placa, spec.placa_attr) == legacy_val
        assert c06[spec.c06_key] == legacy_val
    elif spec.owner == "faiman_thermal":
        assert spec.faiman_attr is not None
        assert spec.capture_key not in Placa.model_fields
        assert spec.capture_key not in c06
        assert getattr(preset.faiman, spec.faiman_attr) == legacy_val
    else:
        assert spec.placa_attr == "noct_c"
        assert "noct_c" not in c06
        assert preset.placa.noct_c == legacy_val
        assert preset.noct.nominal_operating_temperature_c == legacy_val


@pytest.mark.parametrize(
    ("raw_key", "mutated_value", "expected_capture_key"),
    [
        ("Pmax", 255.0, "Pmax"),
        ("Vmax60", 31.0, "Vmax"),
        ("Imax", 8.4, "Imax"),
        ("Voc", 38.5, "Voc"),
        ("Isc", 8.8, "Isc"),
        ("alpha", 0.02, "alpha_percent_per_c"),
        ("beta", -0.35, "beta_percent_per_c"),
        ("deltha", -0.45, "gamma_percent_per_c"),
        ("cells_in_series", 72.0, "cells_in_series"),
        ("temp_ref", 26.0, "temp_ref_c"),
        ("cell_type", "monoSi", "cell_type"),
        ("U_0", 29.0, "U_0"),
        ("U_1", 5.5, "U_1"),
        ("noct", 45.0, "noct_c"),
    ],
)
def test_preset_parity_fails_when_backend_default_changes(
    monkeypatch: pytest.MonkeyPatch,
    raw_key: str,
    mutated_value: float | str,
    expected_capture_key: str,
) -> None:
    _, capture = _load_verified_s0_capture()
    monkeypatch.setitem(PRUEBA_TEMIXCO_RAW, raw_key, mutated_value)

    mutated_preset = build_preset_bundle()
    with pytest.raises(AssertionError, match=expected_capture_key):
        _assert_preset_parity(capture, mutated_preset)


@pytest.mark.parametrize(
    ("spec", "mutated_raw_value"),
    [
        (CAPTURED_FIELD_SPECS[0], "251"),
        (CAPTURED_FIELD_SPECS[1], "30.5"),
        (CAPTURED_FIELD_SPECS[2], "8.35"),
        (CAPTURED_FIELD_SPECS[3], "38.0"),
        (CAPTURED_FIELD_SPECS[4], "8.7"),
        (CAPTURED_FIELD_SPECS[5], "0.02"),
        (CAPTURED_FIELD_SPECS[6], "-0.32"),
        (CAPTURED_FIELD_SPECS[7], "-0.48"),
        (CAPTURED_FIELD_SPECS[8], "72"),
        (CAPTURED_FIELD_SPECS[9], "26"),
        (CAPTURED_FIELD_SPECS[10], "monoSi"),
        (CAPTURED_FIELD_SPECS[11], "29"),
        (CAPTURED_FIELD_SPECS[12], "5.5"),
        (CAPTURED_FIELD_SPECS[13], "45"),
    ],
    ids=[spec.capture_key for spec in CAPTURED_FIELD_SPECS],
)
def test_preset_parity_fails_when_expected_value_mutated_in_temporary_copy(
    spec: CapturedFieldSpec,
    mutated_raw_value: str,
) -> None:
    _, capture = _load_verified_s0_capture()
    mutated_capture = deepcopy(capture)
    mutated_capture["fields"][spec.capture_key]["value"] = mutated_raw_value

    real_preset = build_preset_bundle()
    with pytest.raises(AssertionError, match=spec.capture_key):
        _assert_preset_parity(mutated_capture, real_preset)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
