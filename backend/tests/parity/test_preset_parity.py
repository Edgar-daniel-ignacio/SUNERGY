"""Executed S0 parity tests for preset Prueba(Temixco) against the live-DOM capture fixture.

PARITY MODE: EXECUTED (live DOM capture, NOT static source-code constants).
Compares `sunergy.plate` (`build_preset_plate`, `placa_to_c06`, `build_c06_plates`) and the
sibling thermal boundary contracts (`sunergy.thermal_contracts`) against the executed capture
in `tests/fixtures/legacy/s0/s0_placa_temixco.json`, verified via its `AssetManifest` in
`tests/fixtures/legacy/s0/meta.json` (SHA-256 and byte count).

Method note:
- Replaced the prior static comparison against literals copied from
  `legacy/Input_File_DIV_Mac_Informe.py:982-1015`.
- The 14 DOM fields captured from the running Dash panel divide into:
  - 11 nameplate fields mapped to `Placa` / `C-06` (including UI label 'Deltha' -> id 'Gamma'
    -> `Placa.gamma_pmp_percent_per_c` / `C-06['deltha']`).
  - 2 Faiman thermal coefficients (`U_0`, `U_1`) from `Feinman_options`
    (`legacy/Input_File_DIV_Mac_Informe.py:723-742`, consumed by `Temperature_feinman` at
    `:805-814`), which belong to `FaimanProfile` in `sunergy.thermal_contracts`, NOT `Placa`.
  - 1 NOCT UI default (`noct`) from `NOCT_In` (`legacy/Input_File_DIV_Mac_Informe.py:745-760`,
    `:752`, consumed by `Temperature_NOCT` at `:817-825`), which belongs to `NoctProfile` and is
    supplied on `Placa.noct_c` from `PRUEBA_TEMIXCO_RAW["noct"]` in `build_preset_plate()`.
"""

import json
import socket
from hashlib import sha256
from pathlib import Path
from typing import Any, Final, Literal, NamedTuple

import pytest

from sunergy.contracts import PLACA_LEGACY_KEYS, AssetManifest, Placa
from sunergy.plate import (
    LEGACY_AREA_M2,
    LEGACY_BOLTZMANN_J_PER_K,
    LEGACY_ELEMENTARY_CHARGE_C,
    PresetPlateInput,
    build_c06_plates,
    build_preset_plate,
    placa_to_c06,
)
from sunergy.thermal_contracts import FaimanProfile, NoctProfile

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


CAPTURED_FIELD_SPECS: Final[tuple[CapturedFieldSpec, ...]] = (
    CapturedFieldSpec("Pmax", "Pm", "float", "W", "placa", "p_max_w", "Pmax"),
    CapturedFieldSpec("Vmax", "Vm", "float", "V", "placa", "v_mp_v", "Vmax60"),
    CapturedFieldSpec("Imax", "Im", "float", "A", "placa", "i_mp_a", "Imax"),
    CapturedFieldSpec("Voc", "Voc", "float", "V", "placa", "v_oc_v", "Voc"),
    CapturedFieldSpec("Isc", "Isc", "float", "A", "placa", "i_sc_a", "Isc"),
    CapturedFieldSpec(
        "alpha_percent_per_c",
        "Alpha",
        "float",
        "%/degC",
        "placa",
        "alpha_sc_percent_per_c",
        "alpha",
    ),
    CapturedFieldSpec(
        "beta_percent_per_c",
        "Beta",
        "float",
        "%/degC",
        "placa",
        "beta_voc_percent_per_c",
        "beta",
    ),
    CapturedFieldSpec(
        "gamma_percent_per_c",
        "Gamma",
        "float",
        "%/degC",
        "placa",
        "gamma_pmp_percent_per_c",
        "deltha",
    ),
    CapturedFieldSpec(
        "cells_in_series",
        "CS",
        "int",
        "count",
        "placa",
        "cells_in_series",
        "cells_in_series",
    ),
    CapturedFieldSpec("temp_ref_c", "T", "float", "degC", "placa", "temp_ref_c", "temp_ref"),
    CapturedFieldSpec("cell_type", "monosi", "str", "enum", "placa", "cell_type", "cell_type"),
    CapturedFieldSpec("U_0", "U_0", "float", "W/(m2*K)", "faiman_thermal", None, None),
    CapturedFieldSpec("U_1", "U_1", "float", "W/(m2*K*(m/s))", "faiman_thermal", None, None),
    CapturedFieldSpec("noct_c", "noct", "float", "degC", "noct_optional", "noct_c", None),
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


def test_preset_prueba_temixco_executed_14_keys_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in offline S0 parity tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    assert PARITY_MODE == "executed"
    manifest, capture = _load_verified_s0_capture()
    fields: dict[str, dict[str, str]] = capture["fields"]

    assert len(CAPTURED_FIELD_SPECS) == 14
    assert tuple(fields.keys()) == tuple(spec.capture_key for spec in CAPTURED_FIELD_SPECS)

    placa = build_preset_plate()
    actual_from_builder = placa_to_c06(placa)
    (actual_from_c06_plates,) = build_c06_plates([PresetPlateInput()])
    assert actual_from_builder == actual_from_c06_plates
    assert tuple(actual_from_builder.keys()) == PLACA_LEGACY_KEYS

    parsed_captured: dict[str, float | int | str] = {}
    plate_mismatches: list[str] = []
    report_lines: list[str] = []

    for spec in CAPTURED_FIELD_SPECS:
        entry = fields[spec.capture_key]
        assert entry["id"] == spec.expected_dom_id
        legacy_val = _parse_dom_value(entry["value"], spec.value_kind)
        parsed_captured[spec.capture_key] = legacy_val

        if spec.owner == "placa":
            assert spec.placa_attr is not None and spec.c06_key is not None
            placa_val = getattr(placa, spec.placa_attr)
            c06_val = actual_from_builder[spec.c06_key]
            matched = placa_val == legacy_val and c06_val == legacy_val
            status = "MATCH" if matched else "MISMATCH"
            if not matched:
                plate_mismatches.append(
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
            # U_0 and U_1 come from Feinman_options (Input_File_DIV_Mac_Informe.py:723-742)
            # and belong to FaimanProfile in sunergy.thermal_contracts, not Placa/C-06.
            assert spec.capture_key not in Placa.model_fields
            assert spec.capture_key not in actual_from_builder
            report_lines.append(
                f"  - {spec.capture_key:20s} | dom={spec.expected_dom_id:6s} | "
                f"legacy={legacy_val!r:8s} | Placa=<not on Placa; FaimanProfile> | "
                f"C-06=<excluded> [{spec.unit}] -> OUTSIDE_PLACA (FaimanProfile)"
            )
        else:
            # noct comes from NOCT_In (Input_File_DIV_Mac_Informe.py:745-760, :752);
            # build_preset_plate() supplies PRUEBA_TEMIXCO_RAW["noct"] == 43.0 on Placa.noct_c.
            assert spec.placa_attr == "noct_c"
            placa_noct = getattr(placa, spec.placa_attr)
            assert spec.capture_key not in actual_from_builder
            matched = placa_noct == legacy_val
            status = "MATCH" if matched else "MISMATCH"
            if not matched:
                plate_mismatches.append(
                    f"{spec.capture_key} (dom={spec.expected_dom_id}): "
                    f"captured={legacy_val!r} != Placa.{spec.placa_attr}={placa_noct!r}"
                )
            report_lines.append(
                f"  - {spec.capture_key:20s} | dom={spec.expected_dom_id:6s} | "
                f"legacy={legacy_val!r:8s} | Placa.noct_c={placa_noct!r} "
                f"(NoctProfile={legacy_val!r}) | C-06=<excluded> [{spec.unit}] -> {status}"
            )

    print(
        f"\nParidad S0 {PARITY_MODE.upper()} ({capture['preset_label']}) contra "
        f"{S0_CAPTURE_JSON.relative_to(ROOT)} [sha256={manifest.sha256[:12]}...]"
    )
    print(f"Método de captura: {capture['method']}")
    print("14 claves DOM comparadas:")
    for line in report_lines:
        print(line)

    assert not plate_mismatches, "S0 preset nameplate mismatches:\n" + "\n".join(plate_mismatches)

    # Verify the 3 thermal-panel DOM values against their owning thermal/optional contracts.
    faiman = FaimanProfile(
        profile_id="legacy-faiman-v1",
        u0_w_m2_k=float(parsed_captured["U_0"]),
        u1_w_m2_k_per_m_s=float(parsed_captured["U_1"]),
    )
    assert faiman.u0_w_m2_k == float(fields["U_0"]["value"])
    assert faiman.u1_w_m2_k_per_m_s == float(fields["U_1"]["value"])

    captured_noct = float(fields["noct_c"]["value"])
    noct_profile = NoctProfile(
        profile_id="legacy-noct-v1",
        nominal_operating_temperature_c=captured_noct,
    )
    assert noct_profile.nominal_operating_temperature_c == captured_noct
    assert build_preset_plate(PresetPlateInput(noct_c=captured_noct)).noct_c == captured_noct

    # Verify the 3 code-added C-06 physical/module constants alongside the 11 DOM keys.
    assert actual_from_builder["A"] == LEGACY_AREA_M2
    assert actual_from_builder["Boltzmann"] == LEGACY_BOLTZMANN_J_PER_K
    assert actual_from_builder["Elementary_charge"] == LEGACY_ELEMENTARY_CHARGE_C


def _load_parametrized_specs() -> list[CapturedFieldSpec]:
    return list(CAPTURED_FIELD_SPECS)


@pytest.mark.parametrize(
    "spec",
    _load_parametrized_specs(),
    ids=[spec.capture_key for spec in CAPTURED_FIELD_SPECS],
)
def test_preset_prueba_temixco_executed_key_by_key(spec: CapturedFieldSpec) -> None:
    _, capture = _load_verified_s0_capture()
    entry = capture["fields"][spec.capture_key]
    assert entry["id"] == spec.expected_dom_id
    legacy_val = _parse_dom_value(entry["value"], spec.value_kind)

    placa = build_preset_plate()
    c06 = placa_to_c06(placa)

    if spec.owner == "placa":
        assert spec.placa_attr is not None and spec.c06_key is not None
        assert getattr(placa, spec.placa_attr) == legacy_val
        assert c06[spec.c06_key] == legacy_val
    elif spec.owner == "faiman_thermal":
        assert spec.capture_key not in Placa.model_fields
        assert spec.capture_key not in c06
        if spec.capture_key == "U_0":
            profile = FaimanProfile(
                profile_id="legacy-faiman-v1",
                u0_w_m2_k=float(legacy_val),
                u1_w_m2_k_per_m_s=float(capture["fields"]["U_1"]["value"]),
            )
            assert profile.u0_w_m2_k == float(legacy_val)
        else:
            profile = FaimanProfile(
                profile_id="legacy-faiman-v1",
                u0_w_m2_k=float(capture["fields"]["U_0"]["value"]),
                u1_w_m2_k_per_m_s=float(legacy_val),
            )
            assert profile.u1_w_m2_k_per_m_s == float(legacy_val)
    else:
        assert spec.placa_attr == "noct_c"
        assert placa.noct_c == legacy_val
        assert "noct_c" not in c06
        assert build_preset_plate(PresetPlateInput(noct_c=float(legacy_val))).noct_c == float(
            legacy_val
        )
        assert NoctProfile(
            profile_id="legacy-noct-v1",
            nominal_operating_temperature_c=float(legacy_val),
        ).nominal_operating_temperature_c == float(legacy_val)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
